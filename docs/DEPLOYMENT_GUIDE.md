# Deployment Guide — EarthScape Climate Agency

This guide covers running EarthScape beyond a single developer machine. **Run and verified:** the Windows + WSL single-node deployment in `INSTALLATION_GUIDE.md`, and the Apache HTTPS gateway with two load-balanced backend instances (§6). The Docker Compose template (§2) and multi-node Hadoop (§4) have not been run here; treat them as starting points that still need testing.

## 1. Resource budget on a 16 GB machine

All services together fit in about 6 GB. They are capped so that ML training and the browser keep headroom.

| Component | Limit | Where it is set |
|---|---|---|
| HDFS NameNode / DataNode, YARN RM / NM daemons | 768 MB heap each | `infra/scripts/env.sh` (`HADOOP_HEAPSIZE_MAX`) |
| YARN containers in total | 3,072 MB, 4 vcores | `infra/hadoop/etc/yarn-site.xml` |
| Map / reduce / AM container | 512 MB (JVM `-Xmx384m`) | `infra/hadoop/etc/mapred-site.xml` |
| Kafka broker | 512 MB heap | `env.sh` (`KAFKA_HEAP_OPTS`) |
| MongoDB WiredTiger cache | default (50 % of RAM−1 GB); set `--wiredTigerCacheSizeGB 0.5` on small hosts | `mongod.cfg` / Compose |
| Backend | ~300 MB idle; ML training peaks around 1 GB (random forest, `n_jobs=-1`) | — |
| WSL VM | 8 GB, 4 processors | `%UserProfile%\.wslconfig` |

Avoid running ML training, all five MapReduce jobs and the simulator at the same time on 16 GB. The UI does not block this, but jobs will queue in YARN.

## 2. Docker Compose (template, not executed here)

`infra/docker/` contains `docker-compose.yml`, `backend.Dockerfile`, `frontend.Dockerfile` (nginx serving the build and proxying `/api` and `/ws`), `nginx.conf` and `.env.example`.

```powershell
Copy-Item infra\docker\.env.example infra\docker\.env     # set JWT_SECRET, BACKUP_ENCRYPTION_KEY
docker compose -f infra/docker/docker-compose.yml config          # validate first
docker compose -f infra/docker/docker-compose.yml up -d           # lightweight: mongodb + backend + frontend
docker compose -f infra/docker/docker-compose.yml --profile full up -d   # adds Hadoop + Kafka
docker compose -f infra/docker/docker-compose.yml down
```

Each service has a memory and CPU limit in the file. In the `full` profile the backend container uses HDFS and Kafka, but it **cannot submit MapReduce jobs**: the image has no Hadoop client. Keep `MAPREDUCE_ENGINE=local` there, or extend the image as described in `backend.Dockerfile`. The UI labels local-runner results "not distributed".

## 3. Production hardening checklist

| Area | Action |
|---|---|
| TLS | Terminate HTTPS at the Apache gateway (§6) or another load balancer, with a CA-issued certificate. Set `COOKIE_SECURE=true` so the refresh cookie is only sent over HTTPS. |
| Secrets | Generate a fresh `JWT_SECRET` (≥ 32 chars) and Fernet `BACKUP_ENCRYPTION_KEY`. Keep them in a secret store, never in the repository. Back up the Fernet key separately: encrypted backups cannot be restored without it. |
| Seed accounts | Change or remove the development seed accounts after first sign-in (`SEED_*` variables). |
| CORS | Set `CORS_ORIGINS` to the real frontend origin only. |
| MongoDB | Enable authentication (`MONGO_URI` with a user that has readWrite on `earthscape`), bind to a private interface, and use a replica set for durability. |
| Hadoop | Enable Kerberos and HDFS permissions for multi-user clusters. WebHDFS here uses simple auth (`user.name=earthscape`). |
| Kafka | Add SASL/TLS listeners. The development broker is PLAINTEXT on localhost. |
| Mail | Replace the `.eml` outbox (`services/mailer.py`) with an SMTP relay. |
| Processes | Run each uvicorn instance under a supervisor (systemd, NSSM, or the Compose `restart:` policy) with `--workers 1 --proxy-headers --forwarded-allow-ips <gateway IP>`, and give each a unique `INSTANCE_NAME` and its own `INSTANCE_URL`. Singleton services (Kafka consumer, simulator, backups, model refresh, retention) run on the elected leader only; other instances take over within the lease time (20 s) if it stops. |
| Monitoring | Point an external probe at `GET /api/health`. It returns 200 with `status: ok` when MongoDB is reachable and 503 otherwise. |
| Backups | Scheduled every `BACKUP_INTERVAL_HOURS` (default 24), retention `BACKUP_RETENTION` (default 7), copied to HDFS `backups/`. Test a restore regularly on a non-production database. |

## 4. Scaling out (multi-node Hadoop)

1. Point `HDFS_URL` and `YARN_URL` at the cluster's NameNode and ResourceManager, and install the Hadoop 3.4 client plus Python 3 on the backend host.
2. Set `HADOOP_SHELL_PREFIX="bash -lc"` and `PATH_TRANSLATION=none` on Linux, and `HADOOP_ENV_SCRIPT` to a script that exports `HADOOP_HOME` and `PATH`.
3. Raise `dfs.replication` (currently 1) and `mapreduce.job.reduces` (currently 2) to suit the cluster.
4. Deploy Impala against the same HDFS and run `infra/impala/earthscape_ddl.sql` for SQL access and Tableau live connections.

No code changes are needed: jobs use Hadoop Streaming, and all paths are relative to `HDFS_ROOT`.

## 5. Upgrades and rollback

- Database schema changes are additive. `ensure_schema()` creates collections, validators and indexes at startup without dropping anything.
- Take a backup (**Settings → Backups → Create backup**) before upgrading. Roll back by deploying the previous build and restoring that backup.
- Model versions are never deleted. Re-activate an earlier version from **Machine Learning → Model registry** if a new model performs worse.

## 6. Apache HTTPS gateway and load balancer (run and verified on the development machine)

`infra/apache/earthscape-gateway.conf` runs Apache HTTP Server 2.4 as a stand-alone process. It does not change XAMPP's own configuration.

| Port | Role |
|---|---|
| `https://localhost:8443` | TLS 1.2/1.3, HSTS, CSP; serves `frontend/dist`; `/api` → `balancer://earthscape_api`, `/ws` → `balancer://earthscape_ws` |
| `http://localhost:8080` | 301 redirect to HTTPS |
| `127.0.0.1:8000`, `:8001` | Backend instances `api-1`, `api-2` (`--proxy-headers`) |
| `https://localhost:8443/balancer-manager` | Balancer status, local access only |

```powershell
cd frontend; npm run build; cd ..
powershell -ExecutionPolicy Bypass -File infra\apache\start-gateway.ps1      # creates the cert, starts api-1, api-2 and Apache
powershell -ExecutionPolicy Bypass -File infra\apache\restart-backends.ps1   # after a backend code change
powershell -ExecutionPolicy Bypass -File infra\apache\start-gateway.ps1 -Stop
```

- **Balancing**: `byrequests`, with an active health check of `GET /api/health` every 5 s (2 failures take a member out). Every response carries `X-Served-By`, and the access log records `backend=` and `served_by=`.
- **Leader election**: a lease document in `cluster_locks`, renewed every 5 s. The leader runs the singleton services. Followers forward `/api/stream/*` requests to it and show its Kafka state.
- **WebSocket fan-out**: each broadcast is written to the capped `event_bus` collection and relayed by the other instances, so a client connected to any instance receives every event.
- **Verified on 2026-12-21**: 10 requests were split 5/5. After the leader was killed, 36 of 36 requests succeeded and api-2 took over in 19 s with the Kafka consumer. An ML task event published on api-2 reached a socket connected to api-1. Sign-in cookies were `Secure`.
- **Scaling out**: start another instance with its own `INSTANCE_NAME`, `INSTANCE_URL` and port, and add a `BalancerMember` line to both balancers.
- The certificate is self-signed for `localhost` (`infra/apache/certs/`, git-ignored). Browsers warn until it is trusted. Use a CA-issued certificate in production.

