# Tableau Guide — EarthScape Climate Agency

Tableau Desktop is not installed in the development environment, so this guide hasn't been tested against Tableau itself. Every extract it describes was downloaded and parsed on 2026-12-21; the row counts below are from that run. Tableau reads CSV, Excel and Parquet (Tableau 2023.1 and later).

## 1. Download the extracts

**In the app** (requires `data:export`, which both roles have):
- **Reports** generates any report as Excel, CSV or Parquet.
- **Data Ingestion → dataset → Export** downloads a normalised dataset.

**Through the API:**

```
GET /api/analytics/exports/tableau                   → list of views
GET /api/analytics/exports/tableau/<view>?format=csv|parquet|xlsx
```

| View | Grain | Main fields | Source |
|---|---|---|---|
| `monthly_station_climate` | station × month (7,213 rows) | station_id, station_name, period, days, tavg_c, tmax_c, tmin_c, prcp_mm, latitude, longitude, country, region | MongoDB observations (real, simulated excluded) |
| `annual_station_trends` | station × year (584) | station_id, year, mean_c, days, region, anomaly_c | Climate Trend MapReduce output |
| `anomalies` | detection (1,746) | station_id, date, metric, method, value, expected, zscore, severity, explanation, latitude, longitude, region, country | Anomaly model |
| `predictions` | station × forecast month (264) | station_id, model_version, algorithm, date, predicted_c, lower_c, upper_c | Active trend models |
| `emissions_world` | year × gas (801) | year, gas, value_mt | GHG MapReduce output (OWID) |

## 2. Suggested workbook

1. **Connect → Text file** (CSV) or **Microsoft Excel**, and add the five extracts as separate data sources.
2. In `monthly_station_climate`, set `latitude` and `longitude` to the geographic roles Latitude and Longitude, and `period` to Date.
3. Suggested sheets:
   - **Map:** longitude/latitude, colour = AVG(tavg_c), filter on period (year), detail = station_id.
   - **Warming stripes:** columns = YEAR(period), rows = station_id, colour = AVG(tavg_c) on a diverging palette (`#55A6D9` → `#EF6461`).
   - **Trend:** `annual_station_trends`, line of anomaly_c by year per station, with a trend line (Analytics pane → Trend Line, linear).
   - **Forecast:** `predictions`, line of predicted_c with a band from lower_c to upper_c (dual axis, area).
   - **Anomalies:** a bar of COUNT by YEAR(date) coloured by severity, with explanation in the tooltip.
   - **Emissions:** an area chart of value_mt by year, coloured by gas.
4. Dashboard: the map with a year filter applied to all sheets, plus the trend and forecast sheets. Use the EarthScape palette (§3 of `DESIGN_SPECIFICATIONS.md`).

## 3. Live connection (production)

Where Impala is deployed on the cluster, run `infra/impala/earthscape_ddl.sql` and connect Tableau with **Cloudera Impala** (ODBC driver) to the `earthscape` database. Use the views `station_year_temperature`, `station_trends`, `station_year_precipitation` and `weather_observations`. Run `REFRESH` after new jobs or uploads.
