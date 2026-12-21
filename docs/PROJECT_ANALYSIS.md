# Project Analysis — EarthScape Climate Agency

_Date of analysis: 2026-12-20_

## 1. Starting point

The project directory (`Earth_Scape/`) was **empty** when work began: there was no existing frontend,
backend, database schema, API or authentication to preserve. The only input was the Aptech eProject
specification *Big Data – EarthScape Climate Agency* (`.docx`), which lists functional requirements
(authentication, ingestion, HDFS storage, MapReduce, real-time processing, ML, visualisation,
alerts, support) and non-functional requirements (performance monitoring, security, 99% uptime
target, backups, horizontal scalability, documentation and video).

## 2. Environment inspection

| Item | Found | Consequence |
|---|---|---|
| OS / hardware | Windows 11 Pro, 8 logical CPUs, 15.9 GB RAM, ~85 GB free disk | Fits the spec's 16 GB profile; services must be resource-limited |
| Python | 3.14.0 (and 3.13) | Backend venv on 3.14; all needed wheels available |
| Node.js | 24.11 / npm 11.6 | Vite + React frontend |
| Java (Windows) | OpenJDK 21 | Not used by Hadoop (Hadoop 3.4 targets Java 8/11) |
| MongoDB | **Server 8.2 installed as a Windows service, running on 127.0.0.1:27017** | Used directly; Compass can connect to the same instance |
| Docker | Not installed | Docker Compose provided as a template for the full profile, not exercised locally |
| WSL2 | Ubuntu 24.04 (Python 3.12, 7 GB RAM allotted, no Java) | Chosen host for Hadoop and Kafka (Linux is their supported platform) |
| Hadoop / Kafka / Impala | Not installed | Hadoop 3.4.3 + Temurin JDK 11 + Kafka 3.9.1 downloaded (with user approval), SHA-512 verified, installed in WSL `~/earthscape-infra` |
| Tableau / RStudio / Jupyter | Not installed | Integration through exports (CSV/Parquet/Excel), an R script and a notebook |

## 3. Real data availability

The rules forbid invented observations, so two public datasets were downloaded (user approved):

* **NOAA NCEI GHCN-Daily** — 11 long-record stations on 6 continents (New York, Los Angeles,
  London Heathrow, Potsdam, Moscow, New Delhi, Beijing, Tokyo, Sydney, Nairobi, São Paulo),
  1970→present, 218,704 station-days of TMAX/TMIN/TAVG/PRCP with real coordinates. Values with a
  NOAA quality flag are dropped (treated as missing).
* **Our World in Data CO2 & greenhouse gas dataset** — country/year CO2, CH4, N2O and CO2 by
  source (coal, oil, gas, cement, flaring, land-use change).

Satellite imagery is **not** downloaded (multi-GB); the platform ingests satellite *metadata and
imagery references* (JSON/GeoJSON scene footprints), as the master prompt allows.

## 4. Key architectural decisions

1. **Backend on Windows, big-data services in WSL.** FastAPI talks to HDFS through the WebHDFS
   REST API (ports 9870/9864 forwarded by WSL2), submits MapReduce jobs through the `hadoop`
   CLI invoked via `wsl.exe` (configurable command prefix, so on Linux it is plain `hadoop`), and
   reaches Kafka at `localhost:9092`.
2. **Hadoop Streaming with Python mapper/reducer scripts** (stdlib only). The same scripts can run
   through a *local streaming runner* (map → sort → reduce in subprocesses) when Hadoop is
   unavailable — such runs are recorded with `engine = "local"` and flagged in the UI, never shown
   as Hadoop runs.
3. **Storage abstraction** with two implementations: `WebHDFSStorage` (real HDFS) and
   `LocalStorage` (explicitly named "local filesystem" in every status/UI field).
4. **Kafka with an explicit fallback.** If the broker is unreachable, the streaming pipeline uses an
   in-process queue and the monitoring page shows *Kafka: unavailable — in-process bus active*.
5. **MongoDB as the serving layer**: application data, metadata, jobs, alerts, models, plus a
   queryable copy of observations for the Data Explorer and map (indexed by station/date).
6. **Impala** cannot be installed on this machine (no Windows/WSL binary distribution; needs Hive
   Metastore/Kudu stack). The project ships Impala `CREATE EXTERNAL TABLE` DDL over the HDFS
   output paths and documents the deployment path; its status is reported as *not installed*.

## 5. Gaps identified versus the specification

Everything had to be built. Risk areas: running Hadoop + Kafka + MongoDB + ML + frontend on 16 GB
(addressed by resource limits and a lightweight profile), Windows ↔ WSL networking (verified:
WebHDFS create/read from Windows works), absence of labelled hazard data (impact model limited to
derived, documented indicators), absence of an SMTP server (password reset e-mails written to a
development outbox, documented).
