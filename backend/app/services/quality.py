"""Observation quality control.

Rule `isolated_spike` (daily mean temperature): a value is suspect when all of these hold
  * it is more than 5 standard deviations from the station's calendar-month mean,
  * it differs by more than 6 °C from the median of the surrounding ±3 days, and
  * no maximum/minimum temperature was reported that day to corroborate it.
Real multi-day extremes (heatwaves, cold waves) are corroborated by neighbours or by Tmax/Tmin and are kept.

Flagged values are never deleted or changed: the document gets `qc_flag`, and analytics and model
training ignore flagged temperatures, so the original reading stays auditable.
"""
from __future__ import annotations

import logging
from typing import Any

import numpy as np
import pandas as pd
from pymongo import UpdateMany

from ..core.db import get_db, utcnow

log = logging.getLogger("earthscape.quality")
FLAG = "isolated_spike"


def find_spikes(g: pd.DataFrame) -> pd.Series:
    """g: one station's daily rows with date, tavg_c, tmax_c, tmin_c. Returns a boolean mask (same index)."""
    g = g.sort_values("date")
    t = g["tavg_c"].astype(float)
    month = pd.to_datetime(g["date"]).dt.month
    z = (t - t.groupby(month).transform("mean")) / t.groupby(month).transform("std")
    neigh = pd.concat([t.shift(k) for k in (-3, -2, -1, 1, 2, 3)], axis=1).median(axis=1)
    unsupported = g["tmax_c"].isna() & g["tmin_c"].isna()
    return (z.abs() > 5) & ((t - neigh).abs() > 6) & unsupported


async def run_qc(station_ids: list[str] | None = None) -> dict[str, Any]:
    db = get_db()
    q: dict[str, Any] = {"simulated": False, "tavg_c": {"$ne": None}}
    if station_ids:
        q["station_id"] = {"$in": station_ids}
    rows = await db.observations.find(q, {"_id": 1, "station_id": 1, "date": 1, "tavg_c": 1, "tmax_c": 1, "tmin_c": 1}).to_list(None)
    df = pd.DataFrame(rows)
    if df.empty:
        return {"checked": 0, "flagged": 0, "by_station": {}}
    for c in ("tmax_c", "tmin_c"):
        if c not in df:
            df[c] = np.nan
    flagged_ids, by_station = [], {}
    for sid, g in df.groupby("station_id"):
        if g["tavg_c"].notna().sum() < 365:
            continue
        mask = find_spikes(g)
        ids = g.loc[mask[mask].index, "_id"].tolist()
        if ids:
            by_station[sid] = len(ids)
            flagged_ids += ids
    scope = {"station_id": {"$in": station_ids}} if station_ids else {}
    ops = [UpdateMany({**scope, "qc_flag": FLAG, "_id": {"$nin": flagged_ids}}, {"$unset": {"qc_flag": "", "qc_at": ""}})]
    if flagged_ids:
        ops.append(UpdateMany({"_id": {"$in": flagged_ids}}, {"$set": {"qc_flag": FLAG, "qc_at": utcnow()}}))
    await db.observations.bulk_write(ops)
    log.info("QC: %s observations checked, %s flagged", len(df), len(flagged_ids))
    return {"checked": int(len(df)), "flagged": len(flagged_ids), "by_station": by_station, "rule": FLAG}
