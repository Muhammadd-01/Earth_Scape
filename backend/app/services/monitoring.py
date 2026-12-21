"""System monitoring: service health and resource metrics. Anything that cannot be measured is
reported as unavailable (never estimated)."""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

import psutil

from ..core.config import get_settings
from ..core.db import get_db, utcnow
from ..core.middleware import metrics, mongo_event_handler
from .mapreduce import yarn_status
from .storage import get_storage
from .streaming import streaming

log = logging.getLogger("earthscape.monitoring")


async def mongo_health() -> dict[str, Any]:
    db = get_db()
    try:
        t0 = time.perf_counter()
        await db.command("ping")
        latency = (time.perf_counter() - t0) * 1000
        st = await db.command("serverStatus")
        dbstats = await db.command("dbStats")
        return {"connected": True, "ping_ms": round(latency, 2), "version": st.get("version"),
                "connections_current": st.get("connections", {}).get("current"),
                "opcounters": st.get("opcounters"), "uptime_seconds": st.get("uptime"),
                "data_size_bytes": dbstats.get("dataSize"), "storage_size_bytes": dbstats.get("storageSize"),
                "index_size_bytes": dbstats.get("indexSize"), "collections": dbstats.get("collections"),
                "objects": dbstats.get("objects")}
    except Exception as e:
        return {"connected": False, "error": str(e)}


def resources() -> dict[str, Any]:
    out: dict[str, Any] = {}
    try:
        out["cpu_percent"] = psutil.cpu_percent(interval=None)
        out["cpu_count"] = psutil.cpu_count()
        vm = psutil.virtual_memory()
        out["memory"] = {"total_bytes": vm.total, "used_bytes": vm.used, "percent": vm.percent}
        du = psutil.disk_usage(str(get_settings().backup_dir.anchor or "/"))
        out["disk"] = {"total_bytes": du.total, "used_bytes": du.used, "percent": du.percent}
        proc = psutil.Process()
        out["backend_process"] = {"rss_bytes": proc.memory_info().rss, "threads": proc.num_threads(),
                                  "cpu_percent": proc.cpu_percent(interval=None)}
    except Exception as e:
        out["error"] = f"unavailable: {e}"
    return out


async def health_summary() -> dict[str, Any]:
    storage = get_storage()
    hdfs = await asyncio.to_thread(storage.health)
    yarn = await yarn_status()
    mongo = await mongo_health()
    from .cluster import stream_status
    stream = await stream_status()
    services = [
        {"name": "API server", "status": "up", "detail": f"uptime {metrics.summary(60)['uptime_seconds']} s"},
        {"name": "MongoDB", "status": "up" if mongo["connected"] else "down",
         "detail": f"ping {mongo.get('ping_ms')} ms" if mongo["connected"] else mongo.get("error")},
        {"name": "HDFS" if storage.kind == "hdfs" else "Storage (local filesystem)",
         "status": "up" if hdfs.get("connected") else "down",
         "detail": (f"{hdfs.get('live_datanodes')} live DataNode(s)" if storage.kind == "hdfs" and hdfs.get("connected")
                    else hdfs.get("error") or hdfs.get("description"))},
        {"name": "YARN / MapReduce", "status": "up" if yarn["connected"] else "down",
         "detail": f"{yarn.get('active_nodes')} active node(s)" if yarn["connected"] else "not reachable — local runner available"},
        {"name": "Kafka", "status": "up" if stream["kafka_connected"] else "degraded",
         "detail": stream["kafka_bootstrap"] if stream["kafka_connected"] else f"unavailable, in-process bus active ({stream['kafka_error']})"},
        {"name": "Impala", "status": "not_installed",
         "detail": "Not installed on this host; DDL for HDFS external tables provided in infra/impala/"},
    ]
    return {"services": services, "hdfs": hdfs, "yarn": yarn, "mongo": mongo, "streaming": stream}


async def snapshot_loop() -> None:
    psutil.cpu_percent(interval=None)  # prime
    while True:
        await asyncio.sleep(60)
        try:
            await mongo_event_handler.flush_to_db()
            s = metrics.summary(60)
            r = resources()
            from .cluster import INSTANCE_ID, state
            await get_db().metrics_snapshots.insert_one({
                "at": utcnow(), "instance": INSTANCE_ID, "leader": state.is_leader, "requests": s["requests"], "failed_requests": s["failed_requests"],
                "avg_ms": s["avg_ms"], "p95_ms": s["p95_ms"], "cpu_percent": r.get("cpu_percent"),
                "memory_percent": (r.get("memory") or {}).get("percent"), "disk_percent": (r.get("disk") or {}).get("percent"),
                "stream_events_per_minute": streaming.rate_per_minute()})
        except Exception:
            log.exception("metrics snapshot failed")
