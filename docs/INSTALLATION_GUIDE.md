# Installation Guide — EarthScape Climate Agency

The verified setup is **Windows 10/11 64-bit + WSL 2 (Ubuntu)** on a 16 GB RAM machine. Linux and macOS work too: run the big-data services natively and set `HADOOP_SHELL_PREFIX="bash -lc"` and `PATH_TRANSLATION=none`.

Choose a profile:

| | Lightweight | Full (big-data) |
|---|---|---|
| Services | MongoDB, FastAPI backend, React frontend | + HDFS, YARN (MapReduce), Kafka in WSL |
| RAM used | ~1.5 GB | ~6 GB |
| Storage | `backend/var/storage` (local) | HDFS via WebHDFS |
| MapReduce | the same mapper/reducer scripts on the local runner, labelled *not distributed* | Hadoop Streaming on YARN |
| Streaming | in-process bus, labelled as such | Kafka |
| Setup time | ~10 min | ~30 min plus ~1.3 GB of downloads |

## 1. Prerequisites (both profiles)

| Software | Version used | Notes |
|---|---|---|
| Python | 3.12+ (developed on 3.14) | `python --version` |
| Node.js | 22+ (developed on 24) | `node --version` |
| MongoDB Community | 8.x | Running as a service on `127.0.0.1:27017` |
| Git Bash or PowerShell | — | Commands below are PowerShell unless marked `bash` |

## 2. Backend

```powershell
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `backend/.env`:
- `JWT_SECRET`: generate one with `python -c "import secrets;print(secrets.token_urlsafe(48))"`.
- `BACKUP_ENCRYPTION_KEY`: generate one with `python -c "from cryptography.fernet import Fernet;print(Fernet.generate_key().decode())"`.
- **Lightweight profile**: set `STORAGE_BACKEND=local`, `MAPREDUCE_ENGINE=local`, `KAFKA_ENABLED=false`.

Create the demo accounts and the default alert rules. The credentials are listed in `.env.example`; change them for any shared deployment.

```powershell
.venv\Scripts\python -m scripts.seed
```

## 3. Frontend

```powershell
cd frontend
npm ci
```

## 4. Big-data services in WSL (full profile only)

1. Install WSL with Ubuntu (`wsl --install -d Ubuntu`) and give WSL enough memory. Create or edit `%UserProfile%\.wslconfig`:

   ```ini
   [wsl2]
   memory=8GB
   processors=4
   ```

2. Download these into `~/earthscape-infra/dl/` inside WSL (bash) and check the published SHA-512 checksums:
   - Temurin JDK 11 (Linux x64) → `jdk11.tar.gz`
   - Hadoop 3.4.3 → `hadoop-3.4.3.tar.gz` (https://downloads.apache.org/hadoop/common/hadoop-3.4.3/)
   - Kafka 3.9.1 (Scala 2.13) → `kafka_2.13-3.9.1.tgz` (https://downloads.apache.org/kafka/3.9.1/)

3. Install Python 3 in WSL for the streaming mappers (`sudo apt install -y python3`), then run the one-time setup:

   ```bash
   bash /mnt/c/<path-to>/Earth_Scape/infra/scripts/setup-wsl.sh
   ```

   This unpacks everything, copies `infra/hadoop/etc/*.xml` (single node; YARN capped at 3 GB / 4 vcores, 512 MB containers), formats the NameNode and formats Kafka KRaft storage.

4. Start, check and stop the services:

   ```bash
   bash infra/scripts/start-wsl.sh            # all; or: hdfs | yarn | kafka
   bash infra/scripts/status-wsl.sh
   bash infra/scripts/stop-wsl.sh             # all; or one service
   ```

   `start-wsl.sh` creates the HDFS layout `/earthscape/{raw,processed,analytics,predictions,reports,models,jobs,backups}` and the Kafka topic `earthscape.sensors.raw` (3 partitions). UIs: NameNode http://localhost:9870 · YARN http://localhost:8088.

5. Leave `HADOOP_ENV_SCRIPT` empty in `backend/.env`; the backend derives the WSL path of `infra/scripts/env.sh` itself.

## 5. Run

```powershell
cd backend; .venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```powershell
cd frontend; npm run dev
```

Open http://localhost:5173 and sign in. Interactive API docs are at http://127.0.0.1:8000/docs.

## 6. Load the real climate data (optional, recommended)

The loader talks to the running backend API, so start the backend first (section 5).

```powershell
python scripts\fetch_climate_data.py                       # NOAA GHCN-Daily (11 stations) + OWID CO2 → data/raw/
cd backend
.venv\Scripts\python -m scripts.load_demo_data              # ingest both datasets through the normal pipeline
.venv\Scripts\python -m scripts.load_demo_data --jobs       # run the 5 MapReduce jobs (Hadoop if available)
.venv\Scripts\python -m scripts.load_demo_data --ml         # train trend, anomaly, correlation and impact models
```

Without internet access, upload the files in `data/samples/` from **Data Ingestion → Upload & validate** instead.

## 7. Verify

```powershell
cd backend; .venv\Scripts\python -m pytest -q     # 69 tests, isolated database
cd frontend; npm test; npm run build             # 15 tests + type-check/build
```

**System Monitoring → Service health** should show API, MongoDB, HDFS, YARN and Kafka as *Up* in the full profile. Impala shows *Not installed* unless you deploy it (`infra/impala/`).

## 8. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| Backend exits with `[WinError 10048]` | Port 8000 is in use: `Get-NetTCPConnection -LocalPort 8000` and stop that process. |
| Kafka shows *in-process* transport | Broker unreachable from Windows. Check `KAFKA_OPTS=-Djava.net.preferIPv4Stack=true` in `env.sh`, restart with `stop-wsl.sh kafka; start-wsl.sh kafka`, and test with `Test-NetConnection 127.0.0.1 -Port 9092`. |
| HDFS *unavailable* / uploads fail | `bash infra/scripts/status-wsl.sh`. NameNode may still be in safe mode for ~30 s after start. Use `127.0.0.1`, not `localhost`, in `HDFS_URL`. |
| Hadoop job fails with `PipeMapRed … subprocess failed` | Python 3 missing in WSL, or a mapper error. Open the job's **Logs** tab or the YARN UI at http://localhost:8088. |
| A job stays *running* after the backend was killed | The next backend start kills the orphaned YARN application and marks the job failed (use **Retry**). |
| `wsl` commands from Git Bash mangle paths | Prefix with `MSYS_NO_PATHCONV=1`. |
| NetCDF4 upload: "No module named h5py" | `pip install -r requirements.txt` again (`h5py` is required). |
| Map shows no tiles | The basemap needs internet access to `tile.openstreetmap.org`. |
| Password-reset email not received | No SMTP in development: emails are written to `backend/var/outbox/*.eml`. |
