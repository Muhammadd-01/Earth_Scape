"""MapReduce jobs: the mapper/reducer scripts produce correct aggregates (checked against pandas)."""
import io
import subprocess
import sys

import pandas as pd

from app.services.mapreduce import JOBS_DIR

from .conftest import synthetic_csv


def _run_streaming(script: str, csv_text: str) -> list[tuple[str, str, dict]]:
    """Simulate Hadoop Streaming: map → sort → reduce, using the real job scripts."""
    import json
    mapped = subprocess.run([sys.executable, str(JOBS_DIR / f"{script}_mapper.py")], input=csv_text, capture_output=True,
                            text=True, cwd=JOBS_DIR, check=True).stdout
    shuffled = "".join(sorted(mapped.splitlines(keepends=True)))
    reduced = subprocess.run([sys.executable, str(JOBS_DIR / f"{script}_reducer.py")], input=shuffled, capture_output=True,
                             text=True, cwd=JOBS_DIR, check=True).stdout
    out = []
    for line in reduced.splitlines():
        rt, key, val = line.split("\t", 2)
        out.append((rt, key, json.loads(val)))
    return out


def _normalised_csv() -> str:
    """Partition files carry a header row with the normalised column names, as the synthetic CSV does."""
    return synthetic_csv(years=(2000, 2002), spike=None).decode()


def test_temperature_job_matches_pandas():
    csv_text = _normalised_csv()
    out = _run_streaming("temperature", csv_text)
    station_year = {k: v for rt, k, v in out if rt == "station_year"}
    df = pd.read_csv(io.BytesIO(synthetic_csv(years=(2000, 2002), spike=None)))
    df["year"] = df.date.str[:4].astype(int)
    expected = df.groupby(["station_id", "year"]).tavg_c.mean()
    for (sid, year), mean in expected.items():
        got = station_year[f"{sid}|{year}"]
        assert abs(got["avg_c"] - mean) < 0.01, (sid, year, got, mean)
        assert got["max_c"] == df[(df.station_id == sid) & (df.year == year)].tmax_c.max()


def test_precipitation_job_totals_match_pandas():
    out = _run_streaming("precipitation", _normalised_csv())
    station_year = {k: v for rt, k, v in out if rt == "station_year"}
    df = pd.read_csv(io.BytesIO(synthetic_csv(years=(2000, 2002), spike=None)))
    df["year"] = df.date.str[:4].astype(int)
    for (sid, year), total in df.groupby(["station_id", "year"]).prcp_mm.sum().items():
        assert abs(station_year[f"{sid}|{year}"]["total_mm"] - total) < 0.05


def test_quality_job_counts_rows():
    out = _run_streaming("quality", _normalised_csv())
    total = [v for rt, k, v in out if rt == "total"][0]
    assert total["count"] == len(_normalised_csv().splitlines()) - 1  # minus header


async def test_jobs_run_through_api_on_local_engine(jobs_done):
    for jt, job in jobs_done.items():
        assert job["status"] == "succeeded", (jt, job.get("error"), (job.get("logs") or [])[-5:])
        assert job["engine"] == "local"
        assert "not distributed" in job["engine_reason"].lower() or "local" in job["engine_reason"].lower()
        assert job["results"]["records"] > 0


async def test_trend_job_recovers_injected_warming(client, admin_h, jobs_done):
    jid = jobs_done["climate_trends"]["id"]
    r = await client.get(f"/api/jobs/{jid}/results", params={"record_type": "trend"}, headers=admin_h)
    trends = {x["key"]: x["values"] for x in r.json()["items"]}
    # The synthetic series carries +0.3 °C/decade; the OLS slope should be close to that.
    for sid in ("TEST0001", "TEST0002", "TEST0003"):
        assert abs(trends[sid]["slope_c_per_decade"] - 0.3) < 0.25, trends[sid]


async def test_hadoop_engine_request_fails_clearly_when_cluster_unavailable(client, admin_h, dataset):
    # Test settings use local storage, so a Hadoop run must be refused rather than silently substituted.
    r = await client.post("/api/jobs", json={"job_type": "data_quality", "dataset_ids": [dataset["id"]], "engine": "hadoop"}, headers=admin_h)
    assert r.status_code == 422
    assert "hadoop" in r.json()["detail"].lower()
