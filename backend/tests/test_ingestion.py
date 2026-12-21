"""Ingestion pipeline: format detection, profiling, validation, partitioned storage, checksum, export."""
import io
import json
from pathlib import Path

import pandas as pd
import pytest
from bson import ObjectId

from app.services import ingestion
from app.services.storage import get_storage

from .conftest import synthetic_csv, wait_for


def test_detect_format_by_extension_and_content():
    assert ingestion.detect_format("a.csv", b"x,y\n1,2") == "csv"
    assert ingestion.detect_format("a.parquet", b"PAR1....") == "parquet"
    assert ingestion.detect_format("a.geojson", b'{"type":"FeatureCollection"}') == "geojson"
    assert ingestion.detect_format("data.json", b'{"type":"FeatureCollection","features":[]}') == "geojson"
    for name, head in (("x.parquet", b"not parquet"), ("x.nc", b"garbage"), ("x.json", b"a,b,c"), ("x.exe", b"MZ")):
        try:
            ingestion.detect_format(name, head)
        except ingestion.IngestionError:
            pass
        else:
            raise AssertionError(f"{name} should be rejected")


def test_suggest_mapping_recognises_common_column_names():
    m = ingestion.suggest_mapping(["Station", "DATE", "lat", "Longitude", "Temperature", "precip_mm"])
    assert m["station_id"] == "Station" and m["date"] == "DATE" and m["latitude"] == "lat"
    assert m["longitude"] == "Longitude" and m["tavg_c"] == "Temperature" and m["prcp_mm"] == "precip_mm"


def test_profile_flags_quality_issues():
    df = pd.DataFrame({"station_id": ["A", "A", "A", "B"], "date": ["2020-01-01", "2020-01-01", "not a date", "2020-01-02"],
                       "latitude": [10, 10, 10, 120], "longitude": [5, 5, 5, 5], "tavg_c": [10.0, 10.0, None, 999.0]})
    p = ingestion.profile_dataframe(df)
    assert p["issues"]["duplicate_rows"] == 1
    assert p["issues"]["invalid_coordinates"] == 1
    assert p["issues"]["invalid_timestamps"] == 1
    assert p["issues"]["outliers"].get("tavg_c") == 1
    assert 0 <= p["quality_score"] < 100


def test_geojson_points_are_flattened_with_real_coordinates(tmp_path):
    gj = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": {"type": "Point", "coordinates": [12.5, 41.9]}, "properties": {"station_id": "S1", "date": "2020-05-01", "tavg_c": 18.2}}]}
    f = tmp_path / "x.geojson"
    f.write_text(json.dumps(gj))
    df = ingestion.read_dataframe(f, "geojson")
    assert df.loc[0, "longitude"] == 12.5 and df.loc[0, "latitude"] == 41.9


async def test_dataset_ready_with_partitions_and_observations(client, admin_h, db, dataset):
    assert dataset["status"] == "ready"
    rows = len(synthetic_csv().splitlines()) - 1
    assert dataset["record_count"] == rows
    assert dataset["observations_loaded"] == rows
    assert await db.observations.count_documents({"dataset_id": ObjectId(dataset["id"])}) == rows
    parts = dataset["storage"]["normalized_parts"]
    assert parts and all("region=" in p["path"] and "year=" in p["path"] for p in parts)
    assert sum(p["rows"] for p in parts) == rows
    st = get_storage()
    assert st.stat(dataset["storage"]["original_path"]) is not None
    assert await db.stations.count_documents({"station_id": {"$regex": "^TEST"}}) == 3


async def test_checksum_verification_and_export(client, admin_h, dataset):
    r = await client.post(f"/api/datasets/{dataset['id']}/verify", headers=admin_h)
    assert r.status_code == 200 and r.json()["ok"] is True
    r = await client.get(f"/api/datasets/{dataset['id']}/export", params={"format": "csv"}, headers=admin_h)
    assert r.status_code == 200
    df = pd.read_csv(io.BytesIO(r.content))
    assert len(df) == dataset["record_count"]
    assert {"station_id", "date", "tavg_c", "latitude", "longitude"} <= set(df.columns)


async def test_invalid_and_empty_uploads_are_rejected(client, admin_h):
    r = await client.post("/api/datasets/upload", headers=admin_h, files={"file": ("empty.csv", b"", "text/csv")})
    assert r.status_code == 400
    r = await client.post("/api/datasets/upload", headers=admin_h, files={"file": ("bad.parquet", b"not parquet at all", "application/octet-stream")})
    assert r.status_code == 422


async def test_simulated_dataset_is_excluded_from_analytics(client, admin_h, db, dataset):
    csv = b"station_id,date,latitude,longitude,tavg_c\nSIMX,2020-01-01,1.0,1.0,99.0\nSIMX,2020-01-02,1.0,1.0,98.0\n"
    r = await client.post("/api/datasets/upload", headers=admin_h, files={"file": ("sim.csv", csv, "text/csv")}, data={"category": "sensors"})
    staged = r.json()
    r = await client.post(f"/api/datasets/{staged['id']}/commit", headers=admin_h, json={
        "name": "Simulated sample", "category": "sensors", "column_mapping": staged["profile"]["suggested_mapping"], "is_simulated": True})
    assert r.status_code == 200

    async def ready():
        d = (await client.get(f"/api/datasets/{staged['id']}", headers=admin_h)).json()
        return d if d["status"] in ("ready", "failed") else None

    d = await wait_for(ready)
    assert d["status"] == "ready"
    assert await db.observations.count_documents({"station_id": "SIMX", "simulated": True}) == 2
    ex = (await client.get("/api/analytics/explore", params={"station_ids": ["SIMX"], "granularity": "day"}, headers=admin_h)).json()
    assert ex["rows"] == []
    # Deleting removes observations and stored files.
    assert (await client.delete(f"/api/datasets/{staged['id']}", headers=admin_h)).status_code == 200
    assert await db.observations.count_documents({"station_id": "SIMX"}) == 0


SAMPLES = Path(__file__).resolve().parents[2] / "data" / "samples"


@pytest.mark.parametrize("name", ["ghcn_daily_sample_2015_2019.csv", "ghcn_heathrow_sample.json", "ghcn_heathrow_sample.parquet",
                                  "ghcn_heathrow_sample.xlsx", "ghcn_kenya_sample.geojson", "ghcn_heathrow_sample.nc",
                                  "ghcn_heathrow_sample_classic.nc"])
def test_every_supported_format_parses_and_maps(name):
    f = SAMPLES / name
    if not f.exists():
        pytest.skip("sample datasets not present")
    fmt = ingestion.detect_format(f.name, f.read_bytes()[:4096])
    df = ingestion.read_dataframe(f, fmt)
    m = ingestion.suggest_mapping(list(df.columns))
    assert len(df) > 0
    assert {"date", "latitude", "longitude", "tavg_c"} <= set(m)


def _geotiff_bytes(values, lon0=10.0, lat0=50.0, step=0.5, date_tag="2024:07:15 00:00:00", projected=False):
    """Synthetic single-band float GeoTIFF (test fixture only, not presented as a real observation)."""
    import io as _io
    import numpy as _np
    from PIL import Image, TiffImagePlugin
    img = Image.fromarray(_np.asarray(values, dtype="float32"), mode="F")
    ifd = TiffImagePlugin.ImageFileDirectory_v2()
    ifd[33550] = (step, step, 0.0)
    ifd.tagtype[33550] = 12
    ifd[33922] = (0.0, 0.0, 0.0, lon0, lat0, 0.0)
    ifd.tagtype[33922] = 12
    keys = [1, 1, 0, 3, 1024, 0, 1, 1 if projected else 2, 1025, 0, 1, 1, 2048, 0, 1, 4326]
    ifd[34735] = tuple(keys)
    ifd.tagtype[34735] = 3
    ifd[42113] = "-9999"
    ifd.tagtype[42113] = 2
    ifd[306] = date_tag
    buf = _io.BytesIO()
    img.save(buf, format="TIFF", tiffinfo=ifd)
    return buf.getvalue()


async def test_geotiff_satellite_raster_is_georeferenced_per_pixel(client, admin_h):
    vals = [[20.0, 21.0, -9999.0], [22.0, 23.0, 24.0]]
    files = {"file": ("lst_synthetic.tif", _geotiff_bytes(vals), "image/tiff")}
    r = await client.post("/api/datasets/upload", files=files, data={"category": "satellite"}, headers=admin_h)
    assert r.status_code == 201, r.text
    prof = r.json()["profile"]
    assert prof["row_count"] == 5  # 6 pixels, one nodata
    assert prof["raster"]["crs"] == "EPSG:4326" and prof["raster"]["date"] == "2024-07-15"
    first = prof["preview"][0]
    assert first["latitude"] == 49.75 and first["longitude"] == 10.25 and first["value"] == 20.0  # pixel centre


async def test_geotiff_in_projected_crs_is_refused(client, admin_h):
    files = {"file": ("utm.tif", _geotiff_bytes([[1.0, 2.0]], projected=True), "image/tiff")}
    r = await client.post("/api/datasets/upload", files=files, data={"category": "satellite"}, headers=admin_h)
    assert r.status_code in (400, 422) and "Projected" in r.text
