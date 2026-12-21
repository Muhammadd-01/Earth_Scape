#!/usr/bin/env python3
"""Job 4 - Data quality analysis (mapper): missing values, duplicates, invalid coordinates and
timestamps, physically implausible values (outliers)."""
from datetime import date

import os
import sys

sys.path.insert(0, os.getcwd())  # Hadoop ships -files as symlinks into the task working directory
import es_mr  # noqa: E402

agg = {}
TODAY = date.today()


def inc(key, n=1):
    agg[key] = agg.get(key, 0) + n


for row in es_mr.read_rows():
    sid = row.get("station_id") or row.get("sensor_id") or "unknown"
    inc("total|rows"); inc("station_rows|%s" % sid)
    d = row.get("date", "")
    day = es_mr.parse_day(d)
    if day is None or date(*day) > TODAY:
        inc("invalid|timestamp"); inc("station_invalid|%s|timestamp" % sid)
    else:
        es_mr.emit("dupkey|%s|%s" % (sid, d[:10]), "1")
    if "latitude" in row and "longitude" in row:
        lat, lon = es_mr.num(row["latitude"]), es_mr.num(row["longitude"])
        if lat is None or lon is None or abs(lat) > 90 or abs(lon) > 180:
            inc("invalid|coordinates"); inc("station_invalid|%s|coordinates" % sid)
    for field, (lo, hi) in es_mr.PLAUSIBLE.items():
        if field not in row:
            continue
        v = es_mr.num(row[field])
        if v is None:
            inc("missing|%s" % field); inc("station_missing|%s|%s" % (sid, field))
        elif v < lo or v > hi:
            inc("outlier|%s" % field); inc("station_outlier|%s|%s" % (sid, field))
    tx, tn = es_mr.num(row.get("tmax_c")), es_mr.num(row.get("tmin_c"))
    if tx is not None and tn is not None and tn > tx:
        inc("inconsistent|tmin_gt_tmax"); inc("station_invalid|%s|tmin_gt_tmax" % sid)

for k, v in agg.items():
    es_mr.emit(k, str(v))
