# Security Documentation — EarthScape Climate Agency

## 1. Authentication

| Control | Implementation (`backend/app/core/security.py`, `routers/auth.py`) |
|---|---|
| Password storage | bcrypt with 12 rounds. Each password is SHA-256 pre-hashed so passphrases longer than 72 bytes keep their full entropy. |
| Password policy | At least 10 characters, with upper case, lower case, a digit and a symbol. Enforced on the server (`validate_password_strength`) and mirrored in the UI (`passwordSchema`). |
| Access token | JWT (HS256), 15 minutes, with claims `sub`, `role`, `type=access` and `iss=earthscape`. Kept **in memory** in the browser, never in localStorage. |
| Refresh token | 384-bit random opaque token (`secrets.token_urlsafe(48)`), stored only as a SHA-256 hash. Sent as an `httpOnly`, `SameSite=Lax` cookie limited to `/api/auth`; `Secure` when `COOKIE_SECURE=true`. Lasts 7 days with "keep me signed in", otherwise 1 day. |
| Rotation and theft detection | Every refresh revokes the presented token and issues a new one in the same session. Replaying a rotated token revokes **the whole session**. Covered by `test_refresh_rotation_and_reuse_detection`. |
| Brute force | 5 failed logins lock the account for 15 minutes. Auth endpoints are limited to 20 requests per minute per IP and path; everything else to 600 requests per minute per IP. Excess requests get HTTP 429 with `Retry-After`. |
| User enumeration | Login returns the same message for an unknown email and a wrong password. Forgot-password returns the same response whether or not the account exists. |
| Password reset | Single-use token stored as a hash, valid for 30 minutes. A successful reset revokes every session of that user. |
| Session management | Users see and revoke their sessions in **Settings → Security**. Admins can revoke all of a user's sessions, deactivate the user, or force a secure credential reset. |
| Login history | Every attempt is recorded with IP, user agent, success, and a reason (`bad_password`, `locked`, `inactive`). |

## 2. Authorisation (RBAC)

- Two roles: **ADMIN** (all permissions) and **ANALYST** (16 permissions). The catalogue is in `security.py` and visible at **User Management → Permissions**.
- Every protected endpoint declares `Depends(require("<permission>"))`. The check runs on the server for every request.
- Only seven routes are public: login, register, refresh, logout, forgot-password, reset-password and `/api/health`. `scripts/route_permissions.py` lists the permission of every route by introspecting the running application, and `docs/API_DOCUMENTATION.md` is generated from it.
- Object-level checks:
  - Analysts see only their own tickets (others return 404), and staff-internal ticket notes are hidden from them.
  - Personal alert rules are visible and editable only by their owner. Analysts cannot create global rules.
  - Admins cannot demote or deactivate themselves.
  - Admin-only alerts (job and ingestion failures) are not shown to analysts.
- The frontend hides navigation and routes a role cannot use. This is for usability only; `test_rbac.py` shows 17 admin operations returning **403** for an analyst token.

## 3. Input and file handling

- Every request body is a Pydantic model with types, lengths and enumerations. Validation errors return 422 with per-field messages.
- **Uploads:**
  - Size limit (`MAX_UPLOAD_MB`).
  - The client filename is reduced to its base name.
  - Extension allow-list, plus content sniffing (magic bytes) so renamed binaries are rejected.
  - Files are parsed by data libraries only; nothing uploaded is executed.
- Storage paths are relative to `HDFS_ROOT` or the local root, and `..` components are rejected (`path traversal is not allowed`).
- MongoDB queries are built from typed values. User text is never evaluated as a query operator. Free-text search uses the `$text` index or escaped regular expressions.
- MapReduce job submission uses fixed job definitions. Users choose a job type and dataset IDs; they cannot supply commands. Arguments are passed through `shlex.quote`.

## 4. Data protection

| Asset | Protection |
|---|---|
| Secrets | `backend/.env`, which git and the release ZIP both exclude. `.env.example` contains only placeholders and the development seed accounts. |
| Backups | gzip JSON-lines per collection, **Fernet-encrypted** (AES-128-CBC + HMAC-SHA256) when `BACKUP_ENCRYPTION_KEY` is set. A SHA-256 manifest is checked before restore. Restore requires an explicit `confirm: true` and an admin. |
| Dataset integrity | SHA-256 recorded at upload and re-checked against the stored copy (**Verify checksum**). |
| Tokens at rest | Refresh and reset tokens are stored only as SHA-256 hashes. |
| Restricted datasets | Uploads marked *restricted* are refused unless `DATA_ENCRYPTION_KEY` is set. The original file and every partition are **Fernet-encrypted** and stored with a `.enc` suffix in the HDFS `secure/` zone. Checksum verification decrypts and hashes the plaintext, so tampering shows as `authentication-failed`. Analysts cannot see restricted datasets, and MapReduce refuses them. |
| Data in transit | The Apache gateway (`infra/apache/`) accepts TLS 1.2/1.3 only (HIGH ciphers), redirects HTTP to HTTPS and sends HSTS and a Content-Security-Policy. The backend instances listen on 127.0.0.1 only, and the refresh cookie is `Secure` behind the gateway. |
| Personal data | Privacy notice (`GET /api/privacy`) with consent and its version recorded at registration. **Export**: `GET /api/auth/me/export` returns every record about the user (no hashes or tokens). **Erasure**: `POST /api/auth/me/erase` (password + typed confirmation) or an admin's `POST /api/users/{id}/erase`; the last administrator cannot be erased. **Retention**: sign-in history 365 days, audit log 730, system events 90, read notifications 180 (configurable), applied daily. |
| Simulated data | Flagged at every layer so it can't be mistaken for real observations (see `ASSUMPTIONS.md`). |

## 5. HTTP hardening

- Every response sets `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, a `Permissions-Policy` that turns off camera, microphone, geolocation, payment and USB, and `Cross-Origin-Opener-Policy` / `Cross-Origin-Resource-Policy: same-origin`. `Strict-Transport-Security` is added when secure cookies are on.
- API responses carry `Cache-Control: no-store` and `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'`, so personal and restricted data is never cached by the browser or rendered as a page.
- **Cross-site request blocking.** A state-changing request (POST, PUT, PATCH, DELETE) that carries an `Origin` header must come from the site itself or a configured front-end origin; anything else, including `Origin: null`, is refused with 403. This protects the cookie-based refresh endpoint against CSRF on top of `SameSite=Lax`.
- **Body size cap.** Non-upload request bodies are limited to `MAX_JSON_BODY_KB` (2 MB by default, 413 above it); file uploads keep their own `MAX_UPLOAD_MB` limit.
- **Interactive API docs** (`/docs`, `/redoc`, `/openapi.json`) are switched off in production unless `API_DOCS_ENABLED=true`. Behind the gateway they are not proxied in any case. The backends run with `--no-server-header`.
- **Idle sign-out.** A browser session ends after `SESSION_IDLE_MINUTES` (30 by default) without keyboard, mouse or touch activity, with a warning one minute before. Activity in any tab keeps all tabs signed in.
- **No technical errors in the interface.** Messages shown to users pass through one translator (`errorMessage` in `frontend/src/lib/api.ts`): server errors, validation internals, stack traces and anything resembling code become plain-language messages; uncaught browser errors produce a single friendly notification; the page error boundary never prints the exception. The production build contains no source maps and strips `console.log/info/debug`.
- **Real-time alert pushes are scoped.** Admin-only alerts are pushed only to administrators' sockets and personal-rule alerts only to their owner; internal fields (`dedupe_key`, `rule_id`, assignee) are removed from the pushed payload.
- CORS is limited to the configured frontend origins, with credentials.
- The Apache gateway (and the Vite dev server while developing) proxies `/api` and `/ws`, so the refresh cookie stays same-origin.
- The gateway access log records the path without the query string, so the WebSocket access token is never written to disk.
- Unhandled exceptions return a generic `Internal server error`. The details go to the server log and the `system_events` collection (System Monitoring → System events), never to the client.
- The WebSocket requires a valid access token in the connect URL. Stream data is sent only to users with `stream:read`.

## 6. Audit and monitoring

- Every successful state-changing request (POST, PUT, PATCH, DELETE) by a signed-in user is written to `audit_logs` (user, method, route, status, IP). Admins view it in **System Monitoring → Audit log**.
- Audit-write failures are logged and don't break the request. There is no API to disable or delete audit records.
- Warnings and errors are captured to `system_events`, and job or ingestion failures raise admin alerts.

## 7. Known limitations and residual risks

- The rate limiter is in-memory and per instance. With two instances behind the gateway the effective limit doubles; a shared store such as Redis would make it global.
- MongoDB Community has no at-rest encryption. Restricted rows loaded into MongoDB rely on access control; use an encrypted volume or MongoDB Enterprise/Atlas encryption in production.
- The gateway certificate is self-signed for `localhost`. Replace it with a CA-issued certificate in production.
- No multi-factor authentication. No CAPTCHA on registration; rely on rate limiting, or disable self-registration for closed deployments.
- The development WebHDFS, YARN and Kafka run without Kerberos or TLS and listen on localhost only. See `DEPLOYMENT_GUIDE.md` §3 for production hardening.
- The development seed passwords are public in `.env.example`. Change them in any shared deployment.
- The JWT secret is symmetric (HS256). Rotating it signs everyone out, which is acceptable for this scale.
