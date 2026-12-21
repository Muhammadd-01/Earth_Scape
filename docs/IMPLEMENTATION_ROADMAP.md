# Implementation Roadmap — EarthScape Climate Agency

## Delivered (2026-12-20 → 2026-12-21)

Built in the order set by the development prompt (Phase 19). Each step ended with running the app and checking it.

| Step | Work | Outcome |
|---|---|---|
| 1 | Inspect environment and specification | `PROJECT_ANALYSIS.md`; empty project, MongoDB present, WSL available |
| 2 | Architecture and database design | `SYSTEM_ARCHITECTURE.md`, `DATABASE_DESIGN.md` |
| 3 | Frontend design system | Exact palette, dark/light themes, UI primitives, layout |
| 4 | Backend and MongoDB | FastAPI app, validators, indexes, middleware |
| 5 | Authentication and authorisation | JWT + rotating refresh, RBAC (29 permissions) |
| 6 | Ingestion and validation | 6 formats, profiling, mapping, normalisation |
| 7 | HDFS | Hadoop 3.4.3 in WSL; WebHDFS storage layer |
| 8 | MapReduce | 5 Hadoop Streaming jobs, verified on YARN |
| 9 | Kafka streaming | 3.9.1 KRaft; simulator, consumer, WebSocket, HDFS batches |
| 10 | Machine learning | Trend, anomaly, correlation, impact; model registry |
| 11 | Dashboards and maps | 15 pages, Recharts, Leaflet |
| 12 | Alerts and notifications | Rules, de-duplication, cooldown, WebSocket |
| 13 | Reports and exports | PDF/Excel/CSV/JSON/Parquet; Tableau views |
| 14 | Support and administration | Tickets, user management, settings |
| 15 | Monitoring and security | Metrics, health, audit, backups |
| 16 | Integration testing | 69 backend + 15 frontend tests; end-to-end checks on the real cluster |
| 17 | Documentation and deliverables | `docs/`, samples, ZIP |

## Next steps (recommended)

| Priority | Item | Why |
|---|---|---|
| High | Record the demonstration video (`VIDEO_DEMONSTRATION_SCRIPT.md`) | Required deliverable; needs a person to narrate |
| High | Deploy Impala and connect Tableau live | Specification software; DDL is ready |
| High | TLS, MongoDB authentication, Kerberos/SASL for a shared deployment | `SECURITY_DOCUMENTATION.md` §7 |
| Medium | Scheduled model retraining (for example monthly, after the Climate Trend job) | Automates "regularly update and refine models" |
| Medium | Move background loops to a worker process and use a shared rate-limit store | Enables several API replicas behind a load balancer |
| Medium | Multi-node Hadoop (3+ DataNodes, replication 3) | Demonstrates horizontal scaling and fault tolerance |
| Medium | Ingest more stations (GHCN has 100,000+) | Stronger regional statistics; the platform scales via HDFS/YARN |
| Low | GeoTIFF / satellite imagery ingestion (rasterio) | Extends satellite support beyond gridded NetCDF |
| Low | MFA for administrators | Defence in depth |
| Low | Labelled hazard data (for example EM-DAT) for a genuine impact model | Replaces the temperature-derived indicator |
