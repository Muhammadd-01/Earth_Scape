"""Horizontal scaling support: several backend instances can run behind a load balancer.

* Every instance registers itself in the ``instances`` collection and sends a heartbeat every few seconds.
* One instance at a time holds the *leader lease* (a document in ``cluster_locks`` with an expiry). Only the
  leader runs singleton background services: the Kafka consumer and simulator, scheduled backups, scheduled
  model retraining and data retention. If the leader stops, another instance takes over once the lease expires.
* Requests that must reach a specific instance (stream control on the leader, cancelling a job on the instance
  that runs it) are forwarded over HTTP with the caller's own credentials, so authorisation is checked again there.
* WebSocket events are published to a capped MongoDB collection that every instance tails (``event_bus``), so a
  browser connected to instance A receives events produced on instance B.
"""
from __future__ import annotations

import asyncio
import logging
import os
import socket
from datetime import timedelta
from typing import Awaitable, Callable

import httpx
from fastapi import Request
from fastapi.responses import Response
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from ..core.config import get_settings
from ..core.db import get_db, utcnow

log = logging.getLogger("earthscape.cluster")

HEARTBEAT_SECONDS = 5
INSTANCE_STALE_SECONDS = 20


def _instance_id() -> str:
    s = get_settings()
    return s.instance_name or f"{socket.gethostname()}-{os.getpid()}"


INSTANCE_ID = _instance_id()


class ClusterState:
    def __init__(self) -> None:
        self.is_leader = False
        self.leader_id: str | None = None
        self.leader_url: str | None = None


state = ClusterState()


async def register() -> None:
    s = get_settings()
    await get_db().instances.update_one({"_id": INSTANCE_ID}, {"$set": {
        "url": s.instance_url, "pid": os.getpid(), "host": socket.gethostname(), "started_at": utcnow(),
        "last_seen": utcnow(), "leader": False}}, upsert=True)


async def _try_lease() -> bool:
    """Acquire or renew the leader lease atomically. Returns True when this instance holds it."""
    s = get_settings()
    now = utcnow()
    expires = now + timedelta(seconds=s.cluster_lease_seconds)
    db = get_db()
    try:
        doc = await db.cluster_locks.find_one_and_update(
            {"_id": "leader", "$or": [{"holder": INSTANCE_ID}, {"expires": {"$lt": now}}]},
            {"$set": {"holder": INSTANCE_ID, "url": s.instance_url, "expires": expires, "renewed_at": now}},
            upsert=True, return_document=ReturnDocument.AFTER)
    except DuplicateKeyError:  # another instance holds an unexpired lease
        doc = None
    if doc is None:
        cur = await db.cluster_locks.find_one({"_id": "leader"})
        state.leader_id, state.leader_url = (cur or {}).get("holder"), (cur or {}).get("url")
        return False
    state.leader_id, state.leader_url = INSTANCE_ID, s.instance_url
    return True


async def cluster_loop(on_gain: Callable[[], Awaitable[None]], on_lose: Callable[[], Awaitable[None]]) -> None:
    await register()
    while True:
        try:
            leader = await _try_lease()
            hb: dict = {"last_seen": utcnow(), "leader": leader}
            if leader:  # followers show the leader's stream/Kafka state, which only the leader has
                from .streaming import streaming
                hb["stream"] = streaming.status()
            await get_db().instances.update_one({"_id": INSTANCE_ID}, {"$set": hb})
            if leader and not state.is_leader:
                state.is_leader = True
                log.info("instance %s became leader", INSTANCE_ID)
                await on_gain()
            elif not leader and state.is_leader:
                state.is_leader = False
                log.warning("instance %s lost leadership to %s", INSTANCE_ID, state.leader_id)
                await on_lose()
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("cluster heartbeat failed")
        await asyncio.sleep(HEARTBEAT_SECONDS)


async def release() -> None:
    """Give the lease up on clean shutdown so another instance can take over immediately."""
    db = get_db()
    await db.cluster_locks.update_one({"_id": "leader", "holder": INSTANCE_ID}, {"$set": {"expires": utcnow()}})
    await db.instances.update_one({"_id": INSTANCE_ID}, {"$set": {"last_seen": utcnow() - timedelta(seconds=INSTANCE_STALE_SECONDS * 2), "leader": False}})
    state.is_leader = False


async def live_instances() -> list[dict]:
    cutoff = utcnow() - timedelta(seconds=INSTANCE_STALE_SECONDS)
    return await get_db().instances.find({"last_seen": {"$gte": cutoff}}).sort("_id", 1).to_list(50)


async def instance_url(instance_id: str) -> str | None:
    cutoff = utcnow() - timedelta(seconds=INSTANCE_STALE_SECONDS)
    doc = await get_db().instances.find_one({"_id": instance_id, "last_seen": {"$gte": cutoff}})
    return doc["url"] if doc else None


class Forwarded(Exception):
    """Raised by forwarding dependencies; the app's exception handler returns the wrapped response."""

    def __init__(self, response: Response) -> None:
        self.response = response


_HOP = {"host", "content-length", "connection", "keep-alive", "transfer-encoding", "upgrade"}


async def forward(request: Request, base_url: str) -> Response:
    headers = {k: v for k, v in request.headers.items() if k.lower() not in _HOP}
    headers["x-forwarded-by"] = INSTANCE_ID
    url = base_url.rstrip("/") + request.url.path + (f"?{request.url.query}" if request.url.query else "")
    async with httpx.AsyncClient(timeout=60) as c:
        r = await c.request(request.method, url, headers=headers, content=await request.body())
    out = {k: v for k, v in r.headers.items() if k.lower() not in _HOP | {"content-encoding"}}
    return Response(r.content, status_code=r.status_code, headers=out)


async def leader_only(request: Request) -> None:
    """Dependency: run the endpoint on the leader instance, forwarding the request when this one is not it."""
    if state.is_leader or not get_settings().start_background_services or request.headers.get("x-forwarded-by"):
        return
    if not state.leader_url or state.leader_url == get_settings().instance_url:
        return
    raise Forwarded(await forward(request, state.leader_url))


async def stream_status() -> dict:
    """Streaming/Kafka status of the deployment: this instance's own when it is the leader (or when running
    stand-alone), otherwise the status the leader published with its last heartbeat."""
    from .streaming import streaming
    local = streaming.status()
    if state.is_leader or not get_settings().start_background_services:
        return local
    cutoff = utcnow() - timedelta(seconds=INSTANCE_STALE_SECONDS)
    doc = await get_db().instances.find_one({"leader": True, "last_seen": {"$gte": cutoff}, "stream": {"$exists": True}},
                                            sort=[("last_seen", -1)])
    if not doc:
        return {**local, "note": "no live leader instance: streaming paused until one takes over"}
    return {**doc["stream"], "reported_by": doc["_id"]}
