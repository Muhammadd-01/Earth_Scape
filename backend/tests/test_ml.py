"""Machine learning: real training on the (synthetic test) observations, honest metrics, anomaly recovery."""
import math

import numpy as np
import pandas as pd

from app.services import ml

from .conftest import wait_for


def _synthetic(start="1981-01-01", end="2020-12-01", slope_per_year=0.03, noise=0.8, seed=0, shape="sine"):
    idx = pd.date_range(start, end, freq="MS")
    rng = np.random.default_rng(seed)
    if shape == "monsoon":  # asymmetric cycle: peak in May-June, dip during Jul-Aug (like New Delhi)
        season = np.array([14, 17, 23, 29, 33, 34, 31, 30, 29, 26, 20, 15])[idx.month - 1]
    else:
        season = 12 + 9 * np.sin(2 * np.pi * (idx.month - 4) / 12)
    years = (idx.year - idx.year[0]) + (idx.month - 1) / 12
    return idx, season + slope_per_year * years + rng.normal(0, noise, len(idx))


def test_trend_model_beats_both_fair_baselines_on_warming_series():
    idx, y = _synthetic(slope_per_year=0.05)
    monthly = pd.DataFrame({"station_id": "S", "date": idx, "tavg_c": y})
    res = ml._train_trend_sync(monthly, "S", horizon=36, test_months=24)
    rmse = res["metrics"]["rmse"]
    assert rmse < res["baselines"]["seasonal_naive"]["rmse"] * 0.85
    assert rmse < res["baselines"]["climatology"]["rmse"]
    assert rmse < 1.1  # noise sd is 0.8: close to the irreducible error
    assert len(res["members"]) == 3 and len(res["origins"]) >= 5
    assert 0.85 <= res["coverage_95"] <= 1.0
    f = res["forecast"]
    assert len(f) == 36 and all(r["lower_c"] < r["predicted_c"] < r["upper_c"] for r in f)
    # Intervals widen beyond the backtest horizon (trend-slope uncertainty).
    w = [r["upper_c"] - r["lower_c"] for r in f]
    assert w[35] > w[11]  # same calendar month, 2 years further out


def test_trend_model_captures_asymmetric_seasonal_cycle():
    idx, y = _synthetic(shape="monsoon", slope_per_year=0.0, noise=0.5, seed=1)
    monthly = pd.DataFrame({"station_id": "S", "date": idx, "tavg_c": y})
    res = ml._train_trend_sync(monthly, "S", horizon=12, test_months=24)
    assert res["metrics"]["rmse"] < 0.7
    july = [r for r in res["forecast"] if r["date"].endswith("-07-01")][0]["predicted_c"]
    june = [r for r in res["forecast"] if r["date"].endswith("-06-01")][0]["predicted_c"]
    assert june - july > 2  # the monsoon dip is reproduced, which a single sine wave cannot do


def test_trend_model_does_not_extrapolate_a_finished_warming_phase():
    # Warming until 2000, then a plateau (like Beijing): forecasts must stay near the recent level.
    idx = pd.date_range("1971-01-01", "2020-12-01", freq="MS")
    rng = np.random.default_rng(2)
    years = idx.year + (idx.month - 1) / 12
    level = np.where(years < 2000, (years - 1971) * 0.08, (2000 - 1971) * 0.08)
    y = 12 + 9 * np.sin(2 * np.pi * (idx.month - 4) / 12) + level + rng.normal(0, 0.6, len(idx))
    monthly = pd.DataFrame({"station_id": "S", "date": idx, "tavg_c": y})
    res = ml._train_trend_sync(monthly, "S", horizon=60, test_months=24)
    fc = np.array([r["predicted_c"] for r in res["forecast"]])
    expected = 12 + 9 * np.sin(2 * np.pi * (pd.date_range("2021-01-01", periods=60, freq="MS").month - 4) / 12) + 29 * 0.08
    assert abs(float(np.mean(fc - expected))) < 0.5  # a full-record trend would overshoot by ~1 °C


def test_trend_model_refuses_short_series():
    idx = pd.date_range("2010-01-01", periods=100, freq="MS")
    monthly = pd.DataFrame({"station_id": "S", "date": idx, "tavg_c": np.arange(100.0)})
    try:
        ml._train_trend_sync(monthly, "S", horizon=6, test_months=24)
    except ValueError as e:
        assert "120" in str(e)
    else:
        raise AssertionError("expected ValueError for short series")


def test_quality_control_flags_only_unsupported_isolated_spikes():
    from app.services.quality import find_spikes
    dates = pd.date_range("2000-01-01", "2004-12-31", freq="D")
    rng = np.random.default_rng(3)
    t = 20 + rng.normal(0, 1.0, len(dates))
    g = pd.DataFrame({"date": dates, "tavg_c": t, "tmax_c": t + 5, "tmin_c": t - 5})
    i_bad, i_heat = 400, 900
    g.loc[i_bad, ["tavg_c", "tmax_c", "tmin_c"]] = [8.0, np.nan, np.nan]          # lone spike, no Tmax/Tmin
    g.loc[i_heat - 2:i_heat + 2, "tavg_c"] = 30.0                                  # real 5-day heatwave
    g.loc[i_heat - 2:i_heat + 2, "tmax_c"] = 37.0
    mask = find_spikes(g)
    assert bool(mask.loc[i_bad]) is True
    assert not mask.loc[i_heat - 2:i_heat + 2].any()
    assert int(mask.sum()) == 1


async def _task(client, h, task_id):
    async def done():
        tasks = (await client.get("/api/ml/tasks", headers=h)).json()
        t = next((x for x in tasks if x["id"] == task_id), None)
        return t if t and t["status"] in ("succeeded", "failed") else None
    return await wait_for(done, timeout=300, interval=1)


async def test_anomaly_detection_finds_injected_spike(client, admin_h, db, dataset):
    r = await client.post("/api/ml/anomalies/run", json={"station_ids": ["TEST0001", "TEST0002", "TEST0003"]}, headers=admin_h)
    assert r.status_code == 202
    t = await _task(client, admin_h, r.json()["id"])
    assert t["status"] == "succeeded", t.get("error")
    spike = await db.anomalies.find_one({"station_id": "TEST0001", "metric": "tavg_c", "method": "zscore",
                                         "date": pd.Timestamp("2010-07-15", tz="UTC").to_pydatetime()})
    assert spike is not None and spike["zscore"] > 5 and spike["severity"] == "critical"
    model = await db.ml_models.find_one({"_id": __import__("bson").ObjectId(t["model_id"])})
    assert "ground truth" in model["evaluation_note"]


async def test_trend_training_through_api_stores_versioned_model_and_prediction(client, admin_h, db, dataset):
    ids = []
    for _ in range(2):
        r = await client.post("/api/ml/train/trend", json={"station_id": "TEST0002", "horizon_months": 12}, headers=admin_h)
        t = await _task(client, admin_h, r.json()["id"])
        assert t["status"] == "succeeded", t.get("error")
        ids.append(t["model_id"])
    models = (await client.get("/api/ml/models", params={"model_type": "trend"}, headers=admin_h)).json()
    mine = sorted([m for m in models if m["scope"] == "TEST0002"], key=lambda m: m["version"])
    assert [m["version"] for m in mine] == [1, 2]
    assert [m["status"] for m in mine] == ["archived", "active"]
    assert {"rmse", "mae", "r2"} <= set(mine[-1]["metrics"])
    preds = (await client.get("/api/ml/predictions", params={"scope": "TEST0002"}, headers=admin_h)).json()
    assert preds and preds[0]["horizon"] == 12
    r = await client.post("/api/ml/predict", json={"model_id": ids[-1], "horizon_months": 6}, headers=admin_h)
    assert r.status_code == 201 and len(r.json()["forecast"]) == 6


async def test_analyst_can_predict_but_not_train(client, analyst_h, admin_h):
    models = (await client.get("/api/ml/models", params={"model_type": "trend", "status": "active"}, headers=analyst_h)).json()
    assert models
    assert (await client.post("/api/ml/predict", json={"model_id": models[0]["id"], "horizon_months": 3}, headers=analyst_h)).status_code == 201
    assert (await client.post("/api/ml/train/trend", json={"station_id": "TEST0001"}, headers=analyst_h)).status_code == 403
