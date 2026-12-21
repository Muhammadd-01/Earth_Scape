"""Load the downloaded public datasets through the real API (upload -> validate -> commit -> ingest)
and optionally run every MapReduce job and ML model. Uses the seed admin account.

Usage (backend running on :8000, from backend/):
    .venv\\Scripts\\python -m scripts.load_demo_data [--jobs] [--ml] [--engine auto|hadoop|local]
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import httpx

from app.core.config import PROJECT_DIR, get_settings

API = "http://127.0.0.1:8000/api"
RAW = PROJECT_DIR / "data" / "raw"

DATASETS = [
    {"file": "ghcn_daily_stations.csv", "category": "weather",
     "name": "GHCN-Daily — 11 global stations (1970–present)",
     "source": "NOAA NCEI Global Historical Climatology Network – Daily",
     "description": "Daily maximum, minimum and mean temperature and precipitation from 11 long-record weather "
                    "stations on six continents. Values with NOAA quality flags removed. Units: °C, mm."},
    {"file": "owid_co2_data.csv", "category": "emissions",
     "name": "OWID CO2 and Greenhouse Gas Emissions",
     "source": "Our World in Data — github.com/owid/co2-data",
     "description": "Annual CO2 (by source), methane, nitrous oxide and total GHG emissions by country, continent and world."},
]


def wait(client: httpx.Client, path: str, done, timeout: float = 1800, label: str = "") -> dict:
    start = time.time()
    while time.time() - start < timeout:
        r = client.get(path)
        r.raise_for_status()
        body = r.json()
        if done(body):
            return body
        time.sleep(3)
    raise TimeoutError(label or path)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", action="store_true")
    ap.add_argument("--ml", action="store_true")
    ap.add_argument("--engine", default=None)
    args = ap.parse_args()
    s = get_settings()
    c = httpx.Client(base_url=API, timeout=600)
    tok = c.post("/auth/login", json={"email": s.seed_admin_email, "password": s.seed_admin_password}).json()["access_token"]
    c.headers["Authorization"] = f"Bearer {tok}"

    existing = {d["name"] for d in c.get("/datasets", params={"page_size": 100}).json()["items"] if d["status"] == "ready"}
    for spec in DATASETS:
        if spec["name"] in existing:
            print(f"already ingested: {spec['name']}")
            continue
        path = RAW / spec["file"]
        if not path.exists():
            print(f"missing {path}; run scripts/fetch_climate_data.py first", file=sys.stderr)
            return 1
        print(f"uploading {path.name} ({path.stat().st_size / 1e6:.1f} MB)")
        with open(path, "rb") as f:
            r = c.post("/datasets/upload", files={"file": (path.name, f, "text/csv")}, data={"category": spec["category"]})
        r.raise_for_status()
        ds = r.json()
        prof = ds["profile"]
        print(f"  validated: {prof['row_count']:,} rows, quality {prof['quality_score']}, mapping {prof['suggested_mapping']}")
        r = c.post(f"/datasets/{ds['id']}/commit", json={
            "name": spec["name"], "description": spec["description"], "source": spec["source"],
            "category": spec["category"], "column_mapping": prof["suggested_mapping"],
            "load_observations": spec["category"] == "weather"})
        r.raise_for_status()
        final = wait(c, f"/datasets/{ds['id']}", lambda b: b["status"] in ("ready", "failed"), label="ingestion")
        print(f"  {final['status']}: {final['ingestion']['message']}")
        if final["status"] != "ready":
            return 1

    if args.jobs:
        for jt in ["data_quality", "temperature_analysis", "precipitation_analysis", "climate_trends", "ghg_analysis"]:
            r = c.post("/jobs", json={"job_type": jt, "engine": args.engine})
            if r.status_code != 201:
                print(f"{jt}: could not start: {r.text}")
                continue
            job = r.json()
            print(f"{jt}: started on engine={job['engine']} ({job['engine_reason']})")
            fin = wait(c, f"/jobs/{job['id']}", lambda b: b["status"] in ("succeeded", "failed", "cancelled"), label=jt)
            print(f"  {fin['status']} in {fin.get('duration_seconds')} s; results {fin.get('results')}; error {fin.get('error')}")

    if args.ml:
        stations = c.get("/storage/stations").json()
        tasks = [c.post("/ml/anomalies/run", json={}).json(), c.post("/ml/train/impact").json(),
                 c.post("/ml/correlation/run").json()]
        for st in stations:
            tasks.append(c.post("/ml/train/trend", json={"station_id": st["station_id"], "horizon_months": 24}).json())
        ids = {t["id"] for t in tasks}
        print(f"started {len(ids)} ML task(s)")
        fin = wait(c, "/ml/tasks", lambda b: all(t["status"] in ("succeeded", "failed") for t in b if t["id"] in ids),
                   label="ml")
        for t in fin:
            if t["id"] in ids:
                print(f"  {t['id']}: {t['status']} {t.get('error') or ''}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
