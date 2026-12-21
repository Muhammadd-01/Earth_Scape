"""Real-time streaming: status, simulator control, event ingestion API, recent events, WebSocket."""
from __future__ import annotations

from datetime import timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

from ..core.db import get_db, serialize, utcnow
from ..core.deps import require, user_from_token
from ..services import cluster
from ..services.cluster import leader_only
from ..services.streaming import streaming, validate_event
from ..services.ws import manager

# The stream consumer and simulator run on the leader instance only; requests reaching another instance are forwarded.
router = APIRouter(prefix="/api/stream", tags=["streaming"], dependencies=[Depends(leader_only)])
ws_router = APIRouter(tags=["websocket"])


class SimulatorIn(BaseModel):
    interval_seconds: float = Field(2.0, ge=0.2, le=60)
    anomaly_probability: float = Field(0.02, ge=0, le=0.5)
    station_ids: list[str] | None = None


class EventIn(BaseModel):
    sensor_id: str = Field(min_length=1, max_length=64)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    observed_at: str | None = None
    station_id: str | None = None
    station_name: str | None = None
    region: str | None = None
    tavg_c: float | None = None
    humidity_pct: float | None = None
    prcp_mm: float | None = None
    wind_ms: float | None = None
    pressure_hpa: float | None = None


@router.get("/status")
async def status(user=Depends(require("stream:read"))):
    return streaming.status()


@router.post("/simulator/start")
async def start_sim(body: SimulatorIn, user=Depends(require("stream:control"))):
    try:
        return await streaming.start_simulator(body.interval_seconds, body.anomaly_probability, body.station_ids)
    except ValueError as e:
        raise HTTPException(422, str(e))


@router.post("/simulator/stop")
async def stop_sim(user=Depends(require("stream:control"))):
    await streaming.stop_simulator()
    path = await streaming.flush()
    return {"ok": True, "flushed_to": path}


@router.post("/pause")
async def pause(paused: bool = True, user=Depends(require("stream:read"))):
    streaming.paused = paused
    return {"broadcast_paused": paused}


@router.post("/events", status_code=202)
async def ingest_event(body: EventIn, user=Depends(require("stream:control"))):
    """Ingest a real sensor reading (published to Kafka when available). Marked simulated=false."""
    raw = {**body.model_dump(), "simulated": False, "source": f"api:{user['email']}"}
    try:
        validate_event(raw)
    except ValueError as e:
        raise HTTPException(422, str(e))
    await streaming.publish(raw)
    return {"accepted": True, "transport": streaming.mode}


@router.post("/flush")
async def flush(user=Depends(require("stream:control"))):
    return {"written": await streaming.flush()}


@router.get("/events")
async def recent_events(user=Depends(require("stream:read")), minutes: int = Query(15, ge=1, le=10080),
                        sensor_id: str | None = None, simulated: bool | None = None, limit: int = Query(200, ge=1, le=2000)):
    q: dict[str, Any] = {"received_at": {"$gte": utcnow() - timedelta(minutes=minutes)}}
    if sensor_id:
        q["sensor_id"] = sensor_id
    if simulated is not None:
        q["simulated"] = simulated
    rows = await get_db().stream_events.find(q).sort("received_at", -1).to_list(limit)
    return serialize(rows)


@router.get("/sensors")
async def sensors(user=Depends(require("stream:read"))):
    rows = await get_db().sensors.find({}).sort("sensor_id", 1).to_list(500)
    now = utcnow()
    out = serialize(rows)
    for r, raw in zip(out, rows):
        seen = raw.get("last_seen_at")
        r["online"] = bool(seen and (now - seen).total_seconds() < 120)
    return out


@router.get("/throughput")
async def throughput(user=Depends(require("stream:read")), minutes: int = Query(60, ge=5, le=1440)):
    pipeline = [{"$match": {"received_at": {"$gte": utcnow() - timedelta(minutes=minutes)}}},
                {"$group": {"_id": {"$dateTrunc": {"date": "$received_at", "unit": "minute"}}, "events": {"$sum": 1},
                            "simulated": {"$sum": {"$cond": ["$simulated", 1, 0]}}}}, {"$sort": {"_id": 1}}]
    rows = await get_db().stream_events.aggregate(pipeline).to_list(2000)
    return [{"minute": r["_id"], "events": r["events"], "simulated": r["simulated"]} for r in rows]


@ws_router.websocket("/ws")
async def websocket(ws: WebSocket, token: str = Query(...)):
    try:
        user = await user_from_token(token)
    except Exception:
        await ws.close(code=4401)
        return
    await manager.connect(ws, user)
    try:
        await ws.send_json({"channel": "system", "type": "hello", "data": {"stream": (await cluster.stream_status())["mode"]}})
        while True:
            msg = await ws.receive_json()
            if isinstance(msg, dict) and msg.get("type") == "subscribe":
                manager.set_channels(ws, [c for c in msg.get("channels", []) if c in {"stream", "notifications", "jobs"}])
            elif isinstance(msg, dict) and msg.get("type") == "ping":
                await ws.send_json({"channel": "system", "type": "pong", "data": None})
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        await manager.disconnect(ws)
