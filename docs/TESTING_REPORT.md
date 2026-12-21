# Testing Report — EarthScape Climate Agency

_Run date: 2026-12-21 · Windows 11 Pro, Python 3.14, Node 24, MongoDB 8.2, Hadoop 3.4.3 + Kafka 3.9.1 in WSL 2 Ubuntu_

## 1. Summary

| Suite | Command | Result |
|---|---|---|
| Backend unit + API integration (pytest) | `cd backend; .venv\Scripts\python -m pytest -q` | **100 passed** in ~37 s |
| Frontend unit + component (Vitest + Testing Library) | `cd frontend; npm test` | **23 passed** |
| Frontend type-check + production build | `npm run build` (`tsc -b && vite build`) | passed, no type errors |
| Hadoop/YARN end-to-end | 5 jobs submitted from the UI/API on the real cluster | 5/5 succeeded (details in §4) |
| Kafka streaming end-to-end | simulator → Kafka → consumer → WebSocket/HDFS | passed (§4) |
| Browser walkthrough | all 15 pages loaded as an administrator in the in-app browser | no render errors (§5) |

## 2. Test isolation

`backend/tests/conftest.py` gives each pytest run:
- its own MongoDB database (`earthscape_test_<random>`), dropped before and after the run;
- local storage in a temporary directory;
- Kafka and the background loops disabled;
- the local MapReduce engine;
- a fresh JWT secret and Fernet key.

After a run, the development database was confirmed unchanged (218,704 observations, 7 rules, 2 users), and no test databases or temporary folders were left behind.

Test data is a **synthetic** 3-station daily series: a seasonal cycle, a +0.3 °C/decade trend, noise, and one injected +15 °C spike. It is generated inside the test run, so expected values are known exactly. It exists only in the throw-away database. The **real** sample files in `data/samples/` are used for the multi-format parser tests.

## 3. Backend tests (100)

| File | Tests | What is verified |
|---|---:|---|
| `test_auth.py` | 9 | Public health probe. Login returns user + httpOnly refresh cookie. Wrong password and unknown user give the *same* generic 401. `/me` rejects missing or garbage tokens. **Refresh rotation and reuse detection:** replaying a rotated token revokes the session. Logout revokes access and refresh. Registration creates an ANALYST, normalises the email, enforces password policy and rejects duplicates. **Lockout** after 5 failures. **Password reset** through the email outbox: same response for unknown accounts, token single-use, new password works. |
| `test_rbac.py` | 35 | 24 admin-only operations (including maintenance scheduling, availability, user erasure, retention and forced model refresh) (users, admin, settings, backups, monitoring, job submission, model training, anomaly runs, simulator, sensor ingest, HDFS browse/delete) return **403 for analysts**. 6 return **401 without a token**. Analysts are refused uploads but can use 8 analytical endpoints. Analysts cannot create *global* alert rules (personal rules allowed). Admins cannot demote themselves. Analysts cannot see others' tickets (404). |
| `test_ingestion.py` | 17 | Format detection and content sniffing (renamed or garbage files rejected). Mapping suggestions. Profiling counts duplicates, invalid coordinates, invalid timestamps and outliers. GeoJSON coordinates preserved. **Full upload → profile → commit → ready pipeline**: record counts, region/year partitions, original stored, stations registered. Checksum verification. CSV export round-trip. Empty or invalid uploads rejected. **Simulated datasets excluded from analytics** and fully removed on delete. **7 real sample files** (CSV, JSON, Parquet, Excel, GeoJSON, NetCDF4, NetCDF3) parse and map date, coordinates and temperature. **GeoTIFF**: a synthetic georeferenced raster maps pixel centres to the right lat/lon, drops nodata and reads its date; a projected CRS is refused. |
| `test_mapreduce.py` | 6 | The real mapper/reducer scripts, run as map → sort → reduce, match independent pandas aggregates: temperature means/maxima, precipitation totals, quality row counts. Four jobs run through the API on the local engine and are labelled `engine=local`. The trend job recovers the injected +0.3 °C/decade (±0.25). Requesting `engine=hadoop` without a cluster is **refused (422), not silently substituted**. |
| `test_ml.py` | 8 | The trend ensemble beats the seasonal-naive baseline in a rolling-origin backtest on a seasonal series. Intervals are calibrated and widen beyond the backtest horizon. QC flags isolated spikes. Training is refused on fewer than 120 months. **Anomaly detection finds the injected spike** as a critical z-score anomaly, and the model records the "no ground truth" note. Retraining versions models (v1 archived, v2 active) and stores predictions. Analysts can predict but not train. |
| `test_alerts_backup_reports.py` | 7 | **Scoped real-time push:** an admin-only alert is pushed only to administrators and a personal-rule alert only to its owner, without internal fields. **Alert de-duplication:** two triggers give one alert with 2 occurrences. A below-threshold value changes nothing. **Cooldown:** a re-trigger after resolve is suppressed. Admins are notified and the simulated flag is kept. Invalid stream events are rejected and counted. **Encrypted backup → verify → delete data → restore**, with explicit confirmation required. Reports in PDF, CSV, JSON, Excel and Parquet are generated from MapReduce results and cite their source job. Operational reports are refused to analysts. |
| `test_compliance.py` | 13 | **Privacy**: registration without consent is refused; the notice is public. **Export** contains the user's records and no password hash or token hash. **Erasure** anonymises and disables the account, and the last admin cannot be erased. **Maintenance**: analysts get 403, under-24-hour notice is refused, announcing notifies every active user. **Availability**: synthetic snapshots with a 20-minute gap give the expected percentage, and excluding a maintenance window raises it. **Retention** deletes only expired records. **Champion/challenger**: promotion rule; a scheduled refresh leaves exactly one active model, keeps the champion when the retrain is identical, and does not retrain without newer data. **Cluster**: only one instance holds the leader lease until it expires; events are written to the bus; a follower reports the leader's Kafka state. **Restricted dataset**: stored encrypted (`.enc` in `secure/`), previews and verifies through decryption, hidden from analysts, refused by MapReduce. |
| `test_security.py` | 5 | **Cross-site requests blocked**: a state change from another website (or `Origin: null`) gets 403, the site itself and the configured front-end origin are allowed. Oversized JSON bodies get 413. API responses carry `no-store`, a CSP with `frame-ancestors 'none'`, `X-Frame-Options`, `Permissions-Policy` and COOP. 404s never leak tracebacks. The idle sign-out limit reaches the client. |

### Defects found by these tests and fixed

| Defect | Fix |
|---|---|
| Climate-trends **PDF report crashed** (`ValueError: truth value of an empty array`) when a table cell held a list. The reports router turned *every* `ValueError` into a 422, which hid the bug. | Added a type-safe cell formatter and a dedicated `ReportUnavailable` exception; only genuine "not available yet" cases return 422 now. |
| **NetCDF4 uploads could not be parsed**: `h5netcdf` needs `h5py`, which was missing. NetCDF3 worked. | Added `h5py` to `requirements.txt`; both NetCDF variants are now covered by tests. |

## 4. Integration on the real infrastructure

| Check | Evidence |
|---|---|
| HDFS via WebHDFS | Health: NameNode active, 1 live DataNode; `/earthscape` 98 MB in 434 files at screenshot time. Dataset originals pass SHA-256 re-verification. |
| MapReduce on YARN | Temperature 32.2 s (8,140 records), Precipitation 34.2 s (7,969), Climate Trends 28.1 s (639), Data Quality 26.1 s (48), GHG 28.1 s (137,576). Input: 219,037 map records from the HDFS raw zone. YARN: 13 apps completed, 0 failed for the final runs. |
| Kafka streaming | Simulator started from the UI: 11 simulated sensors. Events carry `transport: kafka` and `simulated: true` and reached the browser over WebSocket. **Stop & flush** wrote JSON lines to `/earthscape/raw/sensors/simulated/date=2026-12-21/`: 11 files, 1,531,577 bytes, read back directly with WebHDFS `LISTSTATUS`. |
| Stream alerts | 5 threshold alerts from thousands of events: de-duplicated, each titled "(simulated sensor)". |
| Machine learning | 11 trend models, anomaly detection (1,746), correlation and impact trained on 218,704 real observations (see `MACHINE_LEARNING_DOCUMENTATION.md`). |
| Reports | PDFs for anomalies, predictions, emissions and climate trends (45–206 KB); Excel temperature report (33 KB). |
| Backup | Manual encrypted backup: 375,056 documents, 7.2 MB, copied to HDFS `/earthscape/backups/backup-20261221T064024Z`. |
| Restart resilience | A Data Quality job was submitted to YARN (`application_1797831749008_0017`, RUNNING) and the backend process was force-killed, so the shutdown hook could not cancel it. YARN still showed the app RUNNING. On restart the backend killed it (YARN: `KILLED … killed by user astra`) and marked the job "Interrupted by backend restart; use Retry to run again". Log: `marked 1 interrupted job(s) as failed`. |

## 5. Browser verification

In the in-app browser, signed in as the administrator:
- **All 15 pages** loaded with no error-boundary activations: Overview, Climate Monitoring, Data Explorer, Geospatial Analytics, Data Ingestion, Big Data Processing, Machine Learning, Predictions, Anomaly Detection, Alerts & Notifications, Reports, Support Center, System Monitoring, User Management and Settings.
- The session survived a page reload through the refresh cookie.

Screenshots are in `docs/screenshots/`. Defects found and fixed during this pass:
- A blank page after login, caused by sorting frozen query data. Fixed by sorting copies and adding per-page error boundaries.
- Map tiles that needed an API key. Switched to OpenStreetMap with a dark CSS filter.
- A search icon overlapping the placeholder.
- A KPI value ("1005 hPa") truncated in narrow cards. Values now shrink using container queries.

## 6. Frontend tests (23)

| File | Tests | What is verified |
|---|---:|---|
| `format.test.ts` | 3 | Missing values render "—" and are never invented. Byte and duration formatting. Temperature colour scale. |
| `api.test.ts` | 4 | Query building. Bearer token attached and errors normalised. **401 → single refresh → retry** with the new token. Session dropped when refresh fails. |
| `auth.test.tsx` | 6 | Password policy (length, upper, lower, digit, symbol). Login form validates before calling the API, shows the server error, and signs in then navigates. **Registration requires ticking the privacy-notice consent** (no API call otherwise) and sends `accept_privacy: true`. |
| `rbac.test.tsx` | 4 | Analysts don't see the admin nav sections (User Management, System Monitoring). Admins see all 15. Analysts navigating directly to `/users` get "Access restricted". Signed-out visitors are redirected to sign-in. |
| `errors.test.ts` | 6 | **Users never see technical text**: friendly server messages pass through; 5xx, tracebacks, exception names and raw JavaScript errors become plain language; network, permission and rate-limit failures are explained; field errors become a readable sentence. |

## 7. Not tested and known limitations

- **Impala**, **Tableau Desktop** and **Docker** are not installed on the development machine. Their artifacts (DDL, export views, Compose template) were written against the real data layout but **not executed**. The **R** script was executed with R 4.6.2, and its results match pandas (`notebooks/climate_analysis_R_output.txt`).
- No load or performance testing beyond single-user use. Uptime is **measured** (System Monitoring → Availability) over the short period the platform has run; that is not evidence of long-term 99 % availability.
- The two-instance gateway was verified on one host (§8), not across machines.
- Analyst RBAC in the browser is covered by automated component tests (`rbac.test.tsx`) and backend 403 tests. A manual analyst browser session was not repeated in this pass.
- SMTP is not configured; emails are written to `backend/var/outbox/*.eml`.
- The single-node Hadoop cluster demonstrates real distributed execution semantics (YARN containers, HDFS blocks) but not multi-node scaling.

## 8. Gateway, load balancing and failover (2026-12-21)

Run through Apache 2.4.58 (`infra/apache/`) with two backend instances:

| Check | Result |
|---|---|
| HTTP → HTTPS | `http://localhost:8080/ml` → 301 `https://localhost:8443/ml` |
| TLS and headers | TLS accepted; `Strict-Transport-Security` and `Content-Security-Policy` present; refresh cookie has `Secure` |
| Distribution | 10 × `GET /api/health` → 5 `api-1`, 5 `api-2` (`X-Served-By`) |
| Leader-only forwarding | `GET /api/stream/status` answered correctly through either instance |
| Cross-instance WebSocket | An ML task run on `api-2` reached sockets on both `api-1` and `api-2` |
| Failover | Leader `api-1` killed: 36 of 36 requests succeeded; `api-2` became leader after 19 s and resumed the Kafka consumer |
| Token hygiene | No access token in the gateway access log |

### Defects found during this pass and fixed

| Defect | Fix |
|---|---|
| The event-bus tail loop crashed on start (`max_await_time_ms` is a cursor method, not a `find()` argument), so instances never relayed events. | Call `.max_await_time_ms()` on the cursor; cross-instance delivery verified. |
| The gateway access log recorded `?token=` from WebSocket URLs. | Log format records the path without the query string. |
| A partial month of live data made the scheduler retrain the same models every hour and publish identical "new" versions. | Track `checked_through`; keep the champion when the retrain is identical (tests added). |
| A follower instance showed Kafka as "degraded", reporting its own idle consumer. | The leader publishes its stream status with its heartbeat; followers report it (test added). |
| Toggle switches overlapped their labels (absolute knob without `left`). | Knob anchored, switch no longer shrinks. |

