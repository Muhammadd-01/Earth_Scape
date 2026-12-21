# Requirements Matrix — EarthScape Climate Agency

_Last updated: 2026-12-21._

Status key:
- **Done**: implemented and verified as described in the Evidence column.
- **Partial**: implemented with a stated gap.
- **Template**: artifact written but not executed in this environment.

## Functional requirements (Aptech specification)

| # | Requirement | Implementation | Status | Evidence |
|---|---|---|---|---|
| F1 | Secure authentication with roles | bcrypt, 15-min JWT, rotating httpOnly refresh cookie with reuse detection, lockout, password reset, login history, sessions | Done | `test_auth.py` (9); browser sign-in and reload |
| F2 | Role-based access control | 29-permission catalogue, `require()` on 116 of 125 routes (the 9 public routes are the auth flow, health, the privacy notice and the maintenance schedule), object-level checks, UI nav/route guards | Done | `test_rbac.py` (35); `rbac.test.tsx` (4); `scripts/route_permissions.py` |
| F3 | Ingest diverse climate datasets | CSV, JSON, GeoJSON, Excel, Parquet, NetCDF3/4, GeoTIFF; upload → profile → map → commit | Done | `test_ingestion.py` (17, including 7 real sample formats); 2 real datasets (274,973 rows) |
| F3a | Satellite imagery | Gridded NetCDF and single-band **GeoTIFF rasters** (float/int, geographic WGS 84). Georeferencing from tie-point + pixel scale or model transform, nodata removed, block-averaged to ≤ 250,000 cells, date from the TIFF tag or filename. Projected CRSs and rotated grids are refused, never guessed; multispectral scene processing is out of scope | Done | `test_ingestion.py` GeoTIFF tests (pixel → lat/lon, nodata, CRS refusal); `services/raster.py` |
| F4 | Historical and real-time sources | Batch upload + Kafka stream (simulator and `POST /api/stream/events`) | Done | Kafka transport verified end to end |
| F5 | Compatibility with climate formats | NetCDF via xarray, unit conversion °F/K → °C, flexible column mapping | Done | gridded NetCDF flattened (time × lat × lon) |
| F6 | HDFS storage | WebHDFS client; layout `/earthscape/raw, processed, analytics, predictions, reports, models, backups` | Done | NameNode health; files read back via WebHDFS |
| F7 | Partitioning strategy | `raw/<category>/source=/region=/year=` partitions; `CombineTextInputFormat` for small files | Done | HDFS browser; job input paths |
| F8 | Hadoop MapReduce for parallel processing | 5 Hadoop Streaming jobs on YARN (temperature, precipitation, trends, quality, GHG) | Done | YARN apps _0012–_0016 succeeded; `test_mapreduce.py` (6) |
| F9 | Patterns, anomalies, correlations | Trend job (OLS °C/decade), 3-method anomaly detection, Pearson/Spearman correlation | Done | 1,746 anomalies; correlation over 5,658 station-months |
| F10 | Handle missing or incomplete data | TAVG derivation, invalid rows excluded and counted, coverage threshold (80 %) for trends, Data Quality job, gaps shown not interpolated | Done | Data Quality job output; ingestion logs |
| F11 | Real-time streaming integrated with batch | Kafka consumer → alerts/WebSocket + 60 s JSONL batches into the HDFS raw zone (processable by the Quality job) | Done | 11 batch files, 1.53 MB, on HDFS |
| F12 | ML: predictive trends and impacts | Per-station decomposition ensemble (8 candidates, top-3 average), rolling-origin backtests, calibrated intervals; impact indicator classifier | Done | 11 trend models, all beat seasonal naive by 16–40 %, 95 % intervals cover 92–98 %; impact F1 0.49 (reported as weak) |
| F13 | ML: anomaly detection, trend prediction, correlation | As F9 and F12 | Done | `test_ml.py` (8) |
| F14 | Regularly update and refine models | Scheduled champion/challenger refresh on the leader instance (hourly check; retrain on new data or age); challenger promoted only if it beats the baseline and is within 10 % of the champion's RMSE; every decision recorded; manual retrain, activate and roll back | Done | `test_compliance.py` (promotion rule, scheduled refresh); ML → Auto-refresh (24 recorded decisions) |
| F15 | Interactive dashboards | 15 pages: KPIs, charts, explorer, filters, live feed | Done | browser walkthrough; screenshots |
| F16 | Visualise patterns, anomalies, predictions | Trend and heatmap charts, anomaly charts, forecast with interval, Leaflet map with real coordinates | Done | screenshots 01–09 |
| F17 | Customisable, user-friendly UI | Station/date/metric filters, dark/light theme, collapsible sidebar, global search, saved preferences | Done | browser |
| F18 | Automated threshold alerts | Rule engine for stream events, anomalies, job and ingestion failures | Done | 5 stream alerts generated |
| F19 | Configurable, real-time notifications | Global and personal rules, severity, cooldown, de-duplication, WebSocket notifications, per-user minimum severity | Done | `test_alerts_backup_reports.py` |
| F20 | Feedback and support | Tickets with categories, priorities, staff workflow, internal notes, assignment | Done | `test_rbac.py` ticket visibility |

## Non-functional requirements

| # | Requirement | Implementation | Status | Evidence |
|---|---|---|---|---|
| N1 | Performance monitoring | Request metrics (avg/p95 per route), CPU/memory/disk, job durations, 60-s snapshots per instance (35-day history) | Done | System Monitoring |
| N2 | Optimisation strategies | Indexes, CombineTextInputFormat, 2 reducers, query caching, code-split bundles, container limits | Done | `DESIGN_SPECIFICATIONS.md` §6 |
| N3 | Encryption at rest and in transit | **In transit:** Apache gateway with TLS 1.2/1.3, HSTS, HTTP→HTTPS redirect, secure cookies, `wss://`. **At rest:** restricted datasets Fernet-encrypted in the HDFS `secure/` zone; encrypted backups; hashed passwords and tokens. MongoDB Community has no at-rest encryption, so restricted rows loaded into MongoDB are protected by access control only | Done (with the stated MongoDB limit) | `test_compliance.py` (encrypted dataset); TLS check through the gateway; `SECURITY_DOCUMENTATION.md` |
| N4 | Data-protection compliance | Privacy notice and recorded consent at registration; right of access (JSON export of all personal data); right to erasure (self-service and admin, last admin protected); retention policy applied daily; least-privilege RBAC; audit trail. A formal legal review was not performed | Done (technical controls) | `test_compliance.py` (consent, export, erasure, retention); Settings → Privacy |
| N5 | 99 % uptime | Measured availability against the 99 % target (5-minute periods from every instance's health snapshots, announced maintenance excluded, incidents listed); maintenance windows announced ≥ 24 h ahead with notifications and a reminder; redundant instances with leader failover. **Only measured figures are shown; a few days of development operation are not evidence of long-term 99 %** | Done (measured, not claimed) | `test_compliance.py` (availability, maintenance); System Monitoring → Availability; failover test (0 failed requests) |
| N6 | Automated backups | Scheduled (24 h), retention 7, encrypted, SHA-256 manifest, HDFS copy, verified restore | Done | backup/verify/restore test; 375,056-document backup |
| N7 | Horizontal scaling | Stateless API instances (add a `BalancerMember`), MongoDB-backed leader election for singleton services, WebSocket events relayed between instances, ML tasks and jobs stored in MongoDB; Hadoop/Kafka scale by configuration | Done (2 instances verified on one host) | `infra/apache/`; System Monitoring → Instances; `test_compliance.py` (lease, event bus) |
| N8 | Load balancing | Apache `mod_proxy_balancer` (by requests) with active health checks (`mod_proxy_hcheck`) and WebSocket balancing (`mod_proxy_wstunnel`) | Done | 10 requests → 5 per instance; leader killed: 36/36 requests succeeded, leadership moved in 19 s; event published on api-2 delivered to a socket on api-1 |
| N9 | Environmental data standards | NetCDF/CF coordinates, GeoJSON, GHCN element semantics, WMO-style 1991–2020 normals | Done | — |
| N10 | User documentation, FAQ, tutorials | `USER_GUIDE.md` (with FAQ), walkthrough video, `VIDEO_DEMONSTRATION_SCRIPT.md` | Done | — |
| N11 | Developer documentation | Architecture, data processing, ML, database, API (generated), developer guide | Done | `docs/` |
| N12 | Video | 2 min 24 s captioned walkthrough recorded from the running platform (1440×900, H.264); reproducible with `scripts/record_walkthrough.py`. It has captions but no voice narration | Done | `docs/video/earthscape_walkthrough.mp4` |

## Specified software

| Software | Status |
|---|---|
| Hadoop, HDFS | Done: 3.4.3 single node in WSL, used for storage and all MapReduce jobs |
| MongoDB (Compass and Shell) | Done: 8.2, operational store |
| Jupyter notebook | Done: `notebooks/climate_exploration.ipynb` (cells executed) |
| RStudio | Done (R): `notebooks/climate_analysis.R` executed with R 4.6.2; output in `notebooks/climate_analysis_R_output.txt`, cross-checked against pandas. It opens and runs as is in RStudio; the RStudio IDE itself was not installed |
| Tableau | Partial: extracts and guide; Tableau not installed |
| Impala | Template: DDL in `infra/impala/`; not installed (reported honestly in monitoring) |
| Apache server | Done: Apache HTTP Server 2.4.58 as HTTPS gateway and load balancer (`infra/apache/`), serving the production build |
| Kafka (added) | Done: 3.9.1 KRaft |

## Deliverables

| Deliverable | Location |
|---|---|
| Problem definition | `docs/PROBLEM_DEFINITION.md` |
| Design specifications | `docs/DESIGN_SPECIFICATIONS.md` |
| Diagrams (architecture, context, DFD L1/L2, use case, sequence, activity, ER, ML lifecycle) | `docs/SYSTEM_ARCHITECTURE.md`, `docs/DATABASE_DESIGN.md` |
| Source code | `backend/`, `frontend/`, `infra/`, `scripts/` |
| Test data | `data/samples/` (real subsets in 7 files) + synthetic generator in `backend/tests/conftest.py` |
| Installation instructions | `docs/INSTALLATION_GUIDE.md`, `README.md` |
| ReadMe with assumptions | `ReadMe.docx`, `docs/ASSUMPTIONS.md` |
| Video | `docs/video/earthscape_walkthrough.mp4` |
