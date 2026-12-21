#!/usr/bin/env python3
"""Job 5 - Greenhouse gas analysis (reducer): sums by country/continent/world, year, gas and category."""
import os
import sys

sys.path.insert(0, os.getcwd())  # Hadoop ships -files as symlinks into the task working directory
import es_mr  # noqa: E402

for key, values in es_mr.grouped():
    total = sum(float(v) for v in values)
    record_type, _, rest = key.partition("|")
    es_mr.output(record_type, rest, {"value_mt": round(total, 4), "parts": len(values)})
