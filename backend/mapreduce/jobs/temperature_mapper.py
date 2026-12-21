#!/usr/bin/env python3
"""Job 1 - Temperature analysis (mapper). In-mapper combining of partial aggregates.
Value: n,sum_tavg,min,max,sum_tmax,n_tmax,sum_tmin,n_tmin"""
import os
import sys

sys.path.insert(0, os.getcwd())  # Hadoop ships -files as symlinks into the task working directory
import es_mr  # noqa: E402

agg = {}


def add(key, tavg, tmax, tmin):
    a = agg.get(key)
    if a is None:
        a = agg[key] = [0, 0.0, None, None, 0.0, 0, 0.0, 0]
    if tavg is not None:
        a[0] += 1
        a[1] += tavg
    lo = tmin if tmin is not None else tavg
    hi = tmax if tmax is not None else tavg
    if lo is not None:
        a[2] = lo if a[2] is None else min(a[2], lo)
    if hi is not None:
        a[3] = hi if a[3] is None else max(a[3], hi)
    if tmax is not None:
        a[4] += tmax
        a[5] += 1
    if tmin is not None:
        a[6] += tmin
        a[7] += 1


for row in es_mr.read_rows():
    day = es_mr.parse_day(row.get("date", ""))
    if day is None:
        es_mr.counter("InvalidTimestamp")
        continue
    tavg, tmax, tmin = es_mr.num(row.get("tavg_c")), es_mr.num(row.get("tmax_c")), es_mr.num(row.get("tmin_c"))
    if tavg is None and tmax is not None and tmin is not None:
        tavg = (tmax + tmin) / 2.0
        es_mr.counter("TavgDerivedFromMinMax")
    if tavg is None and tmax is None and tmin is None:
        es_mr.counter("MissingTemperature")
        continue
    es_mr.counter("RecordsUsed")
    y, m, _ = day
    sid = row.get("station_id") or "unknown"
    region = row.get("region") or "unknown"
    for key in ("station|%s" % sid, "region|%s" % region, "year|%d" % y, "month|%02d" % m,
                "station_year|%s|%d" % (sid, y), "station_month|%s|%d-%02d" % (sid, y, m),
                "region_year|%s|%d" % (region, y)):
        add(key, tavg, tmax, tmin)

for key, a in agg.items():
    es_mr.emit(key, ",".join("" if v is None else repr(v) for v in a))
