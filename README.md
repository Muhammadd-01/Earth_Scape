# EarthScape Climate Agency

**Understanding Climate. Predicting Tomorrow.**

A climate intelligence platform built on real big-data infrastructure:
- Data stored in an **HDFS** data lake.
- Batch processing as **Hadoop MapReduce** jobs on **YARN**.
- Sensor streams through **Kafka**.
- Serving from **MongoDB** and a **FastAPI** backend.
- A **React** application for administrators and analysts, with **scikit-learn** models for forecasts, anomalies, correlations and impact indicators.

![Overview](docs/screenshots/01-overview.jpg)

## Features

- **15 role-guarded sections.**
  - Intelligence: Overview, Climate Monitoring, Data Explorer, Geospatial Analytics.
  - Data platform: Data Ingestion, Big Data Processing.
  - Analytics: Machine Learning, Predictions, Anomaly Detection.
  - Operations: Alerts & Notifications, Reports, Support Center.
  - Administration: System Monitoring, User Management, Settings.
- **Ingestion** of CSV, JSON, GeoJSON, Excel, Parquet and NetCDF (3 and 4), with profiling, column mapping, partitioned HDFS storage and checksum verification.
- **Five MapReduce jobs**: temperature, precipitation, climate trends, data quality and greenhouse gases. All five were verified on YARN.
- **Real-time** Kafka streaming to WebSockets, with alerting (de-duplication, cooldown) and HDFS batching. Simulated sensors are always labelled.
- **ML**: per-station forecasts with 95 % intervals and baselines, 3-method anomaly detection, correlation analysis, and an impact indicator. All models are versioned.
- **Reports** in PDF, Excel, CSV, JSON and Parquet, plus Tableau-ready exports and Impala DDL.
- **Security**: JWT with a rotating refresh cookie, RBAC on every route, audit log, lockout, encrypted backups with verified restore.

## Quick start (lightweight profile: MongoDB only)

Requires Python 3.12+, Node 22+ and MongoDB running on `127.0.0.1:27017`.

```powershell
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
Copy-Item .env.example .env        # set JWT_SECRET; for lightweight set STORAGE_BACKEND=local, MAPREDUCE_ENGINE=local, KAFKA_ENABLED=false
.venv\Scripts\python -m scripts.seed
.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

```powershell
cd frontend
npm ci
npm run dev                         # http://localhost:5173
```

Sign in with the development accounts listed in `backend/.env.example`. Then upload a file from `data/samples/`, or fetch the full real datasets:

```powershell
python scripts\fetch_climate_data.py
cd backend; .venv\Scripts\python -m scripts.load_demo_data; .venv\Scripts\python -m scripts.load_demo_data --jobs --ml
```

For the **full profile** (Hadoop 3.4.3 + Kafka 3.9.1 in WSL 2), see [docs/INSTALLATION_GUIDE.md](docs/INSTALLATION_GUIDE.md).

**Production-style run** (Apache HTTPS gateway + two load-balanced backend instances, `https://localhost:8443`): build the frontend, then run `infra\apache\start-gateway.ps1`. See [Deployment guide §6](docs/DEPLOYMENT_GUIDE.md).

**Walkthrough video**: [docs/video/earthscape_walkthrough.mp4](docs/video/earthscape_walkthrough.mp4), recorded from the running platform with `backend\scripts\record_walkthrough.py`.

## Tests

```powershell
cd backend; .venv\Scripts\python -m pytest -q      # 94 tests, isolated throw-away database
cd frontend; npm test; npm run build               # 17 tests + type-check and production build
```

## Repository

| Path | Content |
|---|---|
| `backend/` | FastAPI app (`app/`), MapReduce jobs (`mapreduce/jobs/`), scripts, tests |
| `frontend/` | React + Vite + TypeScript application |
| `infra/` | Hadoop and Kafka config, WSL start/stop scripts, Apache HTTPS gateway and load balancer, Impala DDL, Docker Compose template |
| `data/samples/` | Small real samples (NOAA GHCN-Daily, OWID) in every supported format |
| `notebooks/` | Jupyter notebook and R script |
| `scripts/` | Data download, API-doc generation, route-permission listing |
| `docs/` | Project report and the full documentation set (below) |

## Documentation

- **Report and design**: [Project report](docs/PROJECT_REPORT.md), [Problem definition](docs/PROBLEM_DEFINITION.md), [Design specifications](docs/DESIGN_SPECIFICATIONS.md), [System architecture](docs/SYSTEM_ARCHITECTURE.md) (all diagrams), [Database design](docs/DATABASE_DESIGN.md).
- **Technical reference**: [API](docs/API_DOCUMENTATION.md), [Data processing](docs/DATA_PROCESSING_WORKFLOW.md), [Machine learning](docs/MACHINE_LEARNING_DOCUMENTATION.md), [Testing report](docs/TESTING_REPORT.md).
- **Guides**: [User guide](docs/USER_GUIDE.md), [Developer guide](docs/DEVELOPER_GUIDE.md), [Installation](docs/INSTALLATION_GUIDE.md), [Deployment](docs/DEPLOYMENT_GUIDE.md), [Security](docs/SECURITY_DOCUMENTATION.md), [Tableau](docs/TABLEAU_GUIDE.md).
- **Project management**: [Assumptions](docs/ASSUMPTIONS.md), [Video script](docs/VIDEO_DEMONSTRATION_SCRIPT.md), [Requirements matrix](docs/REQUIREMENTS_MATRIX.md), [Roadmap](docs/IMPLEMENTATION_ROADMAP.md).

## Data sources and honesty

- Weather observations: **NOAA NCEI GHCN-Daily** (public domain).
- Emissions: **Our World in Data** CO₂ dataset (CC BY 4.0).
- The sensor stream is **simulated and labelled as such** everywhere.
- Coordinates come only from the source data.
- Impala, Tableau, R and Docker were not available in the development environment. Their artifacts are provided and marked as untested. See [Assumptions](docs/ASSUMPTIONS.md).
