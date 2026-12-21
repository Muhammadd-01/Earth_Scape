# Project Report — EarthScape Climate Agency

> **Understanding Climate. Predicting Tomorrow.**
> A big-data climate intelligence platform built on Hadoop (HDFS, YARN, MapReduce), Kafka, MongoDB, FastAPI, React and scikit-learn.

_Aptech eProject · Big Data · Report date 2026-12-21_

## 1. Introduction

The EarthScape Climate Agency collects climate data from weather stations, satellite products and environmental sensors. This project delivers a platform that stores, processes, analyses and visualises that data so the agency can make informed decisions.

The problem and objectives are in `PROBLEM_DEFINITION.md`. Every functional requirement in the specification is traced in `REQUIREMENTS_MATRIX.md`.

## 2. Solution overview

![Overview](screenshots/01-overview.jpg)

- **Data lake on HDFS.** Uploaded datasets are validated, normalised and partitioned by source, region and year under `/earthscape/raw`.
- **Batch processing on Hadoop.** Five MapReduce jobs run as Hadoop Streaming applications on YARN: temperature, precipitation, climate trends, data quality and greenhouse gases.
- **Real-time processing with Kafka.** Sensor events are validated, checked against alert rules, pushed to browsers over WebSocket and written to HDFS every minute.
- **Machine learning.** Per-station temperature forecasts with uncertainty; anomaly detection by three methods; correlation analysis; a hot-month impact indicator. All are versioned and evaluated against baselines.
- **Web application.** 15 role-guarded sections for administrators and analysts, in the agency palette, with dark and light themes.
- **Operations.** Alerts, reports, support tickets, monitoring, an audit trail and encrypted backups.

The architecture, DFDs, use cases, sequence and activity diagrams are in `SYSTEM_ARCHITECTURE.md`.

## 3. Data

| Dataset | Source | Volume |
|---|---|---|
| GHCN-Daily, 11 stations, 1970–2026 | NOAA NCEI | 218,704 station-days |
| CO₂ and greenhouse gases | Our World in Data | 56,269 country-years |
| Simulated sensor stream | EarthScape simulator (labelled) | 3,322 events stored, 1.53 MB on HDFS |

All observations are real. The only generated data is the sensor stream, which is labelled `simulated` and excluded from analytics, and the synthetic test series used inside automated tests.

## 4. Results

### Big-data processing

![Processing](screenshots/05-big-data-processing.jpg)

All five jobs ran on YARN over 219,037 input records, taking 26–34 s each on a single node. In total they produced 154,420 result records, for example 7,129 station-months of temperature and 128,934 country-years of emissions.

### Machine learning

![Predictions](screenshots/07-predictions.jpg)

| Model | Result |
|---|---|
| Temperature forecasts (11 stations) | Recursive 36-month hold-out RMSE 0.52–2.65 °C. 10 of 11 beat the seasonal-naive baseline by 16–37 % (Potsdam 1.49 vs 2.04 °C); Tokyo does not (1.42 vs 1.41 °C) and is flagged in the app |
| Anomaly detection | 1,746 candidates (critical 39, high 307), each with a plain-language explanation |
| Correlation | Station temperature anomaly vs world CO₂: r = 0.89 over 55 years. Stated as correlation, not causation |
| Impact indicator | F1 0.49, ROC-AUC 0.63. Reported as weak; not a hazard predictor |

### Real-time

![Monitoring](screenshots/02-climate-monitoring.jpg)

Kafka transport was verified end to end, from the simulator to the browser and to HDFS. Alerts were de-duplicated: thousands of events produced 5 alerts.

## 5. Testing

69 backend tests and 15 frontend tests pass. Integration checks ran on the real cluster, and the walkthrough covered all 15 pages. Testing found five defects, all now fixed:
- a PDF report crash;
- missing NetCDF4 support;
- a blank page caused by sorting frozen data;
- map tiles that needed an API key;
- a truncated KPI.

See `TESTING_REPORT.md`.

## 6. Final implementation report

| Area | Delivered | Verified by | Status |
|---|---|---|---|
| Authentication | JWT, rotating refresh cookie, lockout, reset, sessions, login history | 9 pytest + 4 Vitest | ✅ Done |
| RBAC | 29 permissions, 105 protected routes, UI guards | 28 pytest + 4 Vitest | ✅ Done |
| Ingestion | CSV, JSON, GeoJSON, Excel, Parquet, NetCDF3/4; profile → map → commit; checksums | 15 pytest; 2 real datasets | ✅ Done |
| HDFS | WebHDFS storage, partitioned layout | live NameNode; read-back | ✅ Done |
| MapReduce | 5 Hadoop Streaming jobs on YARN | YARN runs; 6 pytest vs pandas | ✅ Done |
| Kafka streaming | Producer, consumer, simulator, WebSocket, HDFS batches | live end-to-end check | ✅ Done |
| Machine learning | Trend, anomaly, correlation, impact; registry, versioning | 5 pytest; live training | ✅ Done |
| Dashboards and maps | 15 pages, KPIs from data, Leaflet with real coordinates | browser walkthrough | ✅ Done |
| Alerts | Rules, de-duplication, cooldown, notifications | pytest; live stream alerts | ✅ Done |
| Reports | PDF, Excel, CSV, JSON, Parquet with sources | pytest; generated PDFs | ✅ Done |
| Support | Tickets, workflow, internal notes | pytest | ✅ Done |
| Monitoring | Health, resources, request metrics, events, audit | live page | ✅ Done |
| Backup and restore | Encrypted, scheduled, verified restore | pytest; 375k-document backup | ✅ Done |
| Job recovery | Orphaned YARN apps killed after a crash | live crash test | ✅ Done |
| Tableau | 5 export views + guide | views downloaded and parsed | ⚠️ Partial (Tableau not installed) |
| Impala | External-table DDL | written against the real layout | ⚠️ Template (not installed) |
| Docker | Compose for lightweight and full profiles | — | ⚠️ Template (Docker not installed) |
| R | Analysis script | 4.6.2 | ✅ Executed (`notebooks/climate_analysis_R_output.txt`) |
| Notebook | Exploration notebook on real samples | cells executed | ✅ Done |
| Satellite imagery | Gridded NetCDF only | gridded test | ⚠️ Partial |
| 99 % uptime | Health probe, measured uptime | — | ⚠️ Target, not claimed |
| Video | Recording script | — | ⏳ To record |

## 7. Conclusion

EarthScape meets the specification's functional requirements on genuine big-data infrastructure. HDFS holds the data, YARN runs the MapReduce jobs, and Kafka carries the stream; none of these is mocked. Where something wasn't available, it is labelled rather than imitated: Impala, Tableau, R, Docker, labelled hazard data and long-term uptime measurements.

The recommended next steps are in `IMPLEMENTATION_ROADMAP.md`.

## Appendix: document index

| Document | Content |
|---|---|
| `PROBLEM_DEFINITION.md` | Background, problem, objectives, scope |
| `DESIGN_SPECIFICATIONS.md` | Stack, decisions, UI design system, permissions |
| `SYSTEM_ARCHITECTURE.md` | Architecture and all process diagrams |
| `DATABASE_DESIGN.md` | ER diagram, collections, indexes |
| `API_DOCUMENTATION.md` | 112 operations with permissions (generated) |
| `DATA_PROCESSING_WORKFLOW.md` | Acquisition, ingestion, MapReduce, streaming |
| `MACHINE_LEARNING_DOCUMENTATION.md` | Models, validation, metrics, limitations |
| `TESTING_REPORT.md` | Tests, integration evidence, defects |
| `USER_GUIDE.md` | Every page, FAQ, tutorials |
| `DEVELOPER_GUIDE.md` | Layout, conventions, extension how-tos |
| `INSTALLATION_GUIDE.md` | Lightweight and full profiles, troubleshooting |
| `DEPLOYMENT_GUIDE.md` | Resources, Docker, hardening, scaling |
| `SECURITY_DOCUMENTATION.md` | Controls and residual risks |
| `ASSUMPTIONS.md` | All assumptions |
| `TABLEAU_GUIDE.md` | Extracts and workbook design |
| `VIDEO_DEMONSTRATION_SCRIPT.md` | Recording plan |
| `REQUIREMENTS_MATRIX.md` | Requirement traceability |
| `IMPLEMENTATION_ROADMAP.md` | Delivered steps and next steps |
| `PROJECT_ANALYSIS.md` | Initial environment analysis |
