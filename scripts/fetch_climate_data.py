"""Download the real public climate datasets used by EarthScape.

Sources (both public, no API key):
  * NOAA NCEI GHCN-Daily, per-station files
    https://www.ncei.noaa.gov/pub/data/ghcn/daily/by_station/<ID>.csv.gz
    Station coordinates come from ghcnd-stations.txt in the same archive.
  * Our World in Data CO2 and greenhouse-gas dataset
    https://github.com/owid/co2-data  (owid-co2-data.csv)

Output (data/raw/, git-ignored):
  ghcn_daily_stations.csv    one row per station day, temperatures in deg C, precipitation in mm
  ghcn_stations.csv          station metadata with real coordinates
  owid_co2_data.csv          emissions dataset, unmodified

Usage:  python scripts/fetch_climate_data.py [--start-year 1970]
"""
from __future__ import annotations

import argparse
import csv
import gzip
import io
import sys
import urllib.request
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
GHCN = "https://www.ncei.noaa.gov/pub/data/ghcn/daily"
OWID = "https://raw.githubusercontent.com/owid/co2-data/master/owid-co2-data.csv"

# Station id -> (country as named in the OWID dataset, continent/region)
STATIONS = {
    "USW00094728": ("United States", "North America"),
    "USW00023174": ("United States", "North America"),
    "UKM00003772": ("United Kingdom", "Europe"),
    "GM000003342": ("Germany", "Europe"),
    "RSM00027612": ("Russia", "Europe"),
    "IN022021900": ("India", "Asia"),
    "CHM00054511": ("China", "Asia"),
    "JA000047662": ("Japan", "Asia"),
    "ASN00066062": ("Australia", "Oceania"),
    "KE000063740": ("Kenya", "Africa"),
    "BR00E3-0520": ("Brazil", "South America"),
}
ELEMENTS = {"TMAX": "tmax_c", "TMIN": "tmin_c", "TAVG": "tavg_c", "PRCP": "prcp_mm"}


def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "earthscape-data-fetch/1.0"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def station_metadata() -> dict[str, dict]:
    text = fetch(f"{GHCN}/ghcnd-stations.txt").decode("ascii", "replace")
    meta = {}
    for line in text.splitlines():
        sid = line[0:11]
        if sid in STATIONS:
            meta[sid] = {
                "station_id": sid,
                "name": line[41:71].strip().title(),
                "latitude": float(line[12:20]),
                "longitude": float(line[21:30]),
                "elevation_m": float(line[31:37]),
                "country": STATIONS[sid][0],
                "region": STATIONS[sid][1],
            }
    return meta


def station_rows(sid: str, start_year: int) -> list[dict]:
    raw = gzip.decompress(fetch(f"{GHCN}/by_station/{sid}.csv.gz")).decode()
    days: dict[str, dict] = defaultdict(dict)
    for rec in csv.reader(io.StringIO(raw)):
        # ID, YYYYMMDD, ELEMENT, VALUE, MFLAG, QFLAG, SFLAG, OBS-TIME
        date, element, value, qflag = rec[1], rec[2], rec[3], rec[5]
        if element not in ELEMENTS or int(date[:4]) < start_year:
            continue
        if qflag.strip():  # value failed a NOAA quality check: treat as missing
            continue
        days[date][ELEMENTS[element]] = int(value) / 10.0  # tenths of a unit
    rows = []
    for date in sorted(days):
        d = days[date]
        tavg = d.get("tavg_c")
        if tavg is None and "tmax_c" in d and "tmin_c" in d:
            tavg = round((d["tmax_c"] + d["tmin_c"]) / 2, 2)
        rows.append({
            "date": f"{date[:4]}-{date[4:6]}-{date[6:]}",
            "tmax_c": d.get("tmax_c"), "tmin_c": d.get("tmin_c"),
            "tavg_c": tavg, "prcp_mm": d.get("prcp_mm"),
        })
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start-year", type=int, default=1970)
    args = ap.parse_args()
    RAW.mkdir(parents=True, exist_ok=True)

    meta = station_metadata()
    missing = set(STATIONS) - set(meta)
    if missing:
        print(f"warning: no metadata for {sorted(missing)}", file=sys.stderr)
    with open(RAW / "ghcn_stations.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(next(iter(meta.values())).keys()))
        w.writeheader()
        w.writerows(meta.values())

    cols = ["station_id", "station_name", "country", "region", "latitude", "longitude",
            "elevation_m", "date", "tmax_c", "tmin_c", "tavg_c", "prcp_mm"]
    total = 0
    with open(RAW / "ghcn_daily_stations.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for sid, m in meta.items():
            rows = station_rows(sid, args.start_year)
            for r in rows:
                w.writerow({"station_id": sid, "station_name": m["name"], "country": m["country"],
                            "region": m["region"], "latitude": m["latitude"], "longitude": m["longitude"],
                            "elevation_m": m["elevation_m"], **r})
            total += len(rows)
            print(f"{sid} {m['name']}: {len(rows)} days")
    print(f"GHCN-Daily rows written: {total}")

    (RAW / "owid_co2_data.csv").write_bytes(fetch(OWID))
    print("OWID CO2 dataset saved")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
