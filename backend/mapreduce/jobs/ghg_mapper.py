#!/usr/bin/env python3
"""Job 5 - Greenhouse gas analysis (mapper) over the Our World in Data CO2/GHG dataset.
Only values present in the data are used; empty cells are skipped (never imputed).
Units: CO2 in million tonnes; methane / nitrous oxide in million tonnes CO2-equivalent."""
import os
import sys

sys.path.insert(0, os.getcwd())  # Hadoop ships -files as symlinks into the task working directory
import es_mr  # noqa: E402

GASES = {"co2": "CO2", "methane": "CH4", "nitrous_oxide": "N2O", "total_ghg": "Total GHG"}
CATEGORIES = {"coal_co2": "Coal", "oil_co2": "Oil", "gas_co2": "Gas", "cement_co2": "Cement",
              "flaring_co2": "Flaring", "other_industry_co2": "Other industry", "land_use_change_co2": "Land-use change"}
CONTINENTS = {"Africa", "Asia", "Europe", "North America", "Oceania", "South America"}
agg = {}


def add(key, v):
    agg[key] = agg.get(key, 0.0) + v


for row in es_mr.read_rows():
    country = row.get("country", "")
    year = row.get("year", "")
    if not year.isdigit():
        es_mr.counter("InvalidYear")
        continue
    iso = (row.get("iso_code") or "").strip()
    is_country = len(iso) == 3 and not iso.startswith("OWID")
    kind = "country" if is_country else ("world" if country == "World" else ("continent" if country in CONTINENTS else None))
    if kind is None:
        es_mr.counter("SkippedAggregateRegion")
        continue
    for col, gas in GASES.items():
        v = es_mr.num(row.get(col))
        if v is None:
            es_mr.counter("Missing_" + col)
            continue
        if kind == "country":
            add("country_year|%s|%s|%s" % (country, year, gas), v)
            add("year_gas|%s|%s" % (year, gas), v)
            add("country_total|%s|%s" % (country, gas), v)
        elif kind == "world":
            add("world_year|%s|%s" % (year, gas), v)
        else:
            add("continent_year|%s|%s|%s" % (country, year, gas), v)
    if kind == "country":
        for col, cat in CATEGORIES.items():
            v = es_mr.num(row.get(col))
            if v is not None:
                add("category_year|%s|%s" % (year, cat), v)

for k, v in agg.items():
    es_mr.emit(k, repr(v))
