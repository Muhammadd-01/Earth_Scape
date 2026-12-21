"""EarthScape Climate Agency — FastAPI application entry point."""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .core import db as dbmod
from .core.config import get_settings
from .core.middleware import AppMiddleware, mongo_event_handler
from .routers import alerts, analytics, auth, compliance, datasets, jobs, misc, ml, stream, users
from .services import cluster
from .services import storage as storage_mod
from .services.backup import backup_loop
from .services.mapreduce import cancel_all, recover_interrupted_jobs
from .services.monitoring import snapshot_loop
from .services.streaming import streaming
from .services.ws import bus_tail_loop, ensure_bus

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("earthscape")
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("aiokafka").setLevel(logging.WARNING)
logging.getLogger().addHandler(mongo_event_handler)


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    await dbmod.connect()
    tasks: list[asyncio.Task] = []
    st = storage_mod.get_storage()
    try:
        await asyncio.to_thread(st.ensure_layout)
        log.info("storage ready: %s (%s)", st.kind, st.description)
    except Exception as e:
        log.error("storage backend %s unavailable at startup: %s", st.kind, e)
    leader_tasks: list[asyncio.Task] = []

    async def on_gain() -> None:
        """Singleton services run only on the instance holding the leader lease."""
        from .services.scheduler import retrain_loop, retention_loop
        await streaming.start()
        leader_tasks.extend([asyncio.create_task(backup_loop()), asyncio.create_task(retrain_loop()),
                             asyncio.create_task(retention_loop())])
        if s.simulator_autostart:
            try:
                await streaming.start_simulator(2.0, 0.02, None)
            except ValueError as e:
                log.warning("simulator not started: %s", e)

    async def on_lose() -> None:
        for t in leader_tasks:
            t.cancel()
        leader_tasks.clear()
        await streaming.stop()

    if s.start_background_services:
        await cluster.register()
        recovered = await recover_interrupted_jobs()
        if recovered:
            log.warning("marked %d interrupted job(s) as failed", recovered)
        await ensure_bus()
        tasks += [asyncio.create_task(cluster.cluster_loop(on_gain, on_lose)), asyncio.create_task(bus_tail_loop()),
                  asyncio.create_task(snapshot_loop())]
    yield
    for t in tasks:
        t.cancel()
    if s.start_background_services:
        await cancel_all()
        if cluster.state.is_leader:
            await on_lose()
        await cluster.release()
    await mongo_event_handler.flush_to_db()
    await dbmod.disconnect()


_s = get_settings()
# Interactive docs reveal every route and schema, so they are off in production unless explicitly enabled.
_docs = _s.api_docs_enabled if _s.api_docs_enabled is not None else _s.environment != "production"
app = FastAPI(title="EarthScape Climate Agency API", version="1.0.0", lifespan=lifespan,
              description="Climate intelligence platform: ingestion, HDFS storage, Hadoop MapReduce, Kafka streaming, ML.",
              docs_url="/docs" if _docs else None, redoc_url="/redoc" if _docs else None,
              openapi_url="/openapi.json" if _docs else None)
app.add_middleware(AppMiddleware)
app.add_middleware(CORSMiddleware, allow_origins=get_settings().cors_origins, allow_credentials=True,
                   allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"], allow_headers=["Authorization", "Content-Type"])

for r in (auth.router, users.router, datasets.router, datasets.storage_router, jobs.router, stream.router,
          stream.ws_router, ml.router, analytics.router, alerts.router, alerts.notif_router, misc.reports_router,
          misc.support_router, misc.monitoring_router, misc.admin_router, compliance.router):
    app.include_router(r)


@app.exception_handler(cluster.Forwarded)
async def forwarded_handler(request: Request, exc: cluster.Forwarded):
    return exc.response


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    errors = [{"field": ".".join(str(p) for p in e["loc"][1:]), "message": e["msg"].replace("Value error, ", "")}
              for e in exc.errors()]
    return JSONResponse({"detail": errors[0]["message"] if errors else "Invalid request", "errors": errors}, status_code=422)


@app.get("/api/health", tags=["health"])
async def health():
    """Public liveness/readiness probe for load balancers."""
    try:
        await dbmod.get_db().command("ping")
        mongo = True
    except Exception:
        mongo = False
    st = storage_mod.get_storage()
    return JSONResponse({"status": "ok" if mongo else "degraded", "mongo": mongo, "storage": st.kind,
                         "streaming": streaming.mode}, status_code=200 if mongo else 503)


_ = HTTPException
