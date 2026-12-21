# Database Design — EarthScape Climate Agency

EarthScape keeps operational and query data in **MongoDB 8.2**, database `earthscape`. Bulk raw and processed files live in **HDFS** (see `SYSTEM_ARCHITECTURE.md` §11).

`backend/app/core/db.py` creates the schema at startup with `ensure_schema()`:
- `$jsonSchema` validators (validation level *moderate*) on users, datasets, alerts, tickets and jobs.
- The indexes listed below.
- TTL indexes, which expire refresh/reset tokens, stream events (7 days) and metrics snapshots (7 days).

Document counts are from the development database on 2026-12-21.

## Entity relationships

```mermaid
erDiagram
  USERS ||--o{ REFRESH_TOKENS : "has sessions"
  USERS ||--o{ LOGIN_HISTORY : "signs in"
  USERS ||--o{ AUDIT_LOGS : "performs"
  USERS ||--o{ DATASETS : "uploads"
  USERS ||--o{ TICKETS : "raises"
  USERS ||--o{ NOTIFICATIONS : "receives"
  USERS ||--o{ ALERT_RULES : "owns (personal)"
  DATASETS ||--o{ OBSERVATIONS : "normalised rows"
  DATASETS }o--o{ STATIONS : "covers"
  DATASETS ||--o{ JOBS : "input to"
  JOBS ||--o{ ANALYTICS_RESULTS : "produces"
  ML_MODELS ||--o{ PREDICTIONS : "generates"
  ML_MODELS ||--o{ ANOMALIES : "detects (run_id)"
  ALERT_RULES ||--o{ ALERTS : "triggers"
  ALERTS ||--o{ NOTIFICATIONS : "fan-out"
  SENSORS ||--o{ STREAM_EVENTS : "emits"
  USERS ||--o{ REPORTS : "generates"
```

## Collections

| Collection | Docs | Purpose | Key fields | Indexes |
|---|---:|---|---|---|
| `users` | 2 | Accounts | email (unique), full_name, role `ADMIN`/`ANALYST`, password_hash (bcrypt), is_active, failed_logins, locked_until, preferences{theme, notifications} | email unique, role |
| `refresh_tokens` | 67 | Rotating refresh tokens (hash only) | token_hash, user_id, session_id, revoked, expires_at, remember, ip, user_agent | token_hash unique, expires_at TTL, user_id |
| `password_resets` | 0 | One-time reset tokens (hash only) | token_hash, user_id, expires_at, used | token_hash unique, TTL |
| `login_history` | 45 | Sign-in attempts | email, user_id, at, ip, user_agent, success, reason | (user_id, at↓) |
| `audit_logs` | 50 | Every mutating request | at, user_id, user_email, method, path, route, status, ip | at↓, user_id |
| `datasets` | 2 | Dataset catalogue + ingestion log | name, category, source, file_format, file_size, checksum_sha256, status, record_count, quality_score, profile, column_mapping, ingestion{stage, progress, log[], error}, storage{original_path, normalized_parts[]}, is_simulated | text(name, description, source), created_at↓, (category, status) |
| `observations` | 218,704 | Normalised station-day rows (query store) | station_id, date, latitude, longitude, region, country, tavg_c, tmax_c, tmin_c, prcp_mm, dataset_id, simulated | (station_id, date), dataset_id, date, (region, date) |
| `stations` | 11 | Station registry, coordinates from source data only | station_id unique, station_name, country, region, latitude, longitude, elevation_m, first_date, last_date, observation_count, dataset_ids | station_id unique |
| `jobs` | 21 | MapReduce job runs | job_type, status, engine `hadoop`/`local`, engine_reason, input_paths, output_path, hadoop_job_id, tracking_url, progress, counters, logs[], duration_seconds, error | created_at↓, (job_type, status) |
| `analytics_results` | 154,420 | Parsed reducer output | job_id, job_type, engine, record_type, key, values{} | (job_id, record_type), (job_type, record_type, key) |
| `stream_events` | 3,322 | Recent sensor events | sensor_id, station_id, observed_at, received_at, transport, simulated, tavg_c, humidity_pct, prcp_mm, wind_ms, pressure_hpa, quality_flags | received_at TTL 7 d, (sensor_id, observed_at↓) |
| `sensors` | 11 | Sensor registry and last values | sensor_id unique, simulated, latitude, longitude, last_seen_at, last_values, event_count | sensor_id unique |
| `ml_models` | 14 | Versioned model registry | model_type `trend`/`anomaly`/`correlation`/`impact`, scope, version, status `active`/`archived`, algorithm, features, metrics, candidates, baseline, validation, interval, limitations, artifact_path | (model_type, version↓) |
| `predictions` | 11 | Stored forecasts | model_id, model_version, scope, horizon, forecast[{date, predicted_c, lower_c, upper_c}], history[], storage_path | model_id, created_at↓ |
| `anomalies` | 1,746 | Detected anomalies | station_id, date, metric, method `zscore`/`isolation_forest`/`percentile`, value, expected, zscore, severity, explanation, status `new`/`investigating`/`confirmed`/`dismissed`, review note, run_id | (station_id, date↓), severity, run_id, (station_id, date, metric) unique |
| `alert_rules` | 7 | Threshold and event rules | name, metric, operator `gt`/`lt`/`gte`/`lte`/`outside`, threshold, threshold_high, station_id, region, severity, cooldown_minutes, scope `global`/`personal`, owner_id, enabled | enabled |
| `alerts` | 10 | Alert instances | number, title, category, severity, status `open`/`acknowledged`/`resolved`, dedupe_key, occurrences, last_seen_at, trigger_value, threshold, rule_id, simulated, admin_only | (dedupe_key, status), created_at↓ |
| `notifications` | 15 | Per-user in-app notifications | user_id, alert_id, title, message, severity, read | (user_id, read, created_at↓) |
| `reports` | 5 | Generated reports | title, report_type, format, parameters, summary, sources[], size_bytes, storage_path | created_at↓, created_by |
| `tickets` | 0 | Support tickets | number unique, subject, category, priority, status, created_by, assigned_to, messages[{author, body, internal}] | number unique, created_by, status |
| `metrics_snapshots` | 70 | 60-second performance samples | at, requests, failed_requests, avg_ms, p95_ms, cpu_percent, memory_percent, disk_percent, stream_events_per_minute | at TTL 7 d |
| `system_events` | 7 | Captured warnings/errors | at, level, logger, message, exception | at↓, level |
| `backups` | 2 | Backup catalogue | name, path, storage_copy, bytes, documents, collections, encrypted, trigger, status | created_at↓ |
| `settings` | — | Editable system settings | section documents | — |
| `counters` | 1 | Sequences for alert/ticket numbers | value | — |

## Design decisions

- **Two stores, each used for what it does best.** HDFS holds immutable raw files, partitioned for MapReduce and Impala. MongoDB holds the indexed query store for interactive dashboards: observations, parsed results, and the model registry.
- **Provenance on every derived record.** `analytics_results` carries `job_id` and `engine`. Reports list their `sources`. Anomalies carry `run_id` and `method`. The UI uses these for the "Hadoop · YARN" and "Local runner · not distributed" labels.
- **Simulated data is a flag, not a guess.** `simulated` lives on observations, stations, sensors, stream events and alerts. Analytics and ML queries filter on `simulated: false`, and HDFS keeps simulated stream batches under `raw/sensors/simulated/`.
- **Secrets are never stored in plain text.** Passwords are bcrypt hashes. Refresh and reset tokens are stored as SHA-256 hashes, so a database leak does not expose live sessions.
- **Bounded growth.** TTL indexes expire high-volume operational data, and backups keep the last `BACKUP_RETENTION` copies.
