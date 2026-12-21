#!/usr/bin/env python3
"""Job 1 - Temperature analysis (reducer): average / min / max by station, region, year, month."""
import os
import sys

sys.path.insert(0, os.getcwd())  # Hadoop ships -files as symlinks into the task working directory
import es_mr  # noqa: E402

for key, values in es_mr.grouped():
    n = s = smax = smin = 0.0
    nmax = nmin = 0
    lo = hi = None
    for v in values:
        p = v.split(",")
        n += int(p[0]); s += float(p[1])
        if p[2]:
            lo = float(p[2]) if lo is None else min(lo, float(p[2]))
        if p[3]:
            hi = float(p[3]) if hi is None else max(hi, float(p[3]))
        smax += float(p[4]); nmax += int(p[5]); smin += float(p[6]); nmin += int(p[7])
    record_type, _, rest = key.partition("|")
    es_mr.output(record_type, rest, {
        "count": int(n), "avg_c": round(s / n, 3) if n else None, "min_c": lo, "max_c": hi,
        "avg_tmax_c": round(smax / nmax, 3) if nmax else None, "avg_tmin_c": round(smin / nmin, 3) if nmin else None})
