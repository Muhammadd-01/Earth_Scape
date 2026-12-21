#!/usr/bin/env python3
"""Job 4 - Data quality analysis (reducer). Duplicate keys are emitted only when seen more than once."""
import os
import sys

sys.path.insert(0, os.getcwd())  # Hadoop ships -files as symlinks into the task working directory
import es_mr  # noqa: E402

for key, values in es_mr.grouped():
    total = sum(int(v) for v in values)
    record_type, _, rest = key.partition("|")
    if record_type == "dupkey":
        if total > 1:
            sid, _, day = rest.partition("|")
            es_mr.output("duplicate", rest, {"station_id": sid, "date": day, "occurrences": total})
            es_mr.counter("DuplicateKeys")
        continue
    es_mr.output(record_type, rest, {"count": total})
