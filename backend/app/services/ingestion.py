"""Dataset ingestion: format detection, parsing, profiling/validation, normalisation and storage.

Workflow: upload -> stage + profile (dataset status `staged`) -> commit with column mapping
-> background processing (status `processing`, progress 0-100) -> `ready` or `failed`.
"""
from __future__ import annotations

import asyncio
import csv
import io
import json
import logging
import math
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ..core.config import get_settings
from ..core.db import get_db, utcnow
from . import crypto
from .storage import file_sha256, get_storage

log = logging.getLogger("earthscape.ingestion")

SUPPORTED = {
    ".csv": "csv", ".tsv": "csv", ".txt": "csv",
    ".json": "json", ".ndjson": "json", ".jsonl": "json",
    ".geojson": "geojson",
    ".xlsx": "excel", ".xls": "excel",
    ".parquet": "parquet", ".pq": "parquet",
    ".nc": "netcdf", ".nc4": "netcdf", ".cdf": "netcdf",
    ".tif": "geotiff", ".tiff": "geotiff",
}

# Canonical column roles understood by the platform, with name patterns used for auto-mapping.
ROLE_PATTERNS: dict[str, list[str]] = {
    "station_id": [r"^station(_?id)?$", r"^sensor(_?id)?$", r"^site(_?id)?$", r"^id$"],
    "station_name": [r"^station_?name$", r"^name$", r"^site_?name$"],
    "date": [r"^date$", r"^datetime$", r"^timestamp$", r"^time$", r"^observed_?at$", r"^obs_?date$"],
    "year": [r"^year$"],
    "latitude": [r"^lat(itude)?$"],
    "longitude": [r"^lon(g|gitude)?$", r"^lng$"],
    "country": [r"^country$", r"^nation$"],
    "region": [r"^region$", r"^continent$", r"^area$"],
    "elevation_m": [r"^elev(ation)?(_m)?$", r"^altitude$"],
    "tavg_c": [r"^tavg(_c)?$", r"^temp(erature)?(_c|_avg|_mean)?$", r"^t2m$", r"^mean_?temp$"],
    "tmax_c": [r"^tmax(_c)?$", r"^max_?temp$"],
    "tmin_c": [r"^tmin(_c)?$", r"^min_?temp$"],
    "prcp_mm": [r"^prcp(_mm)?$", r"^precip(itation)?(_mm)?$", r"^rain(fall)?(_mm)?$", r"^tp$"],
    "humidity_pct": [r"^humidity(_pct)?$", r"^rh$", r"^relative_humidity$"],
    "wind_ms": [r"^wind(_speed)?(_ms)?$", r"^ws$"],
    "pressure_hpa": [r"^pressure(_hpa)?$", r"^slp$", r"^msl$"],
}
NUMERIC_ROLES = {"latitude", "longitude", "elevation_m", "tavg_c", "tmax_c", "tmin_c", "prcp_mm",
                 "humidity_pct", "wind_ms", "pressure_hpa", "year"}
MEASUREMENT_ROLES = ["tavg_c", "tmax_c", "tmin_c", "prcp_mm", "humidity_pct", "wind_ms", "pressure_hpa"]
PLAUSIBLE = {  # physically plausible ranges used for outlier flags
    "tavg_c": (-90, 60), "tmax_c": (-90, 62), "tmin_c": (-95, 50), "prcp_mm": (0, 2000),
    "humidity_pct": (0, 100), "wind_ms": (0, 120), "pressure_hpa": (850, 1090),
}


class IngestionError(Exception):
    pass


def detect_format(filename: str, head: bytes) -> str:
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED:
        raise IngestionError(f"Unsupported file type '{ext}'. Supported: {', '.join(sorted(SUPPORTED))}")
    fmt = SUPPORTED[ext]
    # Content sniffing guards against renamed/corrupt files.
    if fmt == "parquet" and not head.startswith(b"PAR1"):
        raise IngestionError("File has a .parquet extension but is not a Parquet file")
    if fmt == "excel" and ext == ".xlsx" and not head.startswith(b"PK"):
        raise IngestionError("File has a .xlsx extension but is not an Excel workbook")
    if fmt == "netcdf" and not (head.startswith(b"CDF") or head.startswith(b"\x89HDF")):
        raise IngestionError("File is not a NetCDF (classic or HDF5-based) file")
    if fmt == "geotiff" and head[:4] not in (b"II*\x00", b"MM\x00*"):
        raise IngestionError("File is not a TIFF image")
    if fmt in ("json", "geojson"):
        stripped = head.lstrip()
        if not stripped[:1] in (b"{", b"["):
            raise IngestionError("File does not contain JSON")
        if fmt == "json" and b'"FeatureCollection"' in head[:4096]:
            fmt = "geojson"
    if fmt == "csv" and b"\x00" in head[:4096]:
        raise IngestionError("File looks binary, not delimited text")
    return fmt


def _flatten_geojson(obj: dict) -> pd.DataFrame:
    if obj.get("type") != "FeatureCollection":
        raise IngestionError("GeoJSON must be a FeatureCollection")
    rows = []
    for feat in obj.get("features", []):
        props = dict(feat.get("properties") or {})
        geom = feat.get("geometry") or {}
        gtype = geom.get("type")
        coords = geom.get("coordinates")
        props["geometry_type"] = gtype
        if gtype == "Point" and coords:
            props.setdefault("longitude", coords[0])
            props.setdefault("latitude", coords[1])
        elif gtype in ("Polygon", "MultiPolygon") and coords:
            ring = coords[0] if gtype == "Polygon" else coords[0][0]
            lons = [c[0] for c in ring]
            lats = [c[1] for c in ring]
            # Footprint centre and bounding box of the real geometry (e.g. a satellite scene).
            props.setdefault("longitude", (min(lons) + max(lons)) / 2)
            props.setdefault("latitude", (min(lats) + max(lats)) / 2)
            props["bbox"] = json.dumps([min(lons), min(lats), max(lons), max(lats)])
        rows.append(props)
    return pd.DataFrame(rows)


def read_dataframe(path: Path, fmt: str) -> pd.DataFrame:
    try:
        if fmt == "csv":
            with open(path, "r", encoding="utf-8", errors="replace", newline="") as f:
                sample = f.read(65536)
            try:
                delimiter = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
            except csv.Error:
                delimiter = ","
            return pd.read_csv(path, sep=delimiter, low_memory=False)
        if fmt == "excel":
            return pd.read_excel(path)
        if fmt == "parquet":
            return pd.read_parquet(path)
        if fmt == "geojson":
            return _flatten_geojson(json.loads(path.read_text(encoding="utf-8")))
        if fmt == "json":
            text = path.read_text(encoding="utf-8")
            stripped = text.lstrip()
            if stripped.startswith("["):
                return pd.json_normalize(json.loads(text))
            try:
                obj = json.loads(text)
            except json.JSONDecodeError:
                return pd.read_json(io.StringIO(text), lines=True)  # NDJSON
            if obj.get("type") == "FeatureCollection":
                return _flatten_geojson(obj)
            for key in ("data", "records", "items", "observations", "scenes"):
                if isinstance(obj.get(key), list):
                    return pd.json_normalize(obj[key])
            return pd.json_normalize([obj])
        if fmt == "geotiff":
            from .raster import RasterError, read_geotiff
            try:
                df, meta = read_geotiff(path)
            except RasterError as e:
                raise IngestionError(str(e)) from e
            df.attrs["raster"] = meta
            return df
        if fmt == "netcdf":
            import xarray as xr
            engine = "scipy" if path.read_bytes()[:3] == b"CDF" else "h5netcdf"
            with xr.open_dataset(path, engine=engine) as ds:
                if int(np.prod([ds.sizes[d] for d in ds.sizes])) > 5_000_000:
                    raise IngestionError("NetCDF grid too large to tabulate (>5M cells); subset it first")
                return ds.to_dataframe().reset_index()
    except IngestionError:
        raise
    except Exception as e:
        raise IngestionError(f"Could not parse {fmt.upper()} file: {e}") from e
    raise IngestionError(f"Unsupported format {fmt}")


def suggest_mapping(columns: list[str]) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for role, patterns in ROLE_PATTERNS.items():
        for col in columns:
            norm = re.sub(r"[\s\-]+", "_", str(col).strip().lower())
            if col in mapping.values():
                continue
            if any(re.match(p, norm) for p in patterns):
                mapping[role] = col
                break
    return mapping


def _jsonable(v: Any) -> Any:
    if v is None:
        return None
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating, float)):
        return None if math.isnan(v) or math.isinf(v) else float(v)
    if isinstance(v, (pd.Timestamp, datetime)):
        return v.isoformat()
    if isinstance(v, (np.bool_,)):
        return bool(v)
    if isinstance(v, (list, dict)):
        return v
    try:
        if pd.isna(v):
            return None
    except (TypeError, ValueError):
        pass
    return str(v) if not isinstance(v, (int, str, bool)) else v


def profile_dataframe(df: pd.DataFrame, mapping: dict[str, str] | None = None) -> dict[str, Any]:
    mapping = mapping or suggest_mapping(list(df.columns))
    n = len(df)
    columns = []
    for col in df.columns:
        s = df[col]
        info: dict[str, Any] = {"name": str(col), "dtype": str(s.dtype), "missing": int(s.isna().sum()),
                                "unique": int(s.nunique(dropna=True)) if n <= 2_000_000 else None}
        if pd.api.types.is_numeric_dtype(s):
            desc = s.describe()
            info.update({k: _jsonable(desc.get(k)) for k in ("min", "max", "mean", "std")})
        columns.append(info)

    issues: dict[str, Any] = {}
    issues["duplicate_rows"] = int(df.duplicated().sum())
    key_cols = [mapping[r] for r in ("station_id", "date") if r in mapping]
    issues["duplicate_keys"] = int(df.duplicated(subset=key_cols).sum()) if len(key_cols) == 2 else None

    invalid_coords = None
    if "latitude" in mapping and "longitude" in mapping:
        lat = pd.to_numeric(df[mapping["latitude"]], errors="coerce")
        lon = pd.to_numeric(df[mapping["longitude"]], errors="coerce")
        bad = lat.isna() | lon.isna() | (lat.abs() > 90) | (lon.abs() > 180)
        invalid_coords = int(bad.sum())
    issues["invalid_coordinates"] = invalid_coords

    invalid_ts = None
    temporal = None
    if "date" in mapping:
        raw = df[mapping["date"]]
        ts = pd.to_datetime(raw, errors="coerce", utc=True, format="mixed")
        future = ts > pd.Timestamp.now(tz="UTC") + pd.Timedelta(days=1)
        invalid_ts = int(((ts.isna() & raw.notna()) | future).sum())
        if ts.notna().any():
            temporal = {"start": ts.min().isoformat(), "end": ts.max().isoformat()}
    elif "year" in mapping:
        yr = pd.to_numeric(df[mapping["year"]], errors="coerce")
        invalid_ts = int((yr.isna() | (yr < 1700) | (yr > datetime.now().year + 1)).sum())
        if yr.notna().any():
            temporal = {"start": f"{int(yr.min())}-01-01", "end": f"{int(yr.max())}-12-31"}
    issues["invalid_timestamps"] = invalid_ts

    outliers = {}
    for role, (lo, hi) in PLAUSIBLE.items():
        if role in mapping:
            v = pd.to_numeric(df[mapping[role]], errors="coerce")
            outliers[role] = int(((v < lo) | (v > hi)).sum())
    issues["outliers"] = outliers

    geo = None
    if "latitude" in mapping and "longitude" in mapping:
        lat = pd.to_numeric(df[mapping["latitude"]], errors="coerce")
        lon = pd.to_numeric(df[mapping["longitude"]], errors="coerce")
        ok = lat.between(-90, 90) & lon.between(-180, 180)
        if ok.any():
            geo = {"min_lat": float(lat[ok].min()), "max_lat": float(lat[ok].max()),
                   "min_lon": float(lon[ok].min()), "max_lon": float(lon[ok].max()),
                   "points": int(pd.concat([lat[ok], lon[ok]], axis=1).drop_duplicates().shape[0])}

    # Quality score: 100 minus weighted error ratios (missing 40%, duplicates 20%, invalid
    # coordinates 15%, invalid timestamps 15%, implausible values 10%).
    total_cells = max(1, n * max(1, len(df.columns)))
    missing_ratio = sum(c["missing"] for c in columns) / total_cells
    rows = max(1, n)
    penalty = 0.40 * missing_ratio + 0.20 * issues["duplicate_rows"] / rows
    penalty += 0.15 * (invalid_coords or 0) / rows + 0.15 * (invalid_ts or 0) / rows
    penalty += 0.10 * min(1.0, sum(outliers.values()) / rows)
    quality = round(max(0.0, 100.0 * (1 - penalty)), 1)

    preview = [{str(k): _jsonable(v) for k, v in row.items()} for row in df.head(20).to_dict(orient="records")]
    return {"row_count": n, "column_count": len(df.columns), "columns": columns, "suggested_mapping": mapping,
            "issues": issues, "missing_ratio": round(missing_ratio, 4), "quality_score": quality,
            "temporal_coverage": temporal, "geographic_coverage": geo, "preview": preview,
            **({"raster": df.attrs["raster"]} if "raster" in df.attrs else {})}


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:48] or "dataset"


def normalise(df: pd.DataFrame, mapping: dict[str, str], options: dict[str, Any]) -> pd.DataFrame:
    rename = {src: role for role, src in mapping.items() if src in df.columns}
    out = df.rename(columns=rename).copy()
    for role in NUMERIC_ROLES & set(out.columns):
        out[role] = pd.to_numeric(out[role], errors="coerce")
    unit = options.get("temperature_unit", "C")
    for role in ("tavg_c", "tmax_c", "tmin_c"):
        if role in out.columns:
            if unit == "F":
                out[role] = (out[role] - 32) * 5 / 9
            elif unit == "K":
                out[role] = out[role] - 273.15
    if "date" in out.columns:
        out["date"] = pd.to_datetime(out["date"], errors="coerce", utc=True, format="mixed")
        if options.get("drop_invalid_timestamps", True):
            out = out[out["date"].notna()]
    if {"latitude", "longitude"} <= set(out.columns) and options.get("drop_invalid_coordinates", True):
        out = out[out["latitude"].between(-90, 90) & out["longitude"].between(-180, 180)]
    if options.get("drop_duplicates", True):
        out = out.drop_duplicates()
        if {"station_id", "date"} <= set(out.columns):
            out = out.drop_duplicates(subset=["station_id", "date"], keep="first")
    if options.get("flag_outliers", True):
        for role, (lo, hi) in PLAUSIBLE.items():
            if role in out.columns:
                out.loc[(out[role] < lo) | (out[role] > hi), role] = np.nan  # implausible -> missing
    return out


async def _progress(dataset_id, stage: str, pct: float, message: str) -> None:
    await get_db().datasets.update_one({"_id": dataset_id}, {"$set": {
        "ingestion.stage": stage, "ingestion.progress": round(pct, 1), "ingestion.message": message,
        "updated_at": utcnow()}, "$push": {"ingestion.log": {"at": utcnow(), "stage": stage, "message": message}}})


def _partition_frames(df: pd.DataFrame) -> list[tuple[str, pd.DataFrame]]:
    if "date" not in df.columns:
        return [("", df)]
    parts = []
    keys = ["region"] if "region" in df.columns and df["region"].notna().any() else []
    years = df["date"].dt.year
    group_cols = [df[k].fillna("unknown") for k in keys] + [years]
    for gkey, g in df.groupby(group_cols, sort=True):
        gkey = gkey if isinstance(gkey, tuple) else (gkey,)
        segs = []
        if keys:
            segs.append(f"region={slugify(str(gkey[0]))}")
        segs.append(f"year={int(gkey[-1])}")
        parts.append(("/".join(segs), g))
    return parts


def _csv_bytes(df: pd.DataFrame) -> bytes:
    d = df.copy()
    if "date" in d.columns:
        has_time = (d["date"].dt.hour != 0).any() or (d["date"].dt.minute != 0).any()
        d["date"] = d["date"].dt.strftime("%Y-%m-%dT%H:%M:%SZ" if has_time else "%Y-%m-%d")
    return d.to_csv(index=False).encode()


async def process_dataset(dataset_id) -> None:
    """Background ingestion of a staged dataset."""
    db = get_db()
    ds = await db.datasets.find_one({"_id": dataset_id})
    if ds is None:
        return
    storage = get_storage()
    staged = Path(ds["staging_path"])
    try:
        await db.datasets.update_one({"_id": dataset_id}, {"$set": {"status": "processing", "ingestion.started_at": utcnow()}})
        await _progress(dataset_id, "parsing", 5, f"Parsing {ds['file_format'].upper()} file")
        df = await asyncio.to_thread(read_dataframe, staged, ds["file_format"])
        mapping = ds.get("column_mapping") or {}
        options = ds.get("ingestion_options") or {}

        await _progress(dataset_id, "validating", 20, f"Validating {len(df):,} records")
        prof = await asyncio.to_thread(profile_dataframe, df, mapping)
        norm = await asyncio.to_thread(normalise, df, mapping, options)
        dropped = len(df) - len(norm)

        encrypt = (ds.get("access") or {}).get("mode") == "restricted"
        if encrypt and not crypto.enabled():
            raise IngestionError("Restricted datasets are encrypted at rest, but DATA_ENCRYPTION_KEY is not configured")
        zone = "secure" if encrypt else "raw"
        await _progress(dataset_id, "storing_raw", 35, f"Uploading original file to {storage.kind.upper()}"
                        + (" (encrypted)" if encrypt else ""))
        slug = slugify(ds.get("source") or ds["name"])
        original_path = f"{zone}/{ds['category']}/original/{dataset_id}/{ds['original_filename']}" + (crypto.SUFFIX if encrypt else "")
        sha = await asyncio.to_thread(file_sha256, staged)
        if encrypt:
            await asyncio.to_thread(storage.write_bytes, original_path, crypto.encrypt(staged.read_bytes()))
        else:
            await asyncio.to_thread(storage.write_file, original_path, staged)

        await _progress(dataset_id, "partitioning", 50, "Writing partitioned, normalised data")
        base = f"{zone}/{ds['category']}/source={slug}"
        written = []
        for part, frame in await asyncio.to_thread(_partition_frames, norm):
            path = f"{base}/{part}/part-{dataset_id}.csv" if part else f"{base}/data-{dataset_id}.csv"
            data = await asyncio.to_thread(_csv_bytes, frame)
            if encrypt:
                data, path = crypto.encrypt(data), path + crypto.SUFFIX
            await asyncio.to_thread(storage.write_bytes, path, data)
            written.append({"path": path, "rows": int(len(frame)), "bytes": len(data)})

        loaded = 0
        is_observational = ds["category"] in ("weather", "sensors") and "date" in norm.columns and (
            "station_id" in norm.columns or {"latitude", "longitude"} <= set(norm.columns))
        if is_observational and options.get("load_observations", True):
            await _progress(dataset_id, "indexing", 60, "Loading observations into the query store")
            loaded = await load_observations(dataset_id, norm, ds, progress_from=60, progress_to=95)
            if loaded and "station_id" in norm.columns:
                from .quality import run_qc
                await _progress(dataset_id, "quality", 96, "Running observation quality control")
                await run_qc([str(x) for x in norm["station_id"].dropna().unique()])

        verify = (crypto.sha256(await asyncio.to_thread(crypto.read_plain, storage, original_path)) if encrypt
                  else await asyncio.to_thread(storage.checksum, original_path))
        if verify != sha:
            raise IngestionError("Integrity check failed: stored file checksum differs from upload")

        size = staged.stat().st_size
        await db.datasets.update_one({"_id": dataset_id}, {"$set": {
            "status": "ready", "record_count": int(len(norm)), "observations_loaded": loaded,
            "records_dropped": int(dropped), "quality_score": prof["quality_score"], "profile": _strip_preview(prof),
            "temporal_coverage": prof["temporal_coverage"], "geographic_coverage": prof["geographic_coverage"],
            "file_size": size, "checksum_sha256": sha, "storage": {
                "backend": storage.kind, "original": storage.absolute(original_path),
                "original_path": original_path, "normalized_base": base, "normalized_parts": written,
                "location": storage.absolute(base), "encrypted": encrypt,
                "encryption": "Fernet (AES-128-CBC + HMAC-SHA256)" if encrypt else None},
            "columns": [str(c) for c in norm.columns],
            "ingestion.progress": 100, "ingestion.stage": "completed",
            "ingestion.message": f"Ingested {len(norm):,} records ({dropped:,} dropped during validation)",
            "ingestion.finished_at": utcnow(), "updated_at": utcnow()}})
        staged.unlink(missing_ok=True)
        log.info("dataset %s ingested: %s rows", dataset_id, len(norm))
    except Exception as e:
        log.exception("ingestion failed for %s", dataset_id)
        await db.datasets.update_one({"_id": dataset_id}, {"$set": {
            "status": "failed", "ingestion.stage": "failed", "ingestion.error": str(e),
            "ingestion.message": f"Failed: {e}", "ingestion.finished_at": utcnow(), "updated_at": utcnow()}})
        from .alerts import raise_system_alert
        await raise_system_alert("ingestion_failure", f"Ingestion failed: {ds['name']}", str(e), "high",
                                 dedupe_key=f"ingest:{dataset_id}")


def _strip_preview(prof: dict) -> dict:
    return {k: v for k, v in prof.items() if k != "preview"}


async def load_observations(dataset_id, df: pd.DataFrame, ds: dict, progress_from=60, progress_to=95) -> int:
    db = get_db()
    simulated = bool(ds.get("is_simulated"))
    cols = [c for c in ["station_id", "station_name", "country", "region", "latitude", "longitude",
                        "elevation_m", *MEASUREMENT_ROLES] if c in df.columns]
    frame = df[cols + ["date"]].copy()
    if "station_id" not in frame.columns:
        frame["station_id"] = ("LOC_" + frame["latitude"].round(3).astype(str) + "_" + frame["longitude"].round(3).astype(str))
    frame["station_id"] = frame["station_id"].astype(str)
    records = frame.to_dict(orient="records")
    total = len(records)
    batch: list[dict] = []
    done = 0
    for rec in records:
        doc = {k: _jsonable(v) for k, v in rec.items() if k != "date"}
        doc = {k: v for k, v in doc.items() if v is not None}
        d = rec["date"]
        doc["date"] = d.to_pydatetime() if isinstance(d, pd.Timestamp) else d
        doc["dataset_id"] = dataset_id
        doc["simulated"] = simulated
        batch.append(doc)
        if len(batch) >= 5000:
            await db.observations.insert_many(batch, ordered=False)
            done += len(batch)
            batch = []
            await _progress(dataset_id, "indexing", progress_from + (progress_to - progress_from) * done / total,
                            f"Indexed {done:,}/{total:,} observations")
    if batch:
        await db.observations.insert_many(batch, ordered=False)
        done += len(batch)
    # Station registry with real coordinates from the dataset (never generated).
    if {"latitude", "longitude"} <= set(frame.columns):
        agg = frame.groupby("station_id").agg({c: "first" for c in frame.columns if c not in ("station_id", "date")} |
                                              {"date": ["min", "max", "count"]})
        agg.columns = ["_".join(c) if c[0] == "date" else c[0] for c in agg.columns]
        for sid, row in agg.iterrows():
            info = {k: _jsonable(row.get(k)) for k in ("station_name", "country", "region", "latitude", "longitude", "elevation_m")}
            await db.stations.update_one({"station_id": sid}, {
                "$set": {**{k: v for k, v in info.items() if v is not None}, "simulated": simulated,
                         "updated_at": utcnow()},
                "$addToSet": {"dataset_ids": dataset_id},
                "$min": {"first_date": row["date_min"].to_pydatetime()},
                "$max": {"last_date": row["date_max"].to_pydatetime()},
                "$inc": {"observation_count": int(row["date_count"])}}, upsert=True)
    return done


def staging_dir() -> Path:
    d = Path(get_settings().staging_dir)
    d.mkdir(parents=True, exist_ok=True)
    return d


def now_utc() -> datetime:
    return datetime.now(timezone.utc)
