#!/usr/bin/env python3
"""Job 3 - Climate trend analysis (mapper). Keyed by station so one reducer call sees its full history.
Value: Y|year|sum|n  or  S|year|season|sum|n"""
import os
import sys

sys.path.insert(0, os.getcwd())  # Hadoop ships -files as symlinks into the task working directory
import es_mr  # noqa: E402

agg = {}
meta = {}
for row in es_mr.read_rows():
    day = es_mr.parse_day(row.get("date", ""))
    t = es_mr.num(row.get("tavg_c"))
    if t is None:
        tx, tn = es_mr.num(row.get("tmax_c")), es_mr.num(row.get("tmin_c"))
        t = (tx + tn) / 2.0 if tx is not None and tn is not None else None
    if day is None or t is None:
        es_mr.counter("SkippedIncomplete")
        continue
    y, m, _ = day
    sid = row.get("station_id") or "unknown"
    meta[sid] = (row.get("region") or "unknown", row.get("latitude") or "")
    s = es_mr.season(m)
    # December belongs to the following year's DJF season.
    sy = y + 1 if m == 12 else y
    for k in (("Y", sid, str(y)), ("S", sid, "%d|%s" % (sy, s))):
        a = agg.setdefault(k, [0.0, 0])
        a[0] += t; a[1] += 1

for (kind, sid, rest), (s, n) in agg.items():
    region, lat = meta.get(sid, ("unknown", ""))
    es_mr.emit(sid, "%s|%s|%r|%d|%s|%s" % (kind, rest, s, n, region, lat))
