# Developer Guide — EarthScape Climate Agency

Setup: `INSTALLATION_GUIDE.md`. Architecture: `SYSTEM_ARCHITECTURE.md`. The application code is about 10,600 lines across backend, frontend and MapReduce, excluding tests.

## Repository layout

```
Earth_Scape/
├── backend/
│   ├── app/
│   │   ├── main.py              FastAPI app, lifespan (DB, storage layout, job recovery, Kafka, background loops)
│   │   ├── core/                config (pydantic-settings), db (schema/indexes), security (bcrypt/JWT/RBAC),
│   │   │                        deps (current user, require()), middleware (metrics, rate limit, headers, audit)
│   │   ├── routers/             auth, users, datasets(+storage), jobs, stream(+ws), ml, analytics, alerts(+notifications),
│   │   │                        misc (reports, support, monitoring, admin)
│   │   └── services/            ingestion, storage (WebHDFS/Local), mapreduce, streaming, ml, alerts, reports,
│   │                            backup, monitoring, mailer, system_settings, ws (WebSocket hub)
│   ├── mapreduce/jobs/          es_mr.py + 5 × {mapper, reducer} — Python stdlib only (run on YARN nodes)
│   ├── scripts/                 seed.py, load_demo_data.py, api_call.py
│   ├── tests/                   pytest suite (isolated DB; see TESTING_REPORT.md)
│   └── requirements.txt, pytest.ini, .env.example
├── frontend/
│   └── src/
│       ├── main.tsx, App.tsx    providers (Query → Router → Auth → Theme → WebSocket → Toast), lazy routes + Guard
│       ├── lib/                 api (fetch client + refresh), auth, ws, theme, format, types
│       ├── components/          ui (design-system primitives), layout (AppLayout, nav), charts
│       ├── pages/               one file per section (15) + Auth
│       └── test/                Vitest + Testing Library
├── infra/                       hadoop/etc/*.xml, kafka/server.properties, scripts/*-wsl.sh, impala/, docker/
├── scripts/                     fetch_climate_data.py, gen_api_docs.py, route_permissions.py
├── data/samples/                small real samples in every supported format
├── notebooks/                   climate_exploration.ipynb, climate_analysis.R
└── docs/
```

## Conventions

**Backend**
- Routers stay thin; logic lives in `services/`.
- Every protected route declares `Depends(require("<permission>"))`.
- Blocking work (pandas, sklearn, HDFS I/O, subprocesses) runs in `asyncio.to_thread`.
- Long work runs as a background task and reports progress through MongoDB and WebSocket.

**Provenance**
- Any value shown to users must be traceable to a dataset, job or model.
- Store `job_id`, `engine` and `sources` with derived data. Return `null` (rendered "—") rather than inventing a figure.

**Simulated data**
- Set `simulated: true` at the point of creation.
- Analytics and ML queries must filter `simulated: False`.

**Frontend**
- Data fetching uses TanStack Query. Query results are **frozen**: copy before sorting (`[...rows].sort(...)`).
- Forms use React Hook Form + Zod.
- UI primitives come from `components/ui`, and colours from the CSS variables in `index.css` (exact brand palette).
- Every page is wrapped by `Guard` (permission + ErrorBoundary + Suspense).

## Common tasks

**Add an API endpoint**
1. Add a Pydantic body model and route in the relevant router, with `require(...)`.
2. Put the logic in a service.
3. Add a pytest test, including a 403 case for analysts if it is admin-only.
4. Regenerate the API docs:
   ```powershell
   backend\.venv\Scripts\python scripts\route_permissions.py perms.json   # run from backend/ with PYTHONPATH=.
   python scripts\gen_api_docs.py openapi.json . perms.json             # openapi.json from GET /openapi.json
   ```

**Add a MapReduce job**
1. Write `<name>_mapper.py` and `<name>_reducer.py` in `backend/mapreduce/jobs/`. Use stdlib only; read rows with `es_mr.read_rows()` and emit with `es_mr.output(record_type, key, payload)`.
2. Register the job in `JOB_DEFINITIONS` (`services/mapreduce.py`) with its input category and output area.
3. Add a map → sort → reduce correctness test against pandas in `tests/test_mapreduce.py`.
4. Run it on YARN from **Big Data Processing**.

**Add a page**
1. Create `pages/X.tsx`.
2. Add a `NAV` entry with its permission in `components/layout/nav.ts`.
3. Add a lazy route in `App.tsx`.
4. Add a test if it has role-specific behaviour.

**Add an ML model type**
1. Add a training function in `services/ml.py` that uses a time-ordered split, reports a baseline, and records limitations.
2. Register it with `_register(model_type, scope, doc)` and add a `/api/ml/train/<type>` route.

## Running and debugging

```powershell
cd backend; .venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
cd frontend; npm run dev
cd backend; $env:MSYS_NO_PATHCONV=1; .venv\Scripts\python -m scripts.api_call GET /api/monitoring/health
```

- Backend log: console, or `backend/var/backend.log` when redirected. Captured errors: **System Monitoring → System events**.
- Hadoop job logs: the job's **Logs** tab, or YARN at http://localhost:8088.
- Lint and type-check the frontend with `npm run lint` and `npm run build`.

## Tests

```powershell
cd backend; .venv\Scripts\python -m pytest -q               # uses earthscape_test_<random>, dropped afterwards
cd frontend; npm test
```

The tests never touch the development database, HDFS or Kafka. To exercise the real cluster, use the UI or `scripts/load_demo_data.py --jobs`.
