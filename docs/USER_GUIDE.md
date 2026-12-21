# User Guide — EarthScape Climate Agency

EarthScape turns climate datasets and sensor streams into dashboards, maps, forecasts, anomaly reviews and reports. There are two roles:

- **Analyst**: explores data, generates forecasts and reports, reviews anomalies, manages their own alert rules and raises support tickets.
- **Administrator**: does everything an analyst does, and also uploads data, runs Hadoop jobs, trains models, runs the sensor simulator, and manages users, settings and backups.

Pages your role can't use are hidden. If you open one by link, you see **Access restricted**.

Screenshots: `docs/screenshots/`.

## Getting started

1. Open the app (development: http://localhost:5173) and **Sign in**. New analysts can **Register**. Passwords need 10+ characters with upper case, lower case, a digit and a symbol.
2. **Forgot password?** sends a reset link that is valid for 30 minutes. In development the email is saved to `backend/var/outbox/`.
3. **Keep me signed in** keeps your session for 7 days. **User menu → Sign out** ends it.
4. Top bar:
   - **Global search** (Ctrl K): datasets, stations, reports, models.
   - **Notifications** (bell).
   - **Live** indicator: the WebSocket connection.
   - **Theme toggle**: dark or light, saved to your profile.
   - The sidebar collapses with the button next to the search box.

## Intelligence

- **Overview.** Eight KPIs calculated from the stored data:
  - Datasets, records, active sources and average temperature.
  - Anomalies, active jobs, models and pending alerts.

  Charts show the temperature trend, anomaly distribution, precipitation, regional comparison, monthly heatmap and emissions. The small **source** line under a chart names the job that produced it, and whether it ran on **Hadoop · YARN** or the **Local runner · not distributed**. Use the station filter at the top to focus on one station.
- **Climate Monitoring.** The live sensor feed arrives over WebSocket from Kafka. Readings from the simulator are always tagged **(simulated sensor)**. You can pause the feed, filter by sensor and see per-sensor charts. Administrators can start or stop the simulator and **Stop & flush** buffered events to HDFS.
- **Data Explorer.**
  1. Choose stations (Ctrl/Cmd-click for several), a date range, a granularity (day, month or year) and a metric.
  2. Switch between **Chart** and **Table**.
  3. Download the result with **CSV**.

  Simulated data is excluded.
- **Geospatial Analytics.** An interactive map with three layers you can toggle: weather stations (coloured by the selected metric), high-severity anomalies, and simulated stream sensors. Filter by metric, region and dates; click a station for details. All coordinates come from the source datasets.

## Data platform (administrators)

- **Data Ingestion.**
  - **Datasets** tab: search and sort. Open a dataset to see its profile, preview, ingestion log, checksum (**Verify checksum**) and exports.
  - **Upload & validate** tab:
    1. Drop a CSV, JSON, GeoJSON, Excel, Parquet or NetCDF file.
    2. Review the quality profile and preview.
    3. Adjust the column mapping. Tick **simulated** if the data isn't real observations.
    4. **Commit**. Progress is shown until the dataset is ready.
  - **HDFS browser** tab: browse `/earthscape`, download files, and delete files (with confirmation).
- **Big Data Processing.** The YARN banner shows cluster state. Each job card runs one of the five MapReduce jobs: temperature, precipitation, climate trends, data quality and greenhouse gases.
  1. Choose the input datasets and the engine. **Auto** uses Hadoop when it is available.
  2. Watch the map/reduce progress live.
  3. Open a run to see its counters, results, logs and YARN link. Use **Cancel** or **Retry** as needed.

## Analytics

- **Machine Learning.**
  - **Model registry**: every model version with its algorithm, metrics and limitations. Administrators can **Activate** an earlier version.
  - **Training** (administrators): trend per station, anomaly detection, correlation and impact indicator. Progress appears live.
  - **Correlation**: matrix, per-station results, and the temperature-vs-CO₂ scatter with its *correlation is not causation* note.
  - **Impact indicator**: metrics, limitations and the outlook.
- **Predictions.**
  1. Pick a station model and a horizon (1–120 months).
  2. Click **Generate forecast**.

  The chart shows observations, the forecast and the 95 % interval. The accuracy panel compares the model with the seasonal-naive baseline.
- **Anomaly Detection.** KPIs, a per-year chart by severity, and a filterable list. Open an anomaly to read its explanation and set a review status (new → investigating → confirmed or dismissed) with a note. Detections are *candidates*: there is no labelled ground truth.

## Operations

- **Alerts & Notifications.**
  - **Alerts** tab: acknowledge, resolve or reopen. Repeated triggers update one alert (with an *occurrences* count) instead of creating duplicates. After an alert is resolved, a cooldown suppresses re-alerting.
  - **Rules** tab: create threshold rules (metric, operator, threshold, station or region, severity, cooldown). Analysts create **personal** rules; administrators can also create **global** rules. **Test** evaluates a rule against the latest real observation without raising an alert.
- **Reports.**
  1. Choose a type and a format (PDF, Excel, CSV, JSON or Parquet), plus optional stations and dates.
  2. Click **Generate**.

  Types: climate trends, temperature, precipitation, anomalies, predictions, data quality, emissions, and (administrators only) processing and ingestion. Every report lists its data sources, methodology and limitations. Download or delete reports from the archive.
- **Support Center.** Raise a ticket (category, priority, description) and follow the conversation. Staff can set status, priority and assignee, and add internal notes that analysts don't see.

## Administration

- **System Monitoring.**
  - **Service health**: API, MongoDB, HDFS, YARN, Kafka and Impala.
  - Measured CPU, memory, disk and process figures.
  - **Performance**: request rate, latency (avg/p95), errors and slowest routes.
  - **Job history**, **System events** and the **Audit log**.

  Anything that can't be measured shows *unavailable*, never an estimate.
- **User Management.** Create users with an invite or a password. Open a user to change their role, trigger a secure credential reset, revoke sessions, deactivate or reactivate them, and see their logins and activity. The **Permissions** tab shows the role matrix.
- **Settings.**
  - **Profile**: name and organization.
  - **Security**: change password, see and revoke sessions, sign-in history.
  - **Notifications**: in-app and minimum severity.
  - **System settings** (administrators): processing, streaming, ML, alerts, backup and application sections. Storage and Kafka connection settings are read-only.
  - **Backups** (administrators): create, verify, and restore with confirmation.

## Data honesty

- Simulated readings and datasets are always labelled; they are excluded from analytics and model training.
- Map coordinates come only from source data.
- Forecasts show their uncertainty and their baseline comparison.
- The impact indicator does **not** predict floods, droughts or other hazards.
- System Monitoring does not claim uptime that hasn't been measured.

## FAQ

**Why does a chart say "Local runner · not distributed"?**
That result came from the local engine, which runs the same mapper and reducer scripts outside Hadoop. Results from YARN say **Hadoop · YARN**. An administrator can rerun the job with engine *Hadoop* when the cluster is up.

**Why is a KPI or panel showing "—" or "unavailable"?**
The underlying data or service doesn't exist yet. For example, no job has run, or Kafka is stopped. EarthScape never fills gaps with estimates. Run the relevant job or start the service.

**Are the live sensor readings real?**
Readings from sensors named `SIM-…` are simulated and labelled "(simulated sensor)". They're excluded from analytics and model training.

**Why is there a gap in a station's forecast history (e.g. Moscow)?**
The source data has missing months. Gaps are shown, not interpolated, and the forecast starts from the last observed month.

**Can the platform predict floods or droughts?**
No. There's no labelled hazard data. The impact indicator estimates the chance of an unusually hot month, and its accuracy is shown on the Machine Learning page.

**I keep getting the same alert.**
Repeated triggers of one condition update a single alert, increasing its *occurrences* count. After you resolve it, the rule's cooldown suppresses new alerts. Raise the threshold or the cooldown in **Alerts → Rules** if it's too sensitive.

**My upload failed.**
Open the dataset from **Data Ingestion** and read the ingestion log. Common causes: wrong file extension for the content, no date column, or no valid coordinates. Fix the mapping and upload again.

**How do I get data into Tableau, R or Excel?**
Use **Reports** (Excel, CSV or Parquet), the dataset **Export** button, or the Tableau views described in `TABLEAU_GUIDE.md`.

## Tutorials

1. **Compare two stations' warming.** Data Explorer → select Heathrow and New Delhi → granularity *Year*, metric *Mean temp* → Chart. Then open Overview → Temperature trend for the anomaly view.
2. **Forecast next year at a station.** Predictions → choose the station model → horizon 12 → Generate forecast. Check the accuracy panel against the baseline before using the numbers.
3. **Get told about heat at a station.** Alerts & Notifications → Rules → New rule: metric *tavg_c*, operator *greater than*, threshold 35, station, severity high → Save → Test.
4. **Share a monthly briefing.** Reports → Climate trends → PDF → Generate → Download. The PDF lists its sources and limitations.
