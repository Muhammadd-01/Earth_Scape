"""Dashboard KPIs and charts, data explorer, geospatial data, global search and Tableau exports.
Every number is computed from MongoDB or from stored MapReduce results; each chart reports its source."""
from __future__ import annotations

import io
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response

from ..core.db import get_db, serialize, utcnow
from ..core.deps import CurrentUser, has_permission, require
from ..services.mapreduce import latest_results
from .datasets import _frame_response, access_filter

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


def _src(job: dict | None) -> dict | None:
    return {"type": "mapreduce", "job_id": job["id"], "job": job["name"], "engine": job["engine"],
            "finished_at": job["finished_at"], "output": job["output_location"]} if job else None


def _date_match(start: str | None, end: str | None) -> dict:
    m: dict = {}
    if start:
        m["$gte"] = datetime.fromisoformat(start).replace(tzinfo=timezone.utc)
    if end:
        m["$lte"] = datetime.fromisoformat(end).replace(tzinfo=timezone.utc) + timedelta(days=1)
    return m


@router.get("/overview")
async def overview(user=Depends(require("data:explore"))):
    db = get_db()
    ds_filter = {"status": "ready", **access_filter(user)}
    datasets = await db.datasets.count_documents(ds_filter)
    rec = await db.datasets.aggregate([{"$match": ds_filter}, {"$group": {"_id": None, "n": {"$sum": "$record_count"}}}]).to_list(1)
    stations = await db.stations.count_documents({"simulated": {"$ne": True}})
    sensors_active = await db.sensors.count_documents({"last_seen_at": {"$gte": utcnow() - timedelta(minutes=5)}})
    temp_job, overall = await latest_results("temperature_analysis", "station")
    avg_temp = None
    if overall:
        tot = sum(r["values"]["avg_c"] * r["values"]["count"] for r in overall if r["values"]["avg_c"] is not None)
        n = sum(r["values"]["count"] for r in overall if r["values"]["avg_c"] is not None)
        avg_temp = round(tot / n, 2) if n else None
    last12 = await db.observations.aggregate([
        {"$match": {"simulated": False, "date": {"$gte": utcnow() - timedelta(days=365)}}},
        {"$group": {"_id": None, "t": {"$avg": "$tavg_c"}, "n": {"$sum": 1}}}]).to_list(1)
    kpis = {
        "total_datasets": datasets,
        "total_records": int(rec[0]["n"]) if rec else 0,
        "active_data_sources": {"stations": stations, "live_sensors": sensors_active,
                                "datasets": datasets},
        "average_temperature_c": avg_temp,
        "average_temperature_source": _src(temp_job),
        "average_temperature_last_12m_c": round(last12[0]["t"], 2) if last12 and last12[0]["t"] is not None else None,
        "detected_anomalies": await db.anomalies.count_documents({}),
        "anomalies_unreviewed": await db.anomalies.count_documents({"status": "new"}),
        "active_jobs": await db.jobs.count_documents({"status": {"$in": ["queued", "running"]}}),
        "ml_models": await db.ml_models.count_documents({"status": "active"}),
        "pending_alerts": await db.alerts.count_documents({"status": "open", **({} if has_permission(user, "monitoring:read") else {"admin_only": {"$ne": True}})}),
    }
    return kpis


@router.get("/temperature-trend")
async def temperature_trend(user=Depends(require("data:explore")), station_ids: list[str] = Query(default=[]),
                            start_year: int | None = None, end_year: int | None = None):
    """Annual mean and anomaly by station (Climate Trend job) + mean anomaly across stations."""
    job, rows = await latest_results("climate_trends", "annual")
    if not job:
        return {"source": None, "series": [], "mean_anomaly": [], "trends": []}
    data = [r["values"] for r in rows if (not station_ids or r["values"]["station_id"] in station_ids)
            and (start_year is None or r["values"]["year"] >= start_year) and (end_year is None or r["values"]["year"] <= end_year)]
    by_year: dict[int, list[float]] = defaultdict(list)
    for d in data:
        if d.get("anomaly_c") is not None:
            by_year[d["year"]].append(d["anomaly_c"])
    n_st = len({d["station_id"] for d in data}) or 1
    mean = [{"year": y, "anomaly_c": round(sum(v) / len(v), 3), "stations": len(v)}
            for y, v in sorted(by_year.items()) if len(v) >= max(1, int(0.6 * n_st))]
    _, trends = await latest_results("climate_trends", "trend")
    return {"source": _src(job), "series": data, "mean_anomaly": mean,
            "trends": [t["values"] for t in trends if not station_ids or t["key"] in station_ids],
            "note": "Mean anomaly averages station anomalies (1991–2020 baseline) for years where ≥60% of the selected "
                    "stations have ≥80% daily coverage; it is not a gridded global mean."}


@router.get("/precipitation")
async def precipitation(user=Depends(require("data:explore")), station_ids: list[str] = Query(default=[])):
    job, rows = await latest_results("precipitation_analysis", "station_year")
    if not job:
        return {"source": None, "annual": [], "seasonal": [], "monthly_climatology": []}
    annual = [{"station_id": r["key"].split("|")[0], "year": int(r["key"].split("|")[1]), **r["values"]} for r in rows]
    if station_ids:
        annual = [a for a in annual if a["station_id"] in station_ids]
    _, seas = await latest_results("precipitation_analysis", "station_season")
    _, clim = await latest_results("precipitation_analysis", "station_monthclim")
    _, reg = await latest_results("precipitation_analysis", "region")
    seasonal = [{"station_id": r["key"].split("|")[0], "season": r["key"].split("|")[1], **r["values"]} for r in seas]
    monthly = [{"station_id": r["key"].split("|")[0], "month": int(r["key"].split("|")[1]), **r["values"]} for r in clim]
    if station_ids:
        seasonal = [s for s in seasonal if s["station_id"] in station_ids]
        monthly = [m for m in monthly if m["station_id"] in station_ids]
    return {"source": _src(job), "annual": annual, "seasonal": seasonal, "monthly_climatology": monthly,
            "regional": [{"region": r["key"], **r["values"]} for r in reg]}


@router.get("/regional")
async def regional(user=Depends(require("data:explore"))):
    job, rows = await latest_results("temperature_analysis", "region")
    _, stations = await latest_results("temperature_analysis", "station")
    names = {s["station_id"]: s for s in await get_db().stations.find({}, {"_id": 0}).to_list(1000)}
    return {"source": _src(job), "regions": [{"region": r["key"], **r["values"]} for r in rows],
            "stations": [{"station_id": r["key"], "station_name": names.get(r["key"], {}).get("station_name"),
                          "region": names.get(r["key"], {}).get("region"), **r["values"]} for r in stations]}


@router.get("/monthly-heatmap")
async def monthly_heatmap(station_id: str, user=Depends(require("data:explore"))):
    job, rows = await latest_results("temperature_analysis", "station_month",
                                     {"key": {"$regex": f"^{station_id}\\|"}})
    cells = []
    for r in rows:
        ym = r["key"].split("|")[1]
        cells.append({"year": int(ym[:4]), "month": int(ym[5:7]), "avg_c": r["values"]["avg_c"], "days": r["values"]["count"]})
    return {"source": _src(job), "station_id": station_id, "cells": cells}


@router.get("/emissions")
async def emissions(user=Depends(require("data:explore")), country: str | None = None):
    job, world = await latest_results("ghg_analysis", "world_year")
    if not job:
        return {"source": None}
    _, cats = await latest_results("ghg_analysis", "category_year")
    _, cont = await latest_results("ghg_analysis", "continent_year")
    _, top = await latest_results("ghg_analysis", "country_total", {"key": {"$regex": r"\|CO2$"}})
    out: dict[str, Any] = {
        "source": _src(job), "units": "Mt (CH4 and N2O in Mt CO2-equivalent)", "data_origin": "Our World in Data CO2 & GHG dataset",
        "world": [{"year": int(r["key"].split("|")[0]), "gas": r["key"].split("|")[1], "value_mt": r["values"]["value_mt"]} for r in world],
        "categories": [{"year": int(r["key"].split("|")[0]), "category": r["key"].split("|")[1], "value_mt": r["values"]["value_mt"]} for r in cats],
        "continents": [{"continent": r["key"].split("|")[0], "year": int(r["key"].split("|")[1]), "gas": r["key"].split("|")[2],
                        "value_mt": r["values"]["value_mt"]} for r in cont],
        "top_cumulative_co2": sorted([{"country": r["key"].split("|")[0], "value_mt": r["values"]["value_mt"]} for r in top],
                                     key=lambda x: -x["value_mt"])[:15],
    }
    if country:
        _, rows = await latest_results("ghg_analysis", "country_year", {"key": {"$regex": f"^{country}\\|"}})
        out["country"] = [{"year": int(r["key"].split("|")[1]), "gas": r["key"].split("|")[2], "value_mt": r["values"]["value_mt"]} for r in rows]
    return out


@router.get("/ingestion-activity")
async def ingestion_activity(user=Depends(require("data:explore"))):
    rows = await get_db().datasets.aggregate([
        {"$match": {"status": {"$ne": "deleted"}}},
        {"$group": {"_id": {"d": {"$dateToString": {"format": "%Y-%m-%d", "date": "$created_at"}}, "s": "$status"},
                    "datasets": {"$sum": 1}, "records": {"$sum": "$record_count"}}}, {"$sort": {"_id.d": 1}}]).to_list(1000)
    return [{"date": r["_id"]["d"], "status": r["_id"]["s"], "datasets": r["datasets"], "records": r["records"]} for r in rows]


@router.get("/quality")
async def quality(user=Depends(require("data:explore"))):
    job, _ = await latest_results("data_quality", "total")
    if not job:
        return {"source": None}
    rows = await get_db().analytics_results.find({"job_id": job["id"], "record_type": {"$ne": "duplicate"}},
                                                 {"_id": 0, "record_type": 1, "key": 1, "values": 1}).to_list(20000)
    dups = await get_db().analytics_results.count_documents({"job_id": job["id"], "record_type": "duplicate"})
    return {"source": _src(job), "checks": [{"type": r["record_type"], "key": r["key"], "count": r["values"]["count"]} for r in rows],
            "duplicate_keys": dups}


# ------------------------------------------------------------ explorer --

@router.get("/explore")
async def explore(user=Depends(require("data:explore")), station_ids: list[str] = Query(default=[]),
                  region: str | None = None, start: str | None = None, end: str | None = None,
                  granularity: Literal["day", "month", "year"] = "month",
                  metrics: list[str] = Query(default=["tavg_c", "tmax_c", "tmin_c", "prcp_mm"]),
                  include_simulated: bool = False, limit: int = Query(5000, ge=1, le=50000)):
    allowed = {"tavg_c", "tmax_c", "tmin_c", "prcp_mm", "humidity_pct", "wind_ms", "pressure_hpa"}
    metrics = [m for m in metrics if m in allowed] or ["tavg_c"]
    match: dict[str, Any] = {} if include_simulated else {"simulated": False}
    if station_ids:
        match["station_id"] = {"$in": station_ids}
    if region:
        match["region"] = region
    dm = _date_match(start, end)
    if dm:
        match["date"] = dm
    db = get_db()
    if granularity == "day":
        rows = await db.observations.find(match, {"_id": 0, "dataset_id": 0}).sort([("date", 1)]).to_list(limit)
        return {"granularity": "day", "rows": serialize(rows), "truncated": len(rows) == limit}
    unit = {"month": "month", "year": "year"}[granularity]
    group: dict[str, Any] = {"_id": {"s": "$station_id", "t": {"$dateTrunc": {"date": "$date", "unit": unit}}},
                             "station_name": {"$first": "$station_name"}, "days": {"$sum": 1}}
    for m in metrics:
        group[m] = {"$sum": f"${m}"} if m == "prcp_mm" else {"$avg": f"${m}"}
    pipeline = [{"$match": match}, {"$group": group}, {"$sort": {"_id.t": 1}}, {"$limit": limit}]
    rows = []
    async for r in db.observations.aggregate(pipeline, allowDiskUse=True):
        rows.append({"station_id": r["_id"]["s"], "period": r["_id"]["t"], "station_name": r["station_name"],
                     "days": r["days"], **{m: (round(r[m], 3) if r.get(m) is not None else None) for m in metrics}})
    return {"granularity": granularity, "rows": rows, "truncated": len(rows) == limit,
            "note": "Monthly/annual precipitation is the sum of available daily values; check 'days' for coverage."}


@router.get("/explore/summary")
async def explore_summary(user=Depends(require("data:explore")), station_ids: list[str] = Query(default=[]),
                          start: str | None = None, end: str | None = None):
    match: dict[str, Any] = {"simulated": False}
    if station_ids:
        match["station_id"] = {"$in": station_ids}
    dm = _date_match(start, end)
    if dm:
        match["date"] = dm
    group = {"_id": "$station_id", "station_name": {"$first": "$station_name"}, "n": {"$sum": 1},
             "first": {"$min": "$date"}, "last": {"$max": "$date"}}
    for m in ("tavg_c", "tmax_c", "tmin_c", "prcp_mm"):
        group[f"{m}_avg"] = {"$avg": f"${m}"}
        group[f"{m}_min"] = {"$min": f"${m}"}
        group[f"{m}_max"] = {"$max": f"${m}"}
    rows = await get_db().observations.aggregate([{"$match": match}, {"$group": group}, {"$sort": {"_id": 1}}]).to_list(1000)
    return serialize(rows)


# ---------------------------------------------------------- geospatial --

@router.get("/geo")
async def geo(user=Depends(require("data:explore")), start: str | None = None, end: str | None = None,
              metric: Literal["tavg_c", "prcp_mm", "tmax_c", "tmin_c"] = "tavg_c", region: str | None = None):
    db = get_db()
    match: dict[str, Any] = {"simulated": False}
    dm = _date_match(start, end)
    if dm:
        match["date"] = dm
    if region:
        match["region"] = region
    agg = {"$sum": f"${metric}"} if metric == "prcp_mm" else {"$avg": f"${metric}"}
    stats = {r["_id"]: r for r in await db.observations.aggregate([
        {"$match": match}, {"$group": {"_id": "$station_id", "value": agg, "days": {"$sum": 1},
                                       "years": {"$addToSet": {"$year": "$date"}}}}]).to_list(2000)}
    st_q: dict[str, Any] = {"simulated": {"$ne": True}}
    if region:
        st_q["region"] = region
    stations = []
    for s in await db.stations.find(st_q, {"_id": 0, "dataset_ids": 0}).to_list(2000):
        r = stats.get(s["station_id"])
        value = None
        if r and r["value"] is not None:
            value = r["value"] / max(1, len(r["years"])) if metric == "prcp_mm" else r["value"]
        stations.append({**serialize(s), "value": round(value, 2) if value is not None else None,
                         "days": r["days"] if r else 0})
    an_match: dict[str, Any] = {"severity": {"$in": ["high", "critical"]}}
    if dm:
        an_match["date"] = dm
    anomalies = await db.anomalies.find(an_match, {"_id": 1, "station_id": 1, "station_name": 1, "latitude": 1, "longitude": 1,
                                                   "date": 1, "metric": 1, "value": 1, "severity": 1, "explanation": 1}) \
        .sort("date", -1).to_list(300)
    sensors = await db.sensors.find({}, {"_id": 0}).to_list(500)
    return {"metric": metric, "aggregation": "mean annual total (mm)" if metric == "prcp_mm" else "mean (°C)",
            "stations": stations, "anomalies": serialize(anomalies), "sensors": serialize(sensors),
            "note": "All coordinates come from source datasets; simulated sensors are co-located with real stations and labelled."}


# --------------------------------------------------------------- search --

PAGES = [("Overview", "/"), ("Climate Monitoring", "/monitoring"), ("Data Explorer", "/explorer"),
         ("Data Ingestion", "/ingestion"), ("Big Data Processing", "/processing"), ("Machine Learning", "/ml"),
         ("Predictions", "/predictions"), ("Anomaly Detection", "/anomalies"), ("Geospatial Analytics", "/geo"),
         ("Alerts & Notifications", "/alerts"), ("Reports", "/reports"), ("Support Center", "/support"),
         ("System Monitoring", "/system"), ("User Management", "/users"), ("Settings", "/settings")]


@router.get("/search")
async def search(user: CurrentUser, q: str = Query(min_length=2, max_length=100)):
    import re
    rx = {"$regex": re.escape(q), "$options": "i"}
    db = get_db()
    out: list[dict] = [{"type": "page", "title": t, "url": u} for t, u in PAGES if q.lower() in t.lower()]
    for d in await db.datasets.find({"status": {"$ne": "deleted"}, "name": rx, **access_filter(user)}, {"name": 1}).to_list(5):
        out.append({"type": "dataset", "title": d["name"], "url": f"/ingestion?dataset={d['_id']}"})
    for s in await db.stations.find({"$or": [{"station_name": rx}, {"station_id": rx}, {"country": rx}]}, {"station_id": 1, "station_name": 1}).to_list(5):
        out.append({"type": "station", "title": f"{s.get('station_name')} ({s['station_id']})", "url": f"/explorer?station={s['station_id']}"})
    for r in await db.reports.find({"title": rx}, {"title": 1}).to_list(5):
        out.append({"type": "report", "title": r["title"], "url": "/reports"})
    tq = {"subject": rx} if has_permission(user, "support:manage") else {"subject": rx, "created_by": str(user["_id"])}
    for t in await db.tickets.find(tq, {"subject": 1, "number": 1}).to_list(5):
        out.append({"type": "ticket", "title": f"#{t['number']} {t['subject']}", "url": f"/support?ticket={t['_id']}"})
    return out


# --------------------------------------------------------------- tableau --

TABLEAU_VIEWS = {
    "monthly_station_climate": "Monthly mean/max/min temperature and precipitation totals per station with coordinates",
    "annual_station_trends": "Annual mean temperature and anomaly per station (Climate Trend MapReduce output)",
    "anomalies": "Detected anomalies with coordinates, severity and explanation",
    "predictions": "Latest forecasts from every active trend model with 95% intervals",
    "emissions_world": "World emissions by year and gas (GHG MapReduce output, OWID source)",
}


@router.get("/exports/tableau")
async def tableau_views(user=Depends(require("data:export"))):
    return [{"view": k, "description": v, "formats": ["csv", "parquet", "xlsx"]} for k, v in TABLEAU_VIEWS.items()]


@router.get("/exports/tableau/{view}")
async def tableau_export(view: str, user=Depends(require("data:export")), format: Literal["csv", "parquet", "xlsx"] = "csv"):
    db = get_db()
    if view == "monthly_station_climate":
        res = await explore(user=user, granularity="month", metrics=["tavg_c", "tmax_c", "tmin_c", "prcp_mm"], limit=50000,
                            station_ids=[], region=None, start=None, end=None, include_simulated=False)
        df = pd.DataFrame(res["rows"])
        st = pd.DataFrame(await db.stations.find({"simulated": {"$ne": True}}, {"_id": 0, "station_id": 1, "latitude": 1,
                                                                                "longitude": 1, "country": 1, "region": 1}).to_list(2000))
        if not df.empty and not st.empty:
            df = df.merge(st, on="station_id", how="left")
            df["period"] = pd.to_datetime(df["period"]).dt.strftime("%Y-%m-%d")
    elif view == "annual_station_trends":
        _, rows = await latest_results("climate_trends", "annual")
        df = pd.DataFrame([r["values"] for r in rows])
    elif view == "anomalies":
        df = pd.DataFrame(serialize(await db.anomalies.find({}, {"notes": 0}).to_list(100000)))
        if not df.empty:
            df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d")
    elif view == "predictions":
        rows = []
        for m in await db.ml_models.find({"model_type": "trend", "status": "active"}).to_list(100):
            p = await db.predictions.find_one({"model_id": str(m["_id"])}, sort=[("created_at", -1)])
            if p:
                rows += [{"station_id": m["scope"], "model_version": m["version"], "algorithm": m["algorithm"], **f} for f in p["forecast"]]
        df = pd.DataFrame(rows)
    elif view == "emissions_world":
        _, rows = await latest_results("ghg_analysis", "world_year")
        df = pd.DataFrame([{"year": int(r["key"].split("|")[0]), "gas": r["key"].split("|")[1], "value_mt": r["values"]["value_mt"]} for r in rows])
    else:
        raise HTTPException(404, "Unknown view")
    if df.empty:
        raise HTTPException(409, "No data for this view yet — run the corresponding job or model first")
    obj_cols = [c for c in df.columns if df[c].dtype == object]
    df[obj_cols] = df[obj_cols].astype("string")
    return _frame_response(df, format, f"earthscape_{view}")
