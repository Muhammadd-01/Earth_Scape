"""Shared helpers for EarthScape Hadoop Streaming jobs (Python 3 standard library only).

Shipped to every task with `-files`, so mappers/reducers can `import es_mr`.
Output convention for every reducer:  <record_type> TAB <key> TAB <json payload>
"""
import csv
import json
import os
import sys
from datetime import date

KNOWN_HEADER_TOKENS = {"station_id", "date", "country", "year", "iso_code", "sensor_id"}
PLAUSIBLE = {"tavg_c": (-90, 60), "tmax_c": (-90, 62), "tmin_c": (-95, 50), "prcp_mm": (0, 2000),
             "humidity_pct": (0, 100), "wind_ms": (0, 120), "pressure_hpa": (850, 1090)}


def counter(name, amount=1, group="EarthScape"):
    """Hadoop Streaming counter protocol (also parsed by the local runner)."""
    sys.stderr.write("reporter:counter:%s,%s,%d\n" % (group, name, amount))


def status(message):
    sys.stderr.write("reporter:status:%s\n" % message)


def read_rows(stream=None):
    """Yield dict rows from CSV on stdin. Header lines (one per input file) reset the schema.
    ES_COLUMNS (comma separated, passed with -cmdenv) is the schema for splits without a header."""
    stream = stream or sys.stdin
    env_cols = os.environ.get("ES_COLUMNS")
    cols = env_cols.split(",") if env_cols else None
    for fields in csv.reader(stream):
        if not fields:
            continue
        if fields[0].strip().lower() in KNOWN_HEADER_TOKENS and any(f.strip().lower() in KNOWN_HEADER_TOKENS for f in fields):
            cols = [f.strip() for f in fields]
            continue
        if cols is None or len(fields) != len(cols):
            counter("MalformedLines")
            continue
        yield dict(zip(cols, fields))


def num(value):
    if value is None:
        return None
    value = value.strip()
    if value == "" or value.lower() in ("nan", "null", "none", "na"):
        return None
    try:
        v = float(value)
    except ValueError:
        return None
    if v != v:  # NaN
        return None
    return v


def parse_day(value):
    """Return (year, month, day) for 'YYYY-MM-DD[...]' or None if invalid."""
    try:
        y, m, d = int(value[0:4]), int(value[5:7]), int(value[8:10])
        date(y, m, d)
        return y, m, d
    except (ValueError, TypeError, IndexError):
        return None


def season(month):
    # Meteorological seasons named for the northern hemisphere; the backend relabels by latitude.
    return {12: "DJF", 1: "DJF", 2: "DJF", 3: "MAM", 4: "MAM", 5: "MAM",
            6: "JJA", 7: "JJA", 8: "JJA", 9: "SON", 10: "SON", 11: "SON"}[month]


def emit(key, value):
    sys.stdout.write("%s\t%s\n" % (key, value))


def output(record_type, key, payload):
    sys.stdout.write("%s\t%s\t%s\n" % (record_type, key, json.dumps(payload, separators=(",", ":"))))


def grouped(stream=None):
    """Yield (key, [values]) from sorted mapper output."""
    stream = stream or sys.stdin
    current, values = None, []
    for line in stream:
        line = line.rstrip("\n")
        if not line:
            continue
        key, _, value = line.partition("\t")
        if key != current:
            if current is not None:
                yield current, values
            current, values = key, []
        values.append(value)
    if current is not None:
        yield current, values
