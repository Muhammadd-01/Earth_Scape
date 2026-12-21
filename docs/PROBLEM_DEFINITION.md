# Problem Definition — EarthScape Climate Agency

## Background

Climate change is driven by greenhouse-gas emissions, deforestation and land-use change. It is shifting climate patterns and making extreme weather more frequent and severe.

The **EarthScape Climate Agency** monitors these changes. It collects large volumes of climate data from:
- satellites (gridded products),
- weather stations (daily records going back decades),
- environmental sensors (continuous real-time readings).

The agency needs a platform that can store, process, analyse and visualise this data at scale, so analysts and decision makers can act on evidence.

## Problem statement

Without a dedicated platform, the agency's data is spread across files in incompatible formats. It is processed by hand on single machines and cannot be monitored as it arrives. In practice this means:

1. **Volume and variety.** Decades of daily station records, national emissions series and sensor streams arrive as CSV, JSON, Excel, Parquet, GeoJSON and NetCDF, with inconsistent column names, units and quality.
2. **Processing scale.** Aggregations across stations, regions, years and gases have to run in parallel and reproducibly. One analyst's spreadsheet doesn't scale or leave an audit trail.
3. **Timeliness.** Sensor readings must be checked against thresholds as they arrive, and the right people alerted without being flooded with duplicate alerts.
4. **Insight.** Analysts need trends, anomalies, correlations and forecasts with honest uncertainty, without overstating what the data supports.
5. **Governance.** Access must depend on role. Actions must be audited. Data must be protected at rest and in transit, and recoverable after failure.

## Objectives

| # | Objective | Measure of success |
|---|---|---|
| O1 | Secure, role-based access for administrators and analysts | Every protected API enforces its permission on the server (verified by 28 RBAC tests) |
| O2 | Ingest diverse historical and real-time climate data | 6 file formats + Kafka stream; validation, mapping and checksum-verified storage |
| O3 | Scalable, fault-tolerant storage | HDFS data lake with region/year partitioning |
| O4 | Parallel batch processing | 5 Hadoop MapReduce jobs on YARN, results traceable to the job and engine |
| O5 | Real-time processing integrated with batch | Kafka → validation → alerts/WebSocket, and 60-second batches to HDFS |
| O6 | Predictive analytics | Trend forecasting, anomaly detection, correlation and an impact indicator, versioned and evaluated against baselines |
| O7 | Interactive visualisation | 15-section web application with dashboards, maps and an explorer; Tableau-ready exports |
| O8 | Notifications | Threshold and event alerts with de-duplication, cooldown and per-user preferences |
| O9 | Support | Ticketing with staff workflow |
| O10 | Operability | Monitoring of services, resources and processing times; encrypted automated backups with verified restore |

## Scope

**In scope**
- The web platform (FastAPI + React).
- The single-node Hadoop/HDFS/YARN and Kafka deployment, and the MongoDB operational store.
- ML with scikit-learn.
- Report generation and Tableau/Impala integration artifacts.
- Real public data: NOAA GHCN-Daily and OWID CO₂.

**Out of scope** (see `ASSUMPTIONS.md`)
- Raw satellite *imagery* (GeoTIFF/HDF-EOS scenes). Gridded NetCDF products are supported.
- Hazard forecasting such as floods or droughts, which would need labelled hazard data.
- Multi-node cluster operations, and a measured uptime SLA.

## Stakeholders

| Stakeholder | Needs |
|---|---|
| Climate analysts | Explore and compare data, forecasts with uncertainty, anomaly review, reports, personal alerts |
| Administrators / data engineers | Ingest and validate data, run and monitor jobs, train models, manage users, backups and settings |
| Agency leadership | Overview KPIs, maps, PDF reports with sources and limitations |
| External tools (Tableau, R, notebooks) | Clean, documented extracts |
