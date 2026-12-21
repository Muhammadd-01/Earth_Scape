"""Machine learning: trend forecasting, anomaly detection, correlation analysis and a derived
climate-impact indicator classifier. All models are trained on real observations in MongoDB
(simulated stream data is excluded) and versioned in `ml_models`, artifacts in storage `models/`.
"""
from __future__ import annotations

import asyncio
import io
import logging
import math
from datetime import datetime, timezone
from typing import Any

import joblib
import numpy as np
import pandas as pd
from bson import ObjectId
from scipy import stats
from sklearn.ensemble import HistGradientBoostingClassifier, IsolationForest, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (f1_score, mean_absolute_error, mean_squared_error, precision_score, r2_score,
                             recall_score, roc_auc_score)
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from ..core.db import get_db, utcnow
from . import forecasting
from .storage import get_storage

log = logging.getLogger("earthscape.ml")
RANDOM_STATE = 42


# ----------------------------------------------------------------- data ---

async def daily_frame(station_ids: list[str] | None = None) -> pd.DataFrame:
    q: dict[str, Any] = {"simulated": False}
    if station_ids:
        q["station_id"] = {"$in": station_ids}
    proj = {"_id": 0, "station_id": 1, "station_name": 1, "region": 1, "country": 1, "latitude": 1, "longitude": 1,
            "date": 1, "tavg_c": 1, "tmax_c": 1, "tmin_c": 1, "prcp_mm": 1, "qc_flag": 1}
    rows = await get_db().observations.find(q, proj).to_list(None)
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df["date"] = pd.to_datetime(df["date"], utc=True).dt.tz_localize(None).dt.normalize()
    for c in ("tavg_c", "tmax_c", "tmin_c", "prcp_mm"):
        if c not in df.columns:
            df[c] = np.nan
    if "qc_flag" in df.columns:
        df.loc[df["qc_flag"] == "isolated_spike", "tavg_c"] = np.nan
        df = df.drop(columns="qc_flag")
    return df.sort_values(["station_id", "date"])


# Temperatures flagged by quality control (services/quality.py) are excluded from aggregates.
_QC_TAVG = {"$cond": [{"$eq": ["$qc_flag", "isolated_spike"]}, None, "$tavg_c"]}


async def monthly_frame(station_ids: list[str] | None = None) -> pd.DataFrame:
    match: dict[str, Any] = {"simulated": False}
    if station_ids:
        match["station_id"] = {"$in": station_ids}
    pipeline = [{"$match": match}, {"$group": {
        "_id": {"s": "$station_id", "y": {"$year": "$date"}, "m": {"$month": "$date"}},
        "tavg_c": {"$avg": _QC_TAVG}, "tmax_c": {"$avg": "$tmax_c"}, "tmin_c": {"$avg": "$tmin_c"},
        "prcp_mm": {"$sum": "$prcp_mm"}, "prcp_days": {"$sum": {"$cond": [{"$ne": [{"$type": "$prcp_mm"}, "missing"]}, 1, 0]}},
        "temp_days": {"$sum": {"$cond": [{"$and": [{"$ne": [{"$type": "$tavg_c"}, "missing"]}, {"$ne": ["$tavg_c", None]},
                                                    {"$ne": ["$qc_flag", "isolated_spike"]}]}, 1, 0]}},
        "region": {"$first": "$region"}, "country": {"$first": "$country"}, "station_name": {"$first": "$station_name"},
        "latitude": {"$first": "$latitude"}}}]
    rows = []
    async for r in get_db().observations.aggregate(pipeline, allowDiskUse=True):
        rows.append({"station_id": r["_id"]["s"], "year": r["_id"]["y"], "month": r["_id"]["m"],
                     **{k: v for k, v in r.items() if k != "_id"}})
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df["date"] = pd.to_datetime(dict(year=df.year, month=df.month, day=1))
    # Months with fewer than 20 valid days are treated as missing (not imputed into targets).
    df.loc[df["temp_days"] < 20, ["tavg_c", "tmax_c", "tmin_c"]] = np.nan
    df.loc[df["prcp_days"] < 20, "prcp_mm"] = np.nan
    return df.sort_values(["station_id", "date"]).reset_index(drop=True)


def _save_artifact(path: str, obj: Any) -> int:
    buf = io.BytesIO()
    joblib.dump(obj, buf, compress=3)
    data = buf.getvalue()
    get_storage().write_bytes(path, data)
    return len(data)


def _load_artifact(path: str) -> Any:
    return joblib.load(io.BytesIO(get_storage().read_bytes(path)))


async def _register(model_type: str, scope: str, doc: dict, activate: bool = True) -> dict:
    """Store a new model version. With activate=False it is kept as a *candidate* (challenger) and the active
    model (champion) is left in place until the scheduler decides whether to promote it."""
    db = get_db()
    last = await db.ml_models.find_one({"model_type": model_type, "scope": scope}, sort=[("version", -1)])
    version = (last["version"] + 1) if last else 1
    if activate:
        await db.ml_models.update_many({"model_type": model_type, "scope": scope, "status": "active"},
                                       {"$set": {"status": "archived"}})
    doc.update({"model_type": model_type, "scope": scope, "version": version, "status": "active" if activate else "candidate",
                "created_at": utcnow()})
    res = await db.ml_models.insert_one(doc)
    doc["_id"] = res.inserted_id
    return doc


def _reg_metrics(y, p) -> dict:
    return {"mae": round(float(mean_absolute_error(y, p)), 4),
            "rmse": round(float(math.sqrt(mean_squared_error(y, p))), 4),
            "r2": round(float(r2_score(y, p)), 4), "n": int(len(y))}


# --------------------------------------------------- model 1: trend --------
# Implementation in services/forecasting.py (decomposition models, rolling-origin backtests, ensemble).


def _history(series: pd.Series) -> list[dict]:
    return [{"date": d.strftime("%Y-%m-%d"), "observed_c": None if pd.isna(v) else round(float(v), 3)}
            for d, v in series.tail(240).items()]


def _train_trend_sync(monthly: pd.DataFrame, station_id: str, horizon: int, test_months: int = 24) -> dict:
    series = forecasting.station_series(monthly, station_id)
    res = forecasting.train(series, horizon, backtest_horizon=test_months)
    res["history"] = _history(series)
    res["last_observed"] = series.index[-1].strftime("%Y-%m-%d")
    return res


async def train_trend_model(station_id: str, horizon: int, user: dict, test_months: int = 24, activate: bool = True) -> dict:
    monthly = await monthly_frame([station_id])
    if monthly.empty:
        raise ValueError("No observations for this station")
    res = await asyncio.to_thread(_train_trend_sync, monthly, station_id, horizon, test_months)
    station = await get_db().stations.find_one({"station_id": station_id}) or {}
    last = await get_db().ml_models.find_one({"model_type": "trend", "scope": station_id}, sort=[("version", -1)])
    version = (last["version"] + 1) if last else 1
    path = f"models/trend/{station_id}/v{version}.joblib"
    size = await asyncio.to_thread(_save_artifact, path, {"engine": "forecasting-v2", "model": res["model"]})
    m, base = res["metrics"], res["baselines"]
    skill = {b: (round(1 - m["rmse"] / base[b]["rmse"], 4) if base[b]["rmse"] else None) for b in base}
    labels = {n: forecasting.CANDIDATES[n]["label"] for n in forecasting.CANDIDATES}
    doc = await _register("trend", station_id, {
        "name": f"Temperature trend forecast — {station.get('station_name', station_id)}",
        "algorithm": "decomposition_ensemble", "algorithm_label": "Ensemble: " + " · ".join(labels[n] for n in res["members"]),
        "members": res["members"], "candidate_labels": labels,
        "target": "monthly mean temperature (°C)",
        "features": ["monthly climatology", "robust linear trend (Huber)", "recent level", "AR(3) anomaly persistence"],
        "metrics": m, "candidates": {n: {"backtest": v, "rank": res["ranked"].index(n) + 1, "in_ensemble": n in res["members"]}
                                      for n, v in res["candidates"].items()},
        "baseline": base, "skill": skill, "error_by_lead": res["by_lead"],
        "selection": f"average of the {forecasting.ENSEMBLE_SIZE} candidates with the lowest rolling-origin backtest RMSE",
        "validation": {"method": "rolling-origin backtest", "folds": len(res["origins"]), "test_months": test_months,
                       "origins": res["origins"], "n_test": res["n_test"], "n_train": res["n_train"]},
        "training": {"range": res["train_range"], "rows": res["n_train"]},
        "interval": {"method": "calendar-month residual spread, calibrated to backtest errors; widened beyond the backtest horizon by trend-slope uncertainty and disagreement between candidate models",
                     "calibration": res["calibration"], "coverage_95_backtest": res["coverage_95"]},
        "artifact_path": path, "artifact_bytes": size,
        "station_id": station_id, "last_observed": res["last_observed"], "created_by": str(user["_id"])}, activate=activate)
    pred = await _store_prediction(doc, res["forecast"], res["history"], user)
    doc["latest_prediction_id"] = pred["_id"]
    return doc


async def _store_prediction(model: dict, forecast: list[dict], history: list[dict], user: dict) -> dict:
    db = get_db()
    pdoc = {"model_id": str(model["_id"]), "model_type": model["model_type"], "model_version": model["version"],
            "scope": model["scope"], "horizon": len(forecast), "forecast": forecast, "history": history,
            "created_at": utcnow(), "created_by": str(user["_id"])}
    res = await db.predictions.insert_one(pdoc)
    pdoc["_id"] = res.inserted_id
    csv = "date,predicted_c,lower_c,upper_c\n" + "\n".join(
        f"{f['date']},{f['predicted_c']},{f['lower_c']},{f['upper_c']}" for f in forecast)
    path = f"predictions/{model['model_type']}/{model['scope']}/{res.inserted_id}.csv"
    await asyncio.to_thread(get_storage().write_bytes, path, csv.encode())
    await db.predictions.update_one({"_id": res.inserted_id}, {"$set": {"storage_path": path}})
    return pdoc


async def predict_with_model(model_id: str, horizon: int, user: dict) -> dict:
    db = get_db()
    model = await db.ml_models.find_one({"_id": ObjectId(model_id)})
    if not model or model["model_type"] != "trend":
        raise ValueError("Trend model not found")
    art = await asyncio.to_thread(_load_artifact, model["artifact_path"])
    if art.get("engine") != "forecasting-v2":
        raise ValueError("This model version uses the retired forecasting engine; retrain the station to forecast")
    monthly = await monthly_frame([model["scope"]])
    series = forecasting.station_series(monthly, model["scope"])
    fc = await asyncio.to_thread(forecasting.forecast, art["model"], series, horizon)
    return await _store_prediction(model, fc, _history(series), user)


# ------------------------------------------------ model 2: anomalies -------

def _detect_sync(daily: pd.DataFrame, z_threshold: float, contamination: float) -> tuple[list[dict], dict]:
    out: list[dict] = []
    stats_by_station = {}
    z_set, if_set = set(), set()
    for sid, g in daily.groupby("station_id"):
        g = g.set_index("date").sort_index()
        if g["tavg_c"].notna().sum() < 3650:
            continue
        doy = np.minimum(np.asarray(g.index.dayofyear), 365)
        # Day-of-year climatology smoothed with a ±7-day circular window (all years).
        clim = g.groupby(doy)["tavg_c"].agg(["mean", "std"]).reindex(range(1, 366))
        ext = pd.concat([clim.tail(7), clim, clim.head(7)])
        smooth = ext.rolling(15, center=True, min_periods=8).mean().iloc[7:-7]
        mean = smooth["mean"].to_numpy()[doy - 1]
        std = smooth["std"].to_numpy()[doy - 1]
        z = (g["tavg_c"].to_numpy() - mean) / std
        g = g.assign(expected=mean, z=z)
        meta = {k: g[k].dropna().iloc[0] if k in g and g[k].notna().any() else None
                for k in ("station_name", "region", "country", "latitude", "longitude")}
        n_z = 0
        for d, row in g[np.abs(g["z"]) >= z_threshold].iterrows():
            az = abs(row["z"])
            sev = "critical" if az >= 4.5 else "high" if az >= 3.5 else "medium"
            direction = "above" if row["z"] > 0 else "below"
            out.append({**meta, "station_id": sid, "date": d.to_pydatetime().replace(tzinfo=timezone.utc),
                        "metric": "tavg_c", "value": round(float(row["tavg_c"]), 2),
                        "expected": round(float(row["expected"]), 2), "zscore": round(float(row["z"]), 2),
                        "method": "zscore", "severity": sev, "zscore_threshold": z_threshold,
                        "explanation": (f"Daily mean temperature {row['tavg_c']:.1f} °C was {abs(row['tavg_c'] - row['expected']):.1f} °C "
                                        f"{direction} the {d.strftime('%d %b')} climatological mean ({row['expected']:.1f} °C), "
                                        f"z = {row['z']:.2f}.")})
            z_set.add((sid, d))
            n_z += 1
        # Extreme rainfall: above the station's 99.5th percentile of wet-day totals.
        wet = g["prcp_mm"][g["prcp_mm"] >= 1]
        n_p = 0
        if len(wet) > 500:
            p995 = float(wet.quantile(0.995))
            p999 = float(wet.quantile(0.999))
            for d, v in g["prcp_mm"][g["prcp_mm"] > p995].items():
                sev = "high" if v > p999 else "medium"
                out.append({**meta, "station_id": sid, "date": d.to_pydatetime().replace(tzinfo=timezone.utc),
                            "metric": "prcp_mm", "value": round(float(v), 1), "expected": round(p995, 1),
                            "zscore": None, "method": "percentile", "severity": sev,
                            "explanation": (f"Daily rainfall {v:.1f} mm exceeded the station's 99.5th percentile of "
                                            f"wet-day totals ({p995:.1f} mm).")})
                n_p += 1
        # Multivariate Isolation Forest on (temperature z, diurnal range, log rainfall).
        feats = pd.DataFrame({"z": g["z"], "range": g["tmax_c"] - g["tmin_c"], "lp": np.log1p(g["prcp_mm"])}).dropna()
        n_if = 0
        if len(feats) > 1000:
            iso = IsolationForest(n_estimators=200, contamination=contamination, random_state=RANDOM_STATE)
            flags = iso.fit_predict(feats.to_numpy())
            scores = iso.score_samples(feats.to_numpy())
            for (d, row), f, sc in zip(feats.iterrows(), flags, scores):
                if f != -1:
                    continue
                if_set.add((sid, d))
                if (sid, d) in z_set:
                    continue  # already reported by the z-score rule
                n_if += 1
                out.append({**meta, "station_id": sid, "date": d.to_pydatetime().replace(tzinfo=timezone.utc),
                            "metric": "multivariate", "value": round(float(sc), 4), "expected": None,
                            "zscore": round(float(row["z"]), 2), "method": "isolation_forest", "severity": "low",
                            "explanation": (f"Unusual combination of temperature anomaly (z = {row['z']:.2f}), diurnal range "
                                            f"({row['range']:.1f} °C) and rainfall ({math.expm1(row['lp']):.1f} mm) "
                                            f"according to Isolation Forest (score {sc:.3f}).")})
        stats_by_station[sid] = {"zscore": n_z, "rainfall": n_p, "isolation_forest_only": n_if}
    agreement = len(z_set & if_set) / len(z_set) if z_set else None
    return out, {"by_station": stats_by_station, "zscore_flagged_also_by_isolation_forest": agreement}


async def run_anomaly_detection(user: dict, station_ids: list[str] | None, z_threshold: float = 3.0,
                                contamination: float = 0.005) -> dict:
    daily = await daily_frame(station_ids)
    if daily.empty:
        raise ValueError("No observations available")
    anomalies, summary = await asyncio.to_thread(_detect_sync, daily, z_threshold, contamination)
    db = get_db()
    model = await _register("anomaly", ",".join(sorted(station_ids)) if station_ids else "all", {
        "name": "Climate anomaly detection", "algorithm": "z-score vs day-of-year climatology + percentile rainfall + Isolation Forest",
        "parameters": {"z_threshold": z_threshold, "isolation_forest_contamination": contamination},
        "metrics": {"anomalies": len(anomalies), "by_method": pd.Series([a["method"] for a in anomalies]).value_counts().to_dict() if anomalies else {},
                    "by_severity": pd.Series([a["severity"] for a in anomalies]).value_counts().to_dict() if anomalies else {},
                    "method_agreement": summary["zscore_flagged_also_by_isolation_forest"]},
        "evaluation_note": "No labelled anomaly ground truth exists for these stations, so precision/recall cannot be "
                           "computed; agreement between independent methods is reported instead.",
        "summary": summary, "created_by": str(user["_id"])})
    run_id = str(model["_id"])
    from pymongo import UpdateOne
    ops = [UpdateOne({"station_id": a["station_id"], "date": a["date"], "metric": a["metric"]},
                     {"$set": {**a, "run_id": run_id, "detected_at": utcnow()}, "$setOnInsert": {"status": "new"}},
                     upsert=True) for a in anomalies]
    for i in range(0, len(ops), 2000):
        await db.anomalies.bulk_write(ops[i:i + 2000], ordered=False)
    from .alerts import alert_for_anomalies
    alerts = await alert_for_anomalies(anomalies)
    await db.ml_models.update_one({"_id": model["_id"]}, {"$set": {"alerts_created": alerts}})
    model["alerts_created"] = alerts
    return model


# ---------------------------------------------- model 3: correlation -------

def _corr_sync(monthly: pd.DataFrame, annual_temp: pd.DataFrame | None, co2: pd.DataFrame | None) -> dict:
    m = monthly.copy()
    m["diurnal_range_c"] = m["tmax_c"] - m["tmin_c"]
    variables = ["tavg_c", "tmax_c", "tmin_c", "prcp_mm", "diurnal_range_c"]
    # Remove each station's seasonal cycle so correlations are not driven by the calendar.
    anom = m.copy()
    for v in variables:
        anom[v] = m[v] - m.groupby(["station_id", "month"])[v].transform("mean")
    data = anom[variables].dropna()
    out: dict[str, Any] = {"variables": variables, "n_months": int(len(data))}
    for method in ("pearson", "spearman"):
        mat, pvals = [], []
        for a in variables:
            row, prow = [], []
            for b in variables:
                if method == "pearson":
                    r, p = stats.pearsonr(data[a], data[b])
                else:
                    r, p = stats.spearmanr(data[a], data[b])
                row.append(round(float(r), 4))
                prow.append(float(p))
            mat.append(row)
            pvals.append(prow)
        out[method] = {"matrix": mat, "p_values": pvals}
    sample = anom[["station_id", "date", "tavg_c", "prcp_mm"]].dropna().sample(n=min(1500, len(data)), random_state=RANDOM_STATE)
    out["scatter_temp_precip"] = [{"station_id": r.station_id, "date": r.date.strftime("%Y-%m"),
                                   "x": round(r.tavg_c, 3), "y": round(r.prcp_mm, 2)} for r in sample.itertuples()]
    per_station = []
    for sid, g in anom.groupby("station_id"):
        gg = g[["tavg_c", "prcp_mm"]].dropna()
        if len(gg) > 60:
            r, p = stats.pearsonr(gg.tavg_c, gg.prcp_mm)
            rs, ps = stats.spearmanr(gg.tavg_c, gg.prcp_mm)
            per_station.append({"station_id": sid, "station_name": g["station_name"].iloc[0], "n": int(len(gg)),
                                "pearson_r": round(float(r), 4), "pearson_p": float(p),
                                "spearman_rho": round(float(rs), 4), "spearman_p": float(ps)})
    out["per_station_temp_precip"] = per_station
    if annual_temp is not None and co2 is not None and not annual_temp.empty and not co2.empty:
        j = annual_temp.merge(co2, on="year").dropna()
        if len(j) >= 10:
            r, p = stats.pearsonr(j.mean_anomaly_c, j.co2_mt)
            rs, ps = stats.spearmanr(j.mean_anomaly_c, j.co2_mt)
            out["temperature_vs_co2"] = {
                "n_years": int(len(j)), "pearson_r": round(float(r), 4), "pearson_p": float(p),
                "spearman_rho": round(float(rs), 4), "spearman_p": float(ps),
                "points": [{"year": int(y), "x": round(float(c), 1), "y": round(float(t), 3)}
                           for y, c, t in zip(j.year, j.co2_mt, j.mean_anomaly_c)],
                "caution": "Both series rise over time, so a strong correlation is expected from the shared trend "
                           "alone. Correlation does not establish causation; attribution requires physical models.",
            }
    return out


async def run_correlation(user: dict, station_ids: list[str] | None = None) -> dict:
    from .mapreduce import latest_results
    monthly = await monthly_frame(station_ids)
    if monthly.empty:
        raise ValueError("No observations available")
    sources = ["MongoDB observations (monthly aggregation)"]
    annual_df = co2_df = None
    trend_job, annual = await latest_results("climate_trends", "annual")
    if annual:
        a = pd.DataFrame([r["values"] for r in annual])
        if station_ids:
            a = a[a.station_id.isin(station_ids)]
        a = a.dropna(subset=["anomaly_c"])
        annual_df = a.groupby("year").agg(mean_anomaly_c=("anomaly_c", "mean"), stations=("station_id", "nunique")).reset_index()
        annual_df = annual_df[annual_df.stations >= max(3, int(0.6 * a.station_id.nunique()))]
        sources.append(f"MapReduce climate_trends run {trend_job['id']} ({trend_job['engine']})")
    ghg_job, world = await latest_results("ghg_analysis", "world_year")
    if world:
        rows = [{"year": int(r["key"].split("|")[0]), "co2_mt": r["values"]["value_mt"]}
                for r in world if r["key"].endswith("|CO2")]
        co2_df = pd.DataFrame(rows)
        sources.append(f"MapReduce ghg_analysis run {ghg_job['id']} ({ghg_job['engine']}) — OWID world CO2")
    res = await asyncio.to_thread(_corr_sync, monthly, annual_df, co2_df)
    if "temperature_vs_co2" not in res:
        res["temperature_vs_co2_unavailable"] = ("Run the Climate Trend and Greenhouse Gas MapReduce jobs to enable the "
                                                 "temperature–CO2 analysis.")
    return await _register("correlation", ",".join(sorted(station_ids)) if station_ids else "all", {
        "name": "Correlation analysis", "algorithm": "Pearson & Spearman on deseasonalised monthly anomalies",
        "metrics": {"n_months": res["n_months"]}, "result": res, "sources": sources,
        "note": "Correlation is not causation.", "created_by": str(user["_id"])})


# ------------------------------------------ model 4: impact indicator ------

IMPACT_FEATURES = ["msin", "mcos", "prev_anom", "prev_hot_frac", "anom_12m", "anom_36m", "latitude", "year_idx"]


def _impact_frame(daily: pd.DataFrame) -> pd.DataFrame:
    d = daily.dropna(subset=["tmax_c"]).copy()
    d["year"] = d.date.dt.year
    d["month"] = d.date.dt.month
    base = d[(d.year >= 1981) & (d.year <= 2010)]
    thr = base.groupby(["station_id", "month"])["tmax_c"].quantile(0.9).rename("p90")
    d = d.join(thr, on=["station_id", "month"])
    d["hot"] = d.tmax_c > d.p90
    mon = d.groupby(["station_id", "year", "month"]).agg(
        hot_frac=("hot", "mean"), days=("hot", "size"), tmax=("tmax_c", "mean"), latitude=("latitude", "first")).reset_index()
    mon = mon[mon.days >= 20]
    # Anomalies against the same fixed 1981-2010 base period as the label (no information from test years).
    bm = mon[(mon.year >= 1981) & (mon.year <= 2010)].groupby(["station_id", "month"])["tmax"].mean().rename("clim")
    mon = mon.join(bm, on=["station_id", "month"])
    mon["anom"] = mon.tmax - mon.clim
    mon = mon.sort_values(["station_id", "year", "month"])
    g = mon.groupby("station_id")
    mon["prev_anom"] = g["anom"].shift(1)
    mon["prev_hot_frac"] = g["hot_frac"].shift(1)
    mon["anom_12m"] = g["anom"].transform(lambda s: s.shift(1).rolling(12, min_periods=9).mean())
    # Background warming relative to the base period: lets the model follow a rising base rate.
    mon["anom_36m"] = g["anom"].transform(lambda s: s.shift(1).rolling(36, min_periods=27).mean())
    mon["msin"] = np.sin(2 * np.pi * mon.month / 12)
    mon["mcos"] = np.cos(2 * np.pi * mon.month / 12)
    mon["year_idx"] = mon.year - 1970
    # Label: "hot month" = at least twice the baseline frequency (>=20% of days above the 1981-2010 p90).
    mon["target"] = (mon.hot_frac >= 0.2).astype(int)
    return mon


def _impact_candidates() -> dict[str, Any]:
    return {
        "logistic_regression": make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000)),
        "random_forest": RandomForestClassifier(n_estimators=300, min_samples_leaf=10, random_state=RANDOM_STATE, n_jobs=-1),
        "gradient_boosting": HistGradientBoostingClassifier(max_depth=3, learning_rate=0.05, max_iter=300,
                                                            l2_regularization=1.0, random_state=RANDOM_STATE),
    }


def _best_threshold(y: np.ndarray, prob: np.ndarray) -> float:
    grid = np.linspace(0.1, 0.9, 81)
    return float(max(grid, key=lambda t: f1_score(y, (prob >= t).astype(int), zero_division=0)))


def _impact_sync(daily: pd.DataFrame) -> dict:
    mon = _impact_frame(daily)
    data = mon.dropna(subset=IMPACT_FEATURES)
    train, test = data[data.year < 2015], data[data.year >= 2015]
    if len(train) < 500 or len(test) < 100 or train.target.nunique() < 2:
        raise ValueError("Not enough labelled months to train the impact indicator model")
    # The decision threshold is tuned on 2010-2014 with a model fitted on earlier years, never on the test set.
    fit_part, val_part = train[train.year < 2010], train[train.year >= 2010]
    results, fitted = {}, {}
    for name, model in _impact_candidates().items():
        model.fit(fit_part[IMPACT_FEATURES], fit_part.target)
        thr = _best_threshold(val_part.target.to_numpy(), model.predict_proba(val_part[IMPACT_FEATURES])[:, 1])
        model = _impact_candidates()[name].fit(train[IMPACT_FEATURES], train.target)
        prob = model.predict_proba(test[IMPACT_FEATURES])[:, 1]
        pred = (prob >= thr).astype(int)
        results[name] = {"precision": round(float(precision_score(test.target, pred, zero_division=0)), 4),
                         "recall": round(float(recall_score(test.target, pred, zero_division=0)), 4),
                         "f1": round(float(f1_score(test.target, pred, zero_division=0)), 4),
                         "roc_auc": round(float(roc_auc_score(test.target, prob)), 4),
                         "brier": round(float(np.mean((prob - test.target.to_numpy()) ** 2)), 4),
                         "mean_predicted": round(float(prob.mean()), 4), "threshold": round(thr, 2), "n_test": int(len(test))}
        fitted[name] = model
    best = max(results, key=lambda n: results[n]["roc_auc"])
    base_rate = {"train": round(float(train.target.mean()), 4), "test": round(float(test.target.mean()), 4)}
    # Reference: always predicting the training base rate (Brier score of an uninformed forecast).
    ref_brier = round(float(np.mean((train.target.mean() - test.target.to_numpy()) ** 2)), 4)
    latest = data.sort_values(["year", "month"]).groupby("station_id").tail(1)
    hist = mon.sort_values(["station_id", "year", "month"])
    nxt = latest.copy()
    nxt["prev_anom"], nxt["prev_hot_frac"] = latest.anom, latest.hot_frac
    nxt["anom_12m"] = [hist[hist.station_id == s].anom.tail(12).mean() for s in latest.station_id]
    nxt["anom_36m"] = [hist[hist.station_id == s].anom.tail(36).mean() for s in latest.station_id]
    nxt["month"] = latest.month % 12 + 1
    nxt["year"] = latest.year + (latest.month == 12)
    nxt["msin"] = np.sin(2 * np.pi * nxt.month / 12)
    nxt["mcos"] = np.cos(2 * np.pi * nxt.month / 12)
    nxt["year_idx"] = nxt.year - 1970
    probs = fitted[best].predict_proba(nxt[IMPACT_FEATURES])[:, 1]
    outlook = [{"station_id": s, "year": int(y), "month": int(m), "probability_hot_month": round(float(p), 3)}
               for s, y, m, p in zip(nxt.station_id, nxt.year, nxt.month, probs)]
    return {"best": best, "model": fitted[best], "threshold": results[best]["threshold"], "candidates": results,
            "base_rate": base_rate, "reference_brier": ref_brier, "outlook": outlook,
            "n_train": int(len(train)), "n_test": int(len(test))}


async def train_impact_model(user: dict) -> dict:
    daily = await daily_frame()
    if daily.empty:
        raise ValueError("No observations available")
    res = await asyncio.to_thread(_impact_sync, daily)
    last = await get_db().ml_models.find_one({"model_type": "impact", "scope": "all"}, sort=[("version", -1)])
    version = (last["version"] + 1) if last else 1
    path = f"models/impact/v{version}.joblib"
    size = await asyncio.to_thread(_save_artifact, path, {"model": res["model"], "features": IMPACT_FEATURES,
                                                           "threshold": res["threshold"]})
    return await _register("impact", "all", {
        "name": "Hot-month indicator (derived climate-impact framework)", "algorithm": res["best"],
        "target": "month with ≥20% of days above the station's 1981–2010 calendar-month 90th percentile of Tmax",
        "features": IMPACT_FEATURES, "metrics": res["candidates"][res["best"]], "candidates": res["candidates"],
        "base_rate": res["base_rate"], "reference_brier": res["reference_brier"], "threshold": res["threshold"],
        "selection": "highest ROC AUC on the test years; decision threshold tuned on 2010–2014 (model fitted on earlier years)",
        "validation": {"method": "train < 2015, test ≥ 2015", "n_train": res["n_train"], "n_test": res["n_test"]},
        "outlook": res["outlook"], "artifact_path": path, "artifact_bytes": size,
        "limitations": "This is a derived temperature indicator, not a forecast of floods, droughts or other hazards; "
                       "no labelled hazard data is available. The framework accepts new labelled targets.",
        "created_by": str(user["_id"])})
