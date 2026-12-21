#!/usr/bin/env python3
"""Job 2 - Precipitation analysis (reducer): totals, daily average, maximum rainfall, wet days."""
import os
import sys

sys.path.insert(0, os.getcwd())  # Hadoop ships -files as symlinks into the task working directory
import es_mr  # noqa: E402

for key, values in es_mr.grouped():
    n = wet = 0
    total = mx = 0.0
    for v in values:
        p = v.split(",")
        n += int(p[0]); total += float(p[1]); mx = max(mx, float(p[2])); wet += int(p[3])
    record_type, _, rest = key.partition("|")
    es_mr.output(record_type, rest, {"days": n, "total_mm": round(total, 2),
                                     "avg_daily_mm": round(total / n, 3) if n else None,
                                     "max_daily_mm": mx, "wet_days": wet})
