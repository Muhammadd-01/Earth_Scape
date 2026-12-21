"""Monthly temperature forecasting: decomposition models selected by rolling-origin backtests.

Each candidate splits a station's monthly mean temperature into

    climatology(month)  +  long-term signal (trend, recent level or damped trend)  +  short-term anomaly (AR)

which captures any seasonal shape (e.g. New Delhi's pre-monsoon peak), extrapolates warming with linear
models (tree models cannot extrapolate a trend), and lets anomaly persistence decay towards the climate
signal. Candidates differ in which history they trust (full record, last 30 or 20 years, recent level), and a
plain 30-year climatology competes too, for stations whose climate shows no exploitable signal.

Evaluation is rolling-origin: from several forecast origins the model is refit on data before the origin
only and forecasts the next `horizon` months recursively. Baselines (seasonal naive, climatology) are
evaluated from the same origins, so the comparison is fair. The final model is the average of the three
best candidates; its backtest errors are the errors of that average.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd
from sklearn.linear_model import HuberRegressor

CANDIDATES: dict[str, dict[str, Any]] = {
    "trend_full": {"label": "Climatology + trend (full record)", "years": None, "ar": False},
    "trend_full_ar": {"label": "Climatology + trend (full record) + AR(3) anomaly", "years": None, "ar": True},
    "trend_30y_ar": {"label": "Climatology + trend (last 30 years) + AR(3) anomaly", "years": 30, "ar": True},
    "trend_20y_ar": {"label": "Climatology + trend (last 20 years) + AR(3) anomaly", "years": 20, "ar": True},
    "level_60m": {"label": "30-year climatology + recent 5-year level", "level": 60},
    "damped_trend": {"label": "30-year climatology + recent level + damped 30-year trend", "damped": 0.85},
    "climatology_30y": {"label": "30-year climatology (no trend)", "clim_only": True},
}
ENSEMBLE_SIZE = 3
AR_ORDER = 3
MIN_TRAIN_MONTHS = 120


def month_index(idx: pd.DatetimeIndex) -> np.ndarray:
    return ((idx.year - 1970) * 12 + idx.month - 1).to_numpy(dtype=float)


def station_series(monthly: pd.DataFrame, station_id: str) -> pd.Series:
    """Continuous monthly series (missing months as NaN) ending at the last valid month."""
    st = monthly[monthly.station_id == station_id].set_index("date")["tavg_c"].astype(float)
    if st.notna().sum() == 0:
        return st
    s = st.reindex(pd.date_range(st.index.min(), st.index.max(), freq="MS"))
    return s.loc[: s.last_valid_index()]


def _climatology(s: pd.Series) -> np.ndarray:
    c = s.groupby(s.index.month).mean().reindex(range(1, 13))
    return c.interpolate(limit_direction="both").to_numpy()


def _anomaly(s: pd.Series, clim: np.ndarray) -> pd.Series:
    return s - clim[s.index.month - 1]


def fit(name: str, train: pd.Series) -> dict:
    """Fit candidate `name` on `train` (monthly series). Returns a JSON/pickle-friendly state."""
    spec = CANDIDATES[name]
    years = spec.get("years")
    if spec.get("level") or spec.get("damped") or spec.get("clim_only"):
        years = 30
    window = train if years is None else train.loc[train.index[-1] - pd.DateOffset(years=years):]
    clim = _climatology(window)
    anom = _anomaly(train, clim)
    state: dict[str, Any] = {"name": name, "clim": clim.tolist()}
    a = anom.loc[window.index].dropna()
    t = month_index(a.index)
    hub = HuberRegressor(max_iter=500).fit(t.reshape(-1, 1), a.to_numpy())
    slope, intercept = float(hub.coef_[0]), float(hub.intercept_)
    # Standard error of the slope (OLS formula on Huber residuals), for long-horizon interval growth.
    resid = a.to_numpy() - (intercept + slope * t)
    sxx = float(((t - t.mean()) ** 2).sum()) or 1.0
    state.update(slope=slope, intercept=intercept, slope_se=float(math.sqrt((resid ** 2).sum() / max(len(t) - 2, 1) / sxx)))
    detr = anom - (intercept + slope * month_index(anom.index))
    # Residual spread by calendar month (winter months vary more than summer ones at most stations).
    sd = detr.groupby(detr.index.month).std().reindex(range(1, 13))
    state["resid_sd"] = sd.fillna(float(detr.std())).to_numpy().tolist()
    if spec.get("ar"):
        r = detr.interpolate(limit=2)
        X = np.column_stack([r.shift(k) for k in range(1, AR_ORDER + 1)])
        y = r.to_numpy()
        ok = ~np.isnan(X).any(axis=1) & ~np.isnan(y)
        state["ar"] = np.linalg.lstsq(X[ok], y[ok], rcond=None)[0].tolist() if ok.sum() > 24 else [0.0] * AR_ORDER
    if spec.get("level"):
        state["level_months"] = int(spec["level"])
    if spec.get("damped"):
        state["phi_year"] = float(spec["damped"])
    return state


def predict(state: dict, history: pd.Series, idx: pd.DatetimeIndex) -> np.ndarray:
    """Forecast months `idx` (after the end of `history`) from a fitted state and the observed history."""
    spec = CANDIDATES[state["name"]]
    clim = np.asarray(state["clim"])
    seasonal = clim[idx.month - 1]
    anom = _anomaly(history, clim)
    if spec.get("clim_only"):
        return seasonal
    if spec.get("level"):
        return seasonal + float(anom.dropna().iloc[-state["level_months"]:].mean())
    if spec.get("damped"):
        level = float(anom.dropna().iloc[-36:].mean())
        h = month_index(idx) - month_index(history.index[-1:])[0]
        phi = state["phi_year"] ** (1 / 12)
        return seasonal + level + state["slope"] * phi * (1 - phi ** h) / (1 - phi)
    trend = state["intercept"] + state["slope"] * month_index(idx)
    out = seasonal + trend
    if state.get("ar"):
        detr = (anom - (state["intercept"] + state["slope"] * month_index(anom.index))).interpolate(limit=2)
        hist = list(detr.fillna(0.0).to_numpy()[-AR_ORDER:][::-1])
        coef = np.asarray(state["ar"])
        ar = []
        for _ in range(len(idx)):
            v = float(np.dot(coef, hist[:AR_ORDER]))
            ar.append(v)
            hist.insert(0, v)
        out = out + np.asarray(ar)
    return out


def predict_ensemble(states: list[dict], history: pd.Series, idx: pd.DatetimeIndex) -> np.ndarray:
    return np.mean([predict(s, history, idx) for s in states], axis=0)


def baseline_seasonal_naive(train: pd.Series, idx: pd.DatetimeIndex) -> np.ndarray:
    """Repeat the last observed value of each calendar month (climatology where that month is missing)."""
    clim = _climatology(train)
    last = train.dropna().iloc[-12:]
    by_month = {d.month: v for d, v in last.items()}
    return np.array([by_month.get(m, clim[m - 1]) for m in idx.month])


def baseline_climatology(train: pd.Series, idx: pd.DatetimeIndex) -> np.ndarray:
    return _climatology(train)[idx.month - 1]


def _metrics(err: np.ndarray, obs: np.ndarray) -> dict:
    if len(err) == 0:
        return {"rmse": None, "mae": None, "r2": None, "bias": None, "n": 0}
    ss_tot = float(((obs - obs.mean()) ** 2).sum()) or 1.0
    return {"rmse": round(float(np.sqrt(np.mean(err ** 2))), 4), "mae": round(float(np.mean(np.abs(err))), 4),
            "r2": round(1 - float((err ** 2).sum()) / ss_tot, 4), "bias": round(float(np.mean(err)), 4), "n": int(len(err))}


def backtest_origins(series: pd.Series, horizon: int, folds: int) -> list[int]:
    origins = []
    for k in range(folds):
        o = len(series) - horizon - 12 * k
        if o > 0 and series.iloc[:o].notna().sum() >= MIN_TRAIN_MONTHS:
            origins.append(o)
    return origins


def train(series: pd.Series, horizon: int, backtest_horizon: int = 24, folds: int = 6) -> dict:
    if series.notna().sum() < MIN_TRAIN_MONTHS + backtest_horizon:
        raise ValueError(f"Need at least {MIN_TRAIN_MONTHS} valid months plus a {backtest_horizon}-month test window "
                         f"(this station has {int(series.notna().sum())}); not enough to train")
    origins = backtest_origins(series, backtest_horizon, folds)
    preds: dict[str, list[np.ndarray]] = {n: [] for n in [*CANDIDATES, "seasonal_naive", "climatology"]}
    obs_all, lead_all, month_all, origin_dates = [], [], [], []
    for o in origins:
        tr, te = series.iloc[:o], series.iloc[o:o + backtest_horizon]
        mask = te.notna().to_numpy()
        for n in CANDIDATES:
            preds[n].append(predict(fit(n, tr), tr, te.index)[mask])
        preds["seasonal_naive"].append(baseline_seasonal_naive(tr, te.index)[mask])
        preds["climatology"].append(baseline_climatology(tr, te.index)[mask])
        obs_all.append(te.to_numpy()[mask])
        lead_all.append(np.arange(1, backtest_horizon + 1)[mask])
        month_all.append(te.index.month.to_numpy()[mask])
        origin_dates.append(te.index[0].strftime("%Y-%m-%d"))
    obs = np.concatenate(obs_all)
    leads = np.concatenate(lead_all)
    months = np.concatenate(month_all)
    P = {n: np.concatenate(v) for n, v in preds.items()}
    cand = {n: _metrics(P[n] - obs, obs) for n in CANDIDATES}
    ranked = sorted(CANDIDATES, key=lambda n: cand[n]["rmse"])
    members = ranked[:ENSEMBLE_SIZE]
    ens_pred = np.mean([P[n] for n in members], axis=0)
    err = ens_pred - obs
    metrics = _metrics(err, obs)
    baselines = {b: _metrics(P[b] - obs, obs) for b in ("seasonal_naive", "climatology")}

    # Final members refit on the full series.
    states = [fit(n, series) for n in members]
    # Interval: calendar-month residual spread, scaled so that it matches the backtest error (calibration),
    # widened beyond the backtest horizon by the uncertainty of the trend slope.
    sd_m = np.mean([np.asarray(s["resid_sd"]) for s in states], axis=0)
    calib = float(np.sqrt(np.mean(err ** 2)) / np.sqrt(np.mean(sd_m[months - 1] ** 2)))
    slope_se = float(np.mean([s["slope_se"] for s in states]))
    z = 1.96
    sig_bt = sd_m[months - 1] * calib
    coverage = float(np.mean(np.abs(err) <= z * sig_bt))
    by_lead = [{"lead": int(l), "rmse": round(float(np.sqrt(np.mean(err[leads == l] ** 2))), 4)}
               for l in range(1, backtest_horizon + 1) if (leads == l).any()]

    fc_idx = pd.date_range(series.index[-1] + pd.DateOffset(months=1), periods=horizon, freq="MS")
    fc = predict_ensemble(states, series, fc_idx)
    # All candidates refit on the full series: their disagreement measures structural (model) uncertainty,
    # which matters beyond the horizon the backtest could check.
    all_states = [s for s in states] + [fit(n, series) for n in CANDIDATES if n not in members]
    model = {"members": states, "all_states": all_states, "sd_month": sd_m.tolist(), "calib": calib,
             "slope_se": slope_se, "backtest_horizon": backtest_horizon, "z": z}
    return {
        "model": model, "members": members, "ranked": ranked, "candidates": cand, "metrics": metrics,
        "baselines": baselines, "by_lead": by_lead, "coverage_95": round(coverage, 3), "calibration": round(calib, 3),
        "origins": origin_dates, "forecast": forecast_rows(model, series, fc_idx, fc),
        "n_test": int(len(obs)), "n_train": int(series.notna().sum()),
        "train_range": [series.first_valid_index().strftime("%Y-%m-%d"), series.index[-1].strftime("%Y-%m-%d")],
    }


def interval_sigma(model: dict, series: pd.Series, idx: pd.DatetimeIndex, h: np.ndarray) -> np.ndarray:
    """95% half-width / z. Within the backtest horizon: calibrated calendar-month spread. Beyond it, two terms
    grow in: trend-slope uncertainty and the disagreement between all candidate models."""
    sd = np.asarray(model["sd_month"])[idx.month - 1] * model["calib"]
    beyond = np.maximum(h - model["backtest_horizon"], 0)
    slope = beyond * model["slope_se"]
    spread = np.std([predict(s, series, idx) for s in model.get("all_states", model["members"])], axis=0)
    ramp = np.minimum(beyond / 12, 1.0)
    return np.sqrt(sd ** 2 + slope ** 2 + (ramp * spread) ** 2)


def forecast_rows(model: dict, series: pd.Series, idx: pd.DatetimeIndex, fc: np.ndarray) -> list[dict]:
    h = np.arange(1, len(idx) + 1)
    sig = interval_sigma(model, series, idx, h)
    z = model["z"]
    return [{"date": d.strftime("%Y-%m-%d"), "predicted_c": round(float(v), 3), "lower_c": round(float(v - z * s), 3),
             "upper_c": round(float(v + z * s), 3)} for d, v, s in zip(idx, fc, sig)]


def forecast(model: dict, series: pd.Series, horizon: int) -> list[dict]:
    idx = pd.date_range(series.index[-1] + pd.DateOffset(months=1), periods=horizon, freq="MS")
    return forecast_rows(model, series, idx, predict_ensemble(model["members"], series, idx))
