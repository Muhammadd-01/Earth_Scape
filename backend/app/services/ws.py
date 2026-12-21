"""WebSocket connection manager: broadcasts stream events, job updates and per-user notifications.

With several backend instances, every broadcast is also written to the capped ``event_bus`` collection; each
instance tails it and relays events from other instances to its own WebSocket clients."""
from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from fastapi import WebSocket

log = logging.getLogger("earthscape.ws")


class ConnectionManager:
    def __init__(self) -> None:
        self.connections: dict[WebSocket, dict] = {}
        self._lock = asyncio.Lock()

    async def connect(self, ws: WebSocket, user: dict) -> None:
        await ws.accept()
        async with self._lock:
            self.connections[ws] = {"user_id": str(user["_id"]), "role": user["role"], "channels": {"stream", "notifications", "jobs"}}

    async def disconnect(self, ws: WebSocket) -> None:
        async with self._lock:
            self.connections.pop(ws, None)

    def set_channels(self, ws: WebSocket, channels: list[str]) -> None:
        if ws in self.connections:
            self.connections[ws]["channels"] = set(channels)

    async def _send(self, ws: WebSocket, message: str) -> bool:
        try:
            await asyncio.wait_for(ws.send_text(message), timeout=5)
            return True
        except Exception:
            return False

    bus_enabled = False

    async def broadcast(self, channel: str, type_: str, data: Any, *, user_id: str | None = None,
                        roles: set[str] | None = None) -> int:
        message = json.dumps({"channel": channel, "type": type_, "data": data}, default=str)
        if self.bus_enabled:
            try:
                from ..core.db import get_db, utcnow
                from .cluster import INSTANCE_ID
                await get_db().event_bus.insert_one({"origin": INSTANCE_ID, "channel": channel, "message": message,
                                                     "user_id": user_id, "roles": sorted(roles) if roles else None, "at": utcnow()})
            except Exception:
                log.exception("event bus publish failed")
        return await self.deliver(channel, message, user_id=user_id, roles=roles)

    async def deliver(self, channel: str, message: str, *, user_id: str | None = None, roles: set[str] | None = None) -> int:
        targets = [ws for ws, meta in list(self.connections.items())
                   if channel in meta["channels"]
                   and (user_id is None or meta["user_id"] == user_id)
                   and (roles is None or meta["role"] in roles)]
        results = await asyncio.gather(*(self._send(ws, message) for ws in targets))
        for ws, ok in zip(targets, results):
            if not ok:
                await self.disconnect(ws)
        return sum(results)

    @property
    def count(self) -> int:
        return len(self.connections)


manager = ConnectionManager()

BUS_BYTES = 16 * 1024 * 1024


async def ensure_bus() -> None:
    from ..core.db import get_db
    db = get_db()
    if "event_bus" not in await db.list_collection_names():
        try:
            await db.create_collection("event_bus", capped=True, size=BUS_BYTES, max=50000)
        except Exception:  # created concurrently by another instance
            pass
    manager.bus_enabled = True


async def bus_tail_loop() -> None:
    """Relay events published by other instances to this instance's WebSocket clients."""
    from pymongo import CursorType
    from ..core.db import get_db
    from .cluster import INSTANCE_ID
    db = get_db()
    last = await db.event_bus.find_one(sort=[("$natural", -1)])
    last_id = last["_id"] if last else None
    while True:
        try:
            q = {"_id": {"$gt": last_id}} if last_id else {}
            cursor = db.event_bus.find(q, cursor_type=CursorType.TAILABLE_AWAIT).max_await_time_ms(1000)
            while cursor.alive:
                async for doc in cursor:
                    last_id = doc["_id"]
                    if doc.get("origin") != INSTANCE_ID:
                        await manager.deliver(doc["channel"], doc["message"], user_id=doc.get("user_id"),
                                              roles=set(doc["roles"]) if doc.get("roles") else None)
                await asyncio.sleep(0.2)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("event bus tail interrupted; retrying")
        await asyncio.sleep(1)
