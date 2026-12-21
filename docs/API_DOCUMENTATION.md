# API Documentation — EarthScape Climate Agency

Generated from the running application's OpenAPI schema (`GET /openapi.json`; interactive docs at `/docs`).
Permissions come from the `require(...)` dependency on each route; the backend enforces them on every request.
`public` = no token needed; `authenticated` = any signed-in user (object-level checks may apply, e.g. analysts only see their own tickets).

Authentication: `Authorization: Bearer <access token>` (15 min) obtained from `POST /api/auth/login`; the refresh token is an httpOnly cookie (`es_refresh`, path `/api/auth`) rotated on every `POST /api/auth/refresh`.
Errors are JSON `{"detail": "message", "errors"?: [{field, message}]}` with 400/401/403/404/409/413/422/423/429/5xx status codes.

WebSocket: `GET /ws?token=<access token>` — channels `stream` (sensor events, ANALYST+), `jobs` (job_status/job_progress), `notifications` (alert, notification), `system`.

## admin

| Method | Path | Permission | Description |
|---|---|---|---|
| GET | `/api/admin/audit` | audit:read | Audit |
| GET | `/api/admin/backups` | backups:manage | Backups |
| POST | `/api/admin/backups` | backups:manage | Create Backup |
| POST | `/api/admin/backups/{backup_id}/restore` | backups:manage | Restore Backup |
| POST | `/api/admin/backups/{backup_id}/verify` | backups:manage | Verify Backup |
| GET | `/api/admin/overview` | users:manage | Admin Overview |
| GET | `/api/admin/permissions` | authenticated | Permissions |
| GET | `/api/admin/settings` | settings:manage | Read Settings |
| PUT | `/api/admin/settings` | settings:manage | Write Settings |

## alerts

| Method | Path | Permission | Description |
|---|---|---|---|
| GET | `/api/alerts` | alerts:read | List Alerts |
| GET | `/api/alerts/rules` | alerts:read | List Rules |
| POST | `/api/alerts/rules` | alerts:personal | Create Rule |
| DELETE | `/api/alerts/rules/{rule_id}` | alerts:personal | Delete Rule |
| PUT | `/api/alerts/rules/{rule_id}` | alerts:personal | Update Rule |
| POST | `/api/alerts/rules/{rule_id}/test` | alerts:personal | Evaluate the rule against the latest real observation of its station (dry run, no alert). |
| POST | `/api/alerts/{alert_id}/action` | alerts:read | Alert Action |

## analytics

| Method | Path | Permission | Description |
|---|---|---|---|
| GET | `/api/analytics/emissions` | data:explore | Emissions |
| GET | `/api/analytics/explore` | data:explore | Explore |
| GET | `/api/analytics/explore/summary` | data:explore | Explore Summary |
| GET | `/api/analytics/exports/tableau` | data:export | Tableau Views |
| GET | `/api/analytics/exports/tableau/{view}` | data:export | Tableau Export |
| GET | `/api/analytics/geo` | data:explore | Geo |
| GET | `/api/analytics/ingestion-activity` | data:explore | Ingestion Activity |
| GET | `/api/analytics/monthly-heatmap` | data:explore | Monthly Heatmap |
| GET | `/api/analytics/overview` | data:explore | Overview |
| GET | `/api/analytics/precipitation` | data:explore | Precipitation |
| GET | `/api/analytics/quality` | data:explore | Quality |
| GET | `/api/analytics/regional` | data:explore | Regional |
| GET | `/api/analytics/search` | authenticated | Search |
| GET | `/api/analytics/temperature-trend` | data:explore | Annual mean and anomaly by station (Climate Trend job) + mean anomaly across stations. |

## auth

| Method | Path | Permission | Description |
|---|---|---|---|
| POST | `/api/auth/change-password` | authenticated | Change Password |
| POST | `/api/auth/forgot-password` | public | Forgot Password |
| POST | `/api/auth/login` | public | Login |
| GET | `/api/auth/login-history` | authenticated | Login History |
| POST | `/api/auth/logout` | public | Logout |
| GET | `/api/auth/me` | authenticated | Me |
| PATCH | `/api/auth/me` | authenticated | Update Me |
| POST | `/api/auth/me/erase` | authenticated | Right to erasure: anonymise the account and delete personal records. Irreversible. |
| GET | `/api/auth/me/export` | authenticated | Right of access / portability: every record held about the signed-in user, as a JSON download. |
| POST | `/api/auth/refresh` | public | Refresh |
| POST | `/api/auth/register` | public | Register |
| POST | `/api/auth/reset-password` | public | Reset Password |
| GET | `/api/auth/sessions` | authenticated | Sessions |

## compliance

| Method | Path | Permission | Description |
|---|---|---|---|
| GET | `/api/admin/retention` | settings:manage | Retention Runs |
| POST | `/api/admin/retention/run` | settings:manage | Retention Run |
| GET | `/api/maintenance` | public | Public: upcoming and active windows (shown as a banner, including on the sign-in page). |
| POST | `/api/maintenance` | settings:manage | Schedule Maintenance |
| DELETE | `/api/maintenance/{window_id}` | settings:manage | Cancel Maintenance |
| GET | `/api/monitoring/availability` | monitoring:read | Measured availability of the API service from the 60-second health snapshots every live instance writes. |
| GET | `/api/monitoring/instances` | monitoring:read | Backend instances behind the load balancer, with the current leader (singleton services). |
| GET | `/api/privacy` | public | Public privacy notice (shown on the registration page). |
| POST | `/api/users/{user_id}/erase` | users:manage | Admin Erase |

## datasets

| Method | Path | Permission | Description |
|---|---|---|---|
| GET | `/api/datasets` | datasets:read | List Datasets |
| POST | `/api/datasets/upload` | datasets:manage | Upload |
| DELETE | `/api/datasets/{dataset_id}` | datasets:manage | Delete Dataset |
| GET | `/api/datasets/{dataset_id}` | datasets:read | Get Dataset |
| POST | `/api/datasets/{dataset_id}/commit` | datasets:manage | Commit |
| GET | `/api/datasets/{dataset_id}/export` | data:export | Normalised dataset export (Tableau-ready CSV/Parquet/Excel). |
| GET | `/api/datasets/{dataset_id}/preview` | datasets:read | Preview |
| POST | `/api/datasets/{dataset_id}/verify` | datasets:manage | Verify Integrity |

## health

| Method | Path | Permission | Description |
|---|---|---|---|
| GET | `/api/health` | public | Public liveness/readiness probe for load balancers. |

## machine-learning

| Method | Path | Permission | Description |
|---|---|---|---|
| GET | `/api/ml/anomalies` | anomalies:read | Anomalies |
| POST | `/api/ml/anomalies/run` | ml:manage | Run Anomalies |
| GET | `/api/ml/anomalies/summary` | anomalies:read | Anomaly Summary |
| PATCH | `/api/ml/anomalies/{anomaly_id}` | anomalies:investigate | Update Anomaly |
| POST | `/api/ml/correlation/run` | analytics:run | Run Correlation |
| GET | `/api/ml/latest/{model_type}` | ml:read | Latest |
| GET | `/api/ml/models` | ml:read | Models |
| GET | `/api/ml/models/{model_id}` | ml:read | Model |
| POST | `/api/ml/models/{model_id}/activate` | ml:manage | Activate |
| POST | `/api/ml/predict` | predictions:run | Predict |
| GET | `/api/ml/predictions` | ml:read | Predictions |
| GET | `/api/ml/predictions/{prediction_id}` | ml:read | Prediction |
| GET | `/api/ml/schedule` | ml:read | Scheduled refresh configuration and the latest champion/challenger decisions. |
| POST | `/api/ml/schedule/run` | ml:manage | Run the scheduled refresh now (normally hourly on the leader instance). |
| GET | `/api/ml/tasks` | ml:read | Tasks |
| POST | `/api/ml/train/impact` | ml:manage | Train Impact |
| POST | `/api/ml/train/trend` | ml:manage | Train Trend |

## monitoring

| Method | Path | Permission | Description |
|---|---|---|---|
| GET | `/api/monitoring/events` | monitoring:read | Events |
| GET | `/api/monitoring/health` | monitoring:read | Health |
| GET | `/api/monitoring/history` | monitoring:read | History |
| GET | `/api/monitoring/jobs` | monitoring:read | Job History |
| GET | `/api/monitoring/metrics` | monitoring:read | Metrics Now |

## notifications

| Method | Path | Permission | Description |
|---|---|---|---|
| GET | `/api/notifications` | authenticated | Notifications |
| POST | `/api/notifications/read-all` | authenticated | Mark All |
| POST | `/api/notifications/{notification_id}/read` | authenticated | Mark Read |

## processing

| Method | Path | Permission | Description |
|---|---|---|---|
| GET | `/api/jobs` | jobs:read | List Jobs |
| POST | `/api/jobs` | jobs:execute | Start |
| GET | `/api/jobs/cluster` | jobs:read | Cluster |
| GET | `/api/jobs/definitions` | jobs:read | Definitions |
| GET | `/api/jobs/{job_id}` | jobs:read | Get Job |
| POST | `/api/jobs/{job_id}/cancel` | jobs:execute | Cancel |
| GET | `/api/jobs/{job_id}/results` | jobs:read | Results |
| POST | `/api/jobs/{job_id}/retry` | jobs:execute | Retry |

## reports

| Method | Path | Permission | Description |
|---|---|---|---|
| GET | `/api/reports` | reports:read | List Reports |
| POST | `/api/reports` | reports:create | Create Report |
| GET | `/api/reports/types` | reports:read | Report Types |
| DELETE | `/api/reports/{report_id}` | reports:create | Delete Report |
| GET | `/api/reports/{report_id}/download` | reports:read | Download Report |

## storage

| Method | Path | Permission | Description |
|---|---|---|---|
| DELETE | `/api/storage` | datasets:manage | Delete Path |
| GET | `/api/storage/browse` | datasets:manage | Browse |
| GET | `/api/storage/download` | datasets:manage | Download |
| GET | `/api/storage/stations` | authenticated | Stations |
| GET | `/api/storage/status` | datasets:read | Storage Status |

## streaming

| Method | Path | Permission | Description |
|---|---|---|---|
| GET | `/api/stream/events` | stream:read | Recent Events |
| POST | `/api/stream/events` | stream:control | Ingest a real sensor reading (published to Kafka when available). Marked simulated=false. |
| POST | `/api/stream/flush` | stream:control | Flush |
| POST | `/api/stream/pause` | stream:read | Pause |
| GET | `/api/stream/sensors` | stream:read | Sensors |
| POST | `/api/stream/simulator/start` | stream:control | Start Sim |
| POST | `/api/stream/simulator/stop` | stream:control | Stop Sim |
| GET | `/api/stream/status` | stream:read | Status |
| GET | `/api/stream/throughput` | stream:read | Throughput |

## support

| Method | Path | Permission | Description |
|---|---|---|---|
| GET | `/api/support/tickets` | support:create | List Tickets |
| POST | `/api/support/tickets` | support:create | Create Ticket |
| GET | `/api/support/tickets/{ticket_id}` | support:create | Get Ticket |
| PATCH | `/api/support/tickets/{ticket_id}` | support:create | Update Ticket |
| POST | `/api/support/tickets/{ticket_id}/messages` | support:create | Add Message |

## users

| Method | Path | Permission | Description |
|---|---|---|---|
| GET | `/api/users` | users:manage | List Users |
| POST | `/api/users` | users:manage | Create User |
| GET | `/api/users/{user_id}` | users:manage | Get User |
| PATCH | `/api/users/{user_id}` | users:manage | Update User |
| GET | `/api/users/{user_id}/datasets-access` | users:manage | Datasets Access |
| POST | `/api/users/{user_id}/reset-credentials` | users:manage | Secure reset: revokes sessions, invalidates the password and emails a one-time reset link. |
| POST | `/api/users/{user_id}/revoke-sessions` | users:manage | Revoke Sessions |
