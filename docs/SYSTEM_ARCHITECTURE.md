# System Architecture — EarthScape Climate Agency

> Understanding Climate. Predicting Tomorrow.

The diagrams use Mermaid and render on GitHub, in VS Code (Markdown Preview Mermaid Support) and at https://mermaid.live.
Everything shown here was run in the development environment unless it is marked *not deployed*.

## 1. System architecture

```mermaid
flowchart LR
  subgraph Client["Browser (React 19 + Vite + TypeScript)"]
    UI["15 RBAC-guarded pages<br/>TanStack Query · Recharts · Leaflet"]
    WSC["WebSocket client<br/>(auto-reconnect)"]
  end

  subgraph API["FastAPI backend (Windows, Python 3.14)"]
    MW["Middleware: request metrics, rate limits,<br/>security headers, audit"]
    R["Routers: auth · users · datasets · storage · jobs · stream ·<br/>ml · analytics · alerts · reports · support · monitoring · admin"]
    S["Services: ingestion · storage · mapreduce · streaming ·<br/>ml · alerts · reports · backup · monitoring · mailer"]
    WS["WebSocket hub<br/>(stream · jobs · notifications · system)"]
    BG["Background loops: metrics snapshots,<br/>scheduled backups, stream flush"]
  end

  subgraph Data["Operational store"]
    M[("MongoDB 8.2<br/>users, datasets, observations,<br/>results, models, alerts, audit …")]
  end

  subgraph WSL["WSL 2 Ubuntu — big-data services"]
    NN["HDFS NameNode :9870<br/>(WebHDFS)"]
    DN["HDFS DataNode"]
    RM["YARN ResourceManager :8088"]
    NM["YARN NodeManager<br/>Hadoop Streaming (Python mappers/reducers)"]
    K["Kafka 3.9.1 (KRaft) :9092<br/>topic earthscape.sensors.raw"]
  end

  IMP["Impala (DDL provided,<br/>not deployed)"]:::off
  TAB["Tableau Desktop<br/>(CSV/Parquet/Excel exports)"]:::ext

  UI -- "HTTPS JSON /api/*<br/>Bearer JWT" --> MW --> R --> S
  WSC <-- "/ws?token=" --> WS
  S --> M
  S -- "WebHDFS REST" --> NN
  NN --- DN
  S -- "hadoop jar (wsl … bash -lc)" --> RM --> NM
  NM -- "read raw / write processed" --> DN
  S -- "aiokafka producer/consumer" --> K
  S --> WS
  BG --> S
  NN -.-> IMP
  R -- "exports" --> TAB

  classDef off stroke-dasharray: 5 5,color:#888
  classDef ext fill:#16363D,color:#EAF4EF
```

**Deployment profiles** (see `INSTALLATION_GUIDE.md`):

| Profile | Runs | RAM (approx.) | Storage | MapReduce engine | Streaming transport |
|---|---|---|---|---|---|
| Lightweight | MongoDB, backend, frontend | ~1.5 GB | `LocalStorage` (`backend/var/storage`) | local streaming runner, labelled *not distributed* | in-process bus |
| Full (verified) | + HDFS, YARN, Kafka in WSL | ~6 GB (YARN capped at 3 GB, Hadoop daemons 768 MB heap, Kafka 512 MB heap) | HDFS via WebHDFS | Hadoop Streaming on YARN | Kafka |

The UI always shows which engine and storage produced a result (`EngineBadge`, `SourceNote`), so the two profiles can't be confused.

## 2. Context diagram (DFD level 0)

```mermaid
flowchart LR
  A(["Administrator"]) -- "datasets, job runs, model training, users, settings, backups" --> P(("EarthScape<br/>Climate Intelligence<br/>Platform"))
  P -- "health, audit, job status, alerts" --> A
  N(["Climate Analyst"]) -- "queries, forecasts, report requests, tickets, personal alert rules" --> P
  P -- "dashboards, maps, predictions, reports, notifications" --> N
  SRC[/"Public data sources<br/>NOAA GHCN-Daily · OWID CO₂"/] -- "CSV files (downloaded)" --> P
  SEN[/"Sensors / simulator<br/>(simulated events labelled)"/] -- "JSON events via Kafka" --> P
  P -- "CSV / Parquet / Excel extracts" --> T[/"Tableau / R / notebooks"/]
  P -- "password-reset email (.eml outbox in dev)" --> E[/"Mail"/]
```

## 3. Level 1 data-flow diagram

```mermaid
flowchart TB
  U(["Users"]) --> P1["1.0 Authenticate &<br/>authorise"]
  P1 <--> D1[("D1 users · refresh_tokens ·<br/>login_history · audit_logs")]

  U -- "file upload" --> P2["2.0 Ingest & validate"]
  P2 --> D2[("D2 HDFS /earthscape/raw")]
  P2 --> D3[("D3 datasets · observations · stations")]

  D2 --> P3["3.0 MapReduce processing<br/>(YARN)"]
  P3 --> D4[("D4 HDFS /earthscape/processed ·<br/>/analytics")]
  P3 --> D5[("D5 jobs · analytics_results")]

  K[/"Kafka topic"/] --> P4["4.0 Stream processing"]
  P4 --> D6[("D6 stream_events · sensors")]
  P4 -- "60 s batches" --> D2

  D3 --> P5["5.0 Machine learning"]
  D5 --> P5
  P5 --> D7[("D7 ml_models · predictions ·<br/>anomalies; HDFS /models")]

  P4 --> P6["6.0 Alerting"]
  P5 --> P6
  P3 -- "job failure" --> P6
  P6 --> D8[("D8 alert_rules · alerts ·<br/>notifications")]

  D3 & D5 & D7 --> P7["7.0 Analytics, reports<br/>& exports"]
  P7 --> D9[("D9 reports; HDFS /reports")]
  P7 --> U
  P6 -- "WebSocket" --> U
```

## 4. Level 2 DFD — 2.0 Ingest & validate

```mermaid
flowchart LR
  F[/"Uploaded file"/] --> A["2.1 Stream to staging<br/>(size limit, SHA-256)"]
  A --> B["2.2 Detect format<br/>(extension + magic bytes)"]
  B --> C["2.3 Parse<br/>CSV · JSON · GeoJSON · Excel ·<br/>Parquet · NetCDF3/4"]
  C --> D["2.4 Profile<br/>types, nulls, duplicates, invalid<br/>coordinates/timestamps, outliers,<br/>quality score"]
  D --> E{{"2.5 Analyst/admin reviews<br/>preview + column mapping"}}
  E -- commit --> G["2.6 Normalise<br/>(units, TAVG from TMAX/TMIN,<br/>dedupe, drop invalid rows)"]
  G --> H["2.7 Store original + partitions<br/>raw/&lt;cat&gt;/source=/region=/year=/"]
  H --> I["2.8 Verify checksum<br/>(re-read from HDFS)"]
  G --> J["2.9 Load observations &<br/>station registry (real coords only)"]
  I & J --> K[("datasets: status ready,<br/>ingestion log")]
```

## 5. Use cases

```mermaid
flowchart LR
  AN(["Analyst"])
  AD(["Administrator"])
  subgraph EarthScape
    UC1(["Sign in / reset password"])
    UC2(["Explore & compare data"])
    UC3(["View maps & dashboards"])
    UC4(["Generate forecasts from active models"])
    UC5(["Review anomalies"])
    UC6(["Generate reports & Tableau exports"])
    UC7(["Personal alert rules"])
    UC8(["Raise support tickets"])
    UC9(["Upload & validate datasets"])
    UC10(["Run MapReduce jobs"])
    UC11(["Train / activate models"])
    UC12(["Run simulator, ingest sensor events"])
    UC13(["Manage users & roles"])
    UC14(["Global alert rules"])
    UC15(["Monitor system, audit log"])
    UC16(["Settings, backup & restore"])
  end
  AN --- UC1 & UC2 & UC3 & UC4 & UC5 & UC6 & UC7 & UC8
  AD --- UC1 & UC2 & UC3 & UC4 & UC5 & UC6 & UC7 & UC8
  AD --- UC9 & UC10 & UC11 & UC12 & UC13 & UC14 & UC15 & UC16
```

The backend enforces the permission behind each use case (see `API_DOCUMENTATION.md`). The UI hides what a role cannot use, but that is cosmetic only: the backend still returns 403.

## 6. Authentication workflow

```mermaid
sequenceDiagram
  autonumber
  participant B as Browser
  participant A as FastAPI /api/auth
  participant DB as MongoDB
  B->>A: POST /login {email, password}
  A->>DB: find user, check lockout (5 failures → 15 min)
  A->>A: bcrypt verify (SHA-256 pre-hash, 12 rounds)
  alt invalid
    A->>DB: failed_logins++, login_history (failure)
    A-->>B: 401 "Invalid email or password" (generic)
  else valid
    A->>DB: store SHA-256(refresh token), session id, expiry, plus login_history
    A-->>B: 200 {access_token (JWT, 15 min), user} + Set-Cookie es_refresh (httpOnly, SameSite=Lax, path=/api/auth)
  end
  Note over B: access token kept in memory only
  B->>A: GET /api/... Authorization: Bearer
  A-->>B: 401 when expired
  B->>A: POST /refresh (cookie)
  A->>DB: rotate: revoke old, issue new in the same session
  alt old token replayed
    A->>DB: revoke every token of the session (theft detection)
    A-->>B: 401
  else ok
    A-->>B: new access token + new cookie
  end
```

## 7. Data ingestion activity

```mermaid
flowchart TD
  s([Start]) --> up[Admin uploads file in Upload wizard]
  up --> chk{Supported type and<br/>content matches extension?}
  chk -- no --> rej[400/422 with reason] --> e([End])
  chk -- yes --> prof[Profile + suggested column mapping]
  prof --> rev{Mapping acceptable?}
  rev -- edit --> prof
  rev -- commit --> bg[Background task: normalise → HDFS partitions → checksum → observations]
  bg --> ok{Succeeded?}
  ok -- yes --> ready[status = ready<br/>progress shown by polling]
  ok -- no --> fail[status = failed<br/>+ system alert 'Ingestion failed']
  ready --> e
  fail --> e
```

## 8. Hadoop processing workflow

```mermaid
sequenceDiagram
  autonumber
  participant UI as Big Data Processing page
  participant API as jobs router / mapreduce service
  participant Y as YARN (WSL)
  participant H as HDFS
  participant DB as MongoDB
  UI->>API: POST /api/jobs {job_type, dataset_ids, engine}
  API->>API: resolve engine (hadoop needs HDFS + YARN reachable, auto falls back to local and says so)
  API->>DB: job queued
  API->>Y: wsl … hadoop jar hadoop-streaming.jar -files es_mr.py,mapper,reducer<br/>-inputformat CombineTextInputFormat -input raw/... -output processed/...
  Y->>H: read partitions, run Python mappers/reducers
  loop every ~2 s
    API->>API: parse "map x% reduce y%", application id, counters
    API-->>UI: WebSocket job_progress / job_status
  end
  Y->>H: part-00000 … + _SUCCESS
  API->>H: read output
  API->>DB: analytics_results (record_type, key, values), job succeeded + counters
  API-->>UI: job_status succeeded → dashboards refresh
  Note over API,Y: On shutdown running jobs are cancelled. On startup orphaned YARN apps are killed and their jobs marked failed.
```

## 9. Real-time streaming

```mermaid
flowchart LR
  SIM["Simulator<br/>(SIM-&lt;station&gt; sensors,<br/>simulated = true)"] --> P["aiokafka producer"]
  EXT["POST /api/stream/events<br/>(simulated = false)"] --> P
  P --> T[["Kafka earthscape.sensors.raw<br/>3 partitions"]]
  T --> C["consumer: validate ranges &<br/>coordinates"]
  C -- invalid --> X["rejected counter"]
  C --> M[("stream_events (TTL 7 d), sensors")]
  C --> AL["alert engine<br/>(threshold rules, dedupe, cooldown)"]
  C --> WS["WebSocket 'stream' channel"]
  C --> BUF["buffer"] -- "every 60 s" --> HD[("HDFS raw/sensors/simulated|live/<br/>date=YYYY-MM-DD/*.jsonl")]
```

If Kafka is unreachable the service reports `transport: in-process` and the UI shows it. The fallback is never hidden.

## 10. Machine-learning lifecycle

```mermaid
flowchart LR
  D[("observations<br/>(simulated excluded)")] --> F["Feature building<br/>monthly means, lags 1/12,<br/>rolling 12, seasonality"]
  F --> SPL["Time-ordered split<br/>(last 36 months hold-out)"]
  SPL --> TR["Train candidates<br/>seasonal linear · ridge AR ·<br/>random forest · gradient boosting"]
  TR --> EV["Evaluate: one-step and recursive<br/>multi-step RMSE/MAE/R²<br/>vs seasonal-naive baseline"]
  EV --> SEL["Select lowest recursive RMSE"]
  SEL --> REF["Refit on all data"]
  REF --> REG[("ml_models vN (active);<br/>previous → archived;<br/>artifact in HDFS /earthscape/models")]
  REG --> PR["Predict: recursive forecast<br/>± 1.96 × hold-out RMSE"]
  PR --> PD[("predictions")]
  REG -. "admin re-activates older version" .-> REG
```

## 11. HDFS layout (live)

```
/earthscape
├── raw/
│   ├── weather/original/<dataset_id>/<file>                     original upload, checksum-verified
│   ├── weather/source=<slug>/region=<region>/year=<yyyy>/part-<dataset_id>.csv
│   ├── emissions/source=<slug>/data-<dataset_id>.csv
│   └── sensors/simulated|live/date=<yyyy-mm-dd>/events-<ts>.jsonl
├── processed/temperature|precipitation|emissions/<job_type>-<job_id>/part-NNNNN
├── analytics/trends|quality/<job_type>-<job_id>/part-NNNNN
├── models/<model_type>/<scope>/v<N>.joblib
├── predictions/  reports/  backups/<backup-name>/  jobs/
```
