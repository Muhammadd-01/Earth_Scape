# Machine Learning Documentation — EarthScape Climate Agency

All models are trained with **scikit-learn** on the ingested observations and MapReduce outputs, in `backend/app/services/ml.py`.

- No paid or external AI service is used.
- Rows flagged `simulated` are always excluded from training.
- Every run is stored in the `ml_models` registry with:
  - a version number and an `active`/`archived` status
  - the algorithm and parameters
  - the validation method and metrics
  - a baseline
  - limitations
- The fitted model artifact is saved to HDFS `/earthscape/models/`.

The figures below are from the development database on 2026-12-21. They come from training on 11 GHCN-Daily stations (1970–2026).

## 1. Temperature trend forecasting (`trend`, one model per station)

Forecasting engine v2 (`services/forecasting.py`). A monthly series is decomposed into **climatology + trend + anomaly**, the parts that are physically meaningful for temperature, instead of fitting generic regressors to raw values.

| Aspect | Detail |
|---|---|
| Target | Monthly mean temperature (°C), from quality-controlled daily data (months need ≥ 80 % daily coverage; isolated single-day spikes flagged by QC are excluded) |
| Candidates (8) | 30-year climatology (no trend); climatology + robust (Huber) linear trend over the full record, the last 30 years and the last 20 years, each with and without an **AR(3)** model of the remaining anomaly; climatology + recent 5-year level; climatology + recent level + damped 30-year trend |
| Validation | **Rolling-origin backtest**: 6 forecast origins, each forecasting the following **24 months** recursively from data before the origin (144 test months per station). Nothing after an origin is used to forecast it |
| Baselines | Seasonal naive (same month of the last observed year, held fixed over the horizon, as a fair recursive forecast) and 30-year climatology |
| Selection | Average of the **3 candidates with the lowest backtest RMSE** (an ensemble is more stable than the single winner); refit on all data |
| Prediction interval | Per-calendar-month residual spread, **calibrated** so 95 % intervals cover 95 % of backtest errors. Beyond the backtest horizon it widens with trend-slope uncertainty and disagreement between candidate models, so long-range forecasts are honestly less certain |
| Error by lead time | RMSE for each lead month 1–24 is stored and charted |
| Minimum data | 120 valid months, otherwise training is refused |
| Refresh | Scheduled champion/challenger retraining (§5) |

Active models (rolling-origin backtest, 144 test months each, development database 2026-12-21):

| Station | Ensemble members | RMSE °C | MAE °C | R² | Seasonal-naive RMSE °C | Skill vs naive | Skill vs climatology | 95 % interval coverage |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Jomo Kenyatta Intl (KE000063740) | trend (full record), trend (full) + AR(3), recent 5-y level | 0.54 | 0.42 | 0.82 | 0.91 | +40 % | +37 % | 94 % |
| Sydney (Observatory Hill) (ASN00066062) | trend (30 y) + AR(3), trend (20 y) + AR(3), damped 30-y trend | 0.82 | 0.65 | 0.95 | 1.02 | +20 % | +29 % | 95 % |
| Los Angeles Intl Ap (USW00023174) | 30-y climatology, trend (full) + AR(3), trend (full record) | 1.14 | 0.91 | 0.86 | 1.60 | +29 % | -1 % | 96 % |
| Beijing (CHM00054511) | trend (20 y) + AR(3), 30-y climatology, recent 5-y level | 1.16 | 0.92 | 0.99 | 1.39 | +16 % | +17 % | 94 % |
| Heathrow (UKM00003772) | trend (full record), trend (full) + AR(3), recent 5-y level | 1.18 | 0.97 | 0.94 | 1.72 | +31 % | +21 % | 95 % |
| Tokyo (JA000047662) | trend (full) + AR(3), trend (full record), trend (30 y) + AR(3) | 1.21 | 0.97 | 0.97 | 1.62 | +25 % | +15 % | 96 % |
| New Delhi/Safdarjun (IN022021900) | 30-y climatology, trend (full) + AR(3), trend (full record) | 1.27 | 1.01 | 0.97 | 1.75 | +27 % | +2 % | 95 % |
| Sao Paulo (Aeroport (BR00E3-0520) | trend (20 y) + AR(3), 30-y climatology, trend (30 y) + AR(3) | 1.32 | 1.08 | 0.66 | 1.80 | +27 % | +3 % | 98 % |
| Ny City Cntrl Park (USW00094728) | recent 5-y level, damped 30-y trend, trend (30 y) + AR(3) | 1.47 | 1.17 | 0.97 | 2.11 | +30 % | +11 % | 97 % |
| Potsdam (GM000003342) | trend (full) + AR(3), trend (30 y) + AR(3), recent 5-y level | 1.55 | 1.23 | 0.95 | 2.05 | +24 % | +26 % | 92 % |
| Moscow (RSM00027612) | trend (30 y) + AR(3), trend (full record), trend (full) + AR(3) | 2.45 | 1.94 | 0.93 | 3.25 | +24 % | +14 % | 98 % |

Skill = 1 − RMSE ÷ baseline RMSE. **All 11 models beat the seasonal-naive baseline, by 16–40 %.** Against the stronger 30-year climatology baseline, 10 of 11 are better, but Los Angeles (−1 %), New Delhi (+2 %) and São Paulo (+3 %) are effectively equal to it: their recent monthly means vary little beyond the seasonal cycle, so a trend term adds little. The Predictions page shows both comparisons rather than hiding this. Calibrated 95 % intervals contain 92–98 % of backtest outcomes.

High R² mostly reflects the seasonal cycle, so **RMSE compared with the baselines is the meaningful figure.** Monthly temperature contains weather noise that no model can forecast months ahead. An RMSE of about 0.5–2.5 °C is therefore the expected level of accuracy, and it is reported as is, never as "accurate prediction".

Moscow's series ends with gaps (last complete month 2021-08), so its forecast origin is older and its error larger. The chart shows the gap; it is not interpolated.

## 2. Anomaly detection (`anomaly`)

Three independent methods run on daily data:

| Method | Rule | Severity |
|---|---|---|
| z-score vs day-of-year climatology | Daily TAVG compared with a day-of-year mean and standard deviation per station, smoothed over a ±7-day window; flagged when \|z\| ≥ 3 | critical ≥ 4.5, high ≥ 3.5, otherwise medium |
| Percentile rainfall | Daily PRCP above the station's 99.5th percentile of wet-day totals | high above the 99.9th percentile, otherwise medium |
| Isolation Forest | 200 trees, contamination 0.5 %, per station (> 1,000 days) on temperature z-score, diurnal range and log rainfall | low |

Latest run: **1,743 detections** (z-score 878, Isolation Forest 623, percentile rainfall 242; 14 % of flagged days are flagged by more than one method).
- By method: z-score 881, isolation forest 623, percentile 242.
- By severity: critical 39, high 307, medium 777, low 623.
- Agreement between the z-score and Isolation Forest methods is 0.14. Low agreement is expected because the methods look for different things.

Each detection has a plain-language explanation. For example: "Daily mean temperature … was 9.8 °C above the 15 Jul climatological mean …"

**There is no labelled ground truth**, so detections are *candidates for analyst review* (status `new → investigating → confirmed/dismissed`), not confirmed events. New high-severity detections from the last 45 days raise alerts.

Verification: `test_ml.py` injects a +15 °C spike into synthetic data and checks that it is detected as a critical z-score anomaly.

## 3. Correlation analysis (`correlation`)

- Pearson and Spearman correlations, with p-values, between deseasonalised monthly anomalies of TAVG, TMAX, TMIN, PRCP and diurnal range, over **5,658 station-months**. Per-station temperature–precipitation results are also produced.
- **Annual mean temperature anomaly vs world CO₂ emissions** (OWID, 55 years from 1970): Pearson r = 0.89 (p ≈ 1e-19), Spearman ρ = 0.90.
- The UI and reports state that **correlation is not causation**: both series trend upward over time, and 11 stations are not a global temperature record.

## 4. Climate impact indicator (`impact`)

| Aspect | Detail |
|---|---|
| Question | Will next month be a "hot month" at a station? |
| Label | ≥ 20 % of days with TMAX above the station's 1981–2010 90th percentile for that calendar month. That is at least twice the baseline frequency. The label is **derived from observations**, not external hazard data |
| Features | previous month's anomaly and hot-day fraction, trailing 12-month anomaly, seasonality, year index, latitude |
| Split | Train before 2015, test 2015 onward (time-ordered) |
| Models | Logistic regression and random forest, both with balanced class weights; the better F1 wins |
| Test result | Precision 0.35, recall 0.81, F1 0.49, ROC-AUC 0.63, Brier 0.21 (n = 776 test months, decision threshold 0.2). This is weak and reported as weak |

The model is **weak**, which is expected given one month of lead time and these features, and it is reported as such.

The impact model **does not predict floods, droughts, wildfires or other hazards**. No labelled hazard data is available. The framework can take new labelled targets when they exist.

## 5. Registry and lifecycle

- A manual training run creates version *N+1* as `active` and archives the previous active model for the same scope. An admin can re-activate any version.
- **Scheduled refresh (champion/challenger).** The leader instance checks hourly (`services/scheduler.py`). A trend model is retrained when a newer month of observations exists or it is older than `ml_schedule.interval_days` (default 7). The retrained model is a *challenger*. It replaces the active *champion* only if it beats the seasonal-naive baseline **and** its backtest RMSE is at most `max_rmse_increase_pct` (default 10 %) worse. Otherwise it is stored as `rejected`. A retrain that is identical to the champion (no new complete month) keeps the champion. Anomaly, correlation and impact models are re-run when data was ingested after them or they are older than the interval. Every decision is recorded in `retrain_runs` and shown under **Machine Learning → Auto-refresh**; an admin can force a refresh (`POST /api/ml/schedule/run?force=true`).
- Forecasts (`POST /api/ml/predict`) use the stored artifact; they are stored in `predictions` and written to HDFS `predictions/`. Analysts may generate forecasts but cannot train models.
- Training runs as a background task with progress over WebSocket (`ml_task`). Failures are recorded with their error and shown in the UI.

## 6. Reproducing

```powershell
cd backend
.venv\Scripts\python -m scripts.load_demo_data --ml      # trains trend (all stations), anomalies, correlation, impact
.venv\Scripts\python -m pytest tests\test_ml.py -q        # ML unit + API tests on an isolated database
```
