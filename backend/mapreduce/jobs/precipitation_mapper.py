#!/usr/bin/env python3
"""Job 2 - Precipitation analysis (mapper). Value: n,sum,max,wet_days (wet day = >= 1 mm)."""
import os
import sys

sys.path.insert(0, os.getcwd())  # Hadoop ships -files as symlinks into the task working directory
import es_mr  # noqa: E402

agg = {}

for row in es_mr.read_rows():
    day = es_mr.parse_day(row.get("date", ""))
    if day is None:
        es_mr.counter("InvalidTimestamp")
        continue
    p = es_mr.num(row.get("prcp_mm"))
    if p is None:
        es_mr.counter("MissingPrecipitation")
        continue
    if p < 0:
        es_mr.counter("NegativePrecipitationRejected")
        continue
    es_mr.counter("RecordsUsed")
    y, m, _ = day
    sid = row.get("station_id") or "unknown"
    region = row.get("region") or "unknown"
    s = es_mr.season(m)
    for key in ("station|%s" % sid, "region|%s" % region, "year|%d" % y,
                "station_year|%s|%d" % (sid, y), "station_month|%s|%d-%02d" % (sid, y, m),
                "station_season|%s|%s" % (sid, s), "region_season|%s|%s" % (region, s),
                "station_monthclim|%s|%02d" % (sid, m)):
        a = agg.setdefault(key, [0, 0.0, 0.0, 0])
        a[0] += 1; a[1] += p; a[2] = max(a[2], p); a[3] += 1 if p >= 1.0 else 0

for key, a in agg.items():
    es_mr.emit(key, "%d,%r,%r,%d" % tuple(a))
