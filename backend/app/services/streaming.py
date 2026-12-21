"""Real-time ingestion: Kafka producer/consumer, in-process fallback bus, sensor simulator,
WebSocket fan-out and periodic batch flush of stream events to HDFS (raw/sensors).

Simulated events always carry `simulated: true` and `source: "simulator"`; they are stored,
displayed and exported separately from real observations.
"""
from __future__ import annotations

import asyncio
import json
import logging
import math
import random
import time
from collections import deque
from datetime import datetime, timezone
from typing import Any

from ..core.config import get_settings
from ..core.db import get_db, serialize, utcnow
from .alerts import evaluate_event
from .storage import get_storage
from .ws import manager

log = logging.getLogger("earthscape.streaming")

EVENT_FIELDS = {"tavg_c": (-90, 60), "humidity_pct": (0, 100), "prcp_mm": (0, 500), "wind_ms": (0, 120),
                "pressure_hpa": (850, 1090)}


def validate_event(raw: dict) -> dict:
    if not raw.get("sensor_id"):
        raise ValueError("sensor_id is required")
    lat, lon = raw.get("latitude"), raw.get("longitude")
    if lat is None or lon is None or not (-90 <= float(lat) <= 90 and -180 <= float(lon) <= 180):
        raise ValueError("valid latitude/longitude are required")
    observed = raw.get("observed_at")
    observed_dt = datetime.fromisoformat(observed.replace("Z", "+00:00")) if isinstance(observed, str) else utcnow()
    if observed_dt.tzinfo is None:
        observed_dt = observed_dt.replace(tzinfo=timezone.utc)
    ev = {"sensor_id": str(raw["sensor_id"]), "station_id": raw.get("station_id"), "station_name": raw.get("station_name"),
          "region": raw.get("region"), "latitude": float(lat), "longitude": float(lon), "observed_at": observed_dt,
          "simulated": bool(raw.get("simulated", False)), "source": raw.get("source", "api")}
    quality = []
    for f, (lo, hi) in EVENT_FIELDS.items():
        v = raw.get(f)
        if v is None:
            continue
        v = float(v)
        if not (lo <= v <= hi):
            quality.append(f"{f} out of range")
        ev[f] = round(v, 2)
    ev["quality_flags"] = quality
    return ev


class StreamingService:
    def __init__(self) -> None:
        self.mode = "stopped"  # kafka | in-process | stopped
        self.kafka_error: str | None = None
        self.producer = None
        self.consumer_task: asyncio.Task | None = None
        self.flush_task: asyncio.Task | None = None
        self.sim_task: asyncio.Task | None = None
        self.queue: asyncio.Queue = asyncio.Queue(maxsize=10000)
        self.buffer: list[dict] = []
        self.received_times: deque[float] = deque(maxlen=5000)
        self.total_received = 0
        self.total_rejected = 0
        self.last_event_at: datetime | None = None
        self.paused = False
        self.sim_config: dict[str, Any] = {"interval_seconds": 2.0, "anomaly_probability": 0.02, "sensors": []}
        self.sim_started_at: datetime | None = None

    # ------------------------------------------------------------ lifecycle --
    async def start(self) -> None:
        s = get_settings()
        if s.kafka_enabled:
            try:
                from aiokafka import AIOKafkaConsumer, AIOKafkaProducer
                self.producer = AIOKafkaProducer(bootstrap_servers=s.kafka_bootstrap, request_timeout_ms=5000,
                                                 value_serializer=lambda v: json.dumps(v, default=str).encode())
                await asyncio.wait_for(self.producer.start(), timeout=8)
                consumer = AIOKafkaConsumer(s.kafka_topic, bootstrap_servers=s.kafka_bootstrap, group_id=s.kafka_group,
                                            auto_offset_reset="latest", enable_auto_commit=True,
                                            value_deserializer=lambda b: json.loads(b.decode()))
                await asyncio.wait_for(consumer.start(), timeout=8)
                self.consumer_task = asyncio.create_task(self._consume_kafka(consumer))
                self.mode = "kafka"
                self.kafka_error = None
                log.info("streaming connected to Kafka at %s", s.kafka_bootstrap)
            except Exception as e:
                self.kafka_error = f"{type(e).__name__}: {e}"
                log.warning("Kafka unavailable (%s); using in-process event bus", self.kafka_error)
                if self.producer:
                    try:
                        await self.producer.stop()
                    except Exception:
                        pass
                self.producer = None
        if self.mode != "kafka":
            self.mode = "in-process"
            self.consumer_task = asyncio.create_task(self._consume_queue())
        self.flush_task = asyncio.create_task(self._flush_loop())

    async def stop(self) -> None:
        await self.stop_simulator()
        for t in (self.consumer_task, self.flush_task):
            if t:
                t.cancel()
        if self.producer:
            try:
                await self.producer.stop()
            except Exception:
                pass
        await self.flush()
        self.mode = "stopped"

    # -------------------------------------------------------------- publish --
    async def publish(self, event: dict) -> None:
        if self.mode == "kafka" and self.producer:
            try:
                await self.producer.send_and_wait(get_settings().kafka_topic, event, key=event["sensor_id"].encode())
                return
            except Exception as e:
                log.error("Kafka publish failed: %s; delivering through in-process bus", e)
        await self.queue.put(event)

    async def _consume_kafka(self, consumer) -> None:
        try:
            async for msg in consumer:
                await self.handle(msg.value)
        except asyncio.CancelledError:
            pass
        except Exception:
            log.exception("Kafka consumer crashed")
            self.mode = "in-process"
            self.kafka_error = "consumer crashed; see system events"
            self.consumer_task = asyncio.create_task(self._consume_queue())
        finally:
            try:
                await consumer.stop()
            except Exception:
                pass

    async def _consume_queue(self) -> None:
        while True:
            event = await self.queue.get()
            await self.handle(event)

    # ---------------------------------------------------------------- handle --
    async def handle(self, raw: dict) -> dict | None:
        try:
            ev = validate_event(raw)
        except (ValueError, TypeError) as e:
            self.total_rejected += 1
            log.warning("rejected stream event: %s", e)
            return None
        ev["received_at"] = utcnow()
        ev["transport"] = self.mode
        db = get_db()
        res = await db.stream_events.insert_one(dict(ev))
        ev["_id"] = res.inserted_id
        await db.sensors.update_one({"sensor_id": ev["sensor_id"]}, {"$set": {
            "last_seen_at": ev["received_at"], "latitude": ev["latitude"], "longitude": ev["longitude"],
            "station_id": ev.get("station_id"), "station_name": ev.get("station_name"), "region": ev.get("region"),
            "simulated": ev["simulated"], "last_values": {k: ev.get(k) for k in EVENT_FIELDS if k in ev}},
            "$inc": {"event_count": 1}}, upsert=True)
        self.total_received += 1
        self.received_times.append(time.time())
        self.last_event_at = ev["received_at"]
        self.buffer.append(ev)
        await evaluate_event(ev)
        if not self.paused:
            await manager.broadcast("stream", "event", serialize(ev))
        return ev

    # ------------------------------------------------------- batch to HDFS --
    async def _flush_loop(self) -> None:
        while True:
            await asyncio.sleep(60)
            try:
                await self.flush()
            except Exception:
                log.exception("stream batch flush failed")

    async def flush(self) -> str | None:
        if not self.buffer:
            return None
        batch, self.buffer = self.buffer, []
        groups: dict[tuple[bool, str], list[dict]] = {}
        for ev in batch:
            groups.setdefault((ev["simulated"], ev["observed_at"].strftime("%Y-%m-%d")), []).append(ev)
        storage = get_storage()
        last = None
        for (sim, day), evs in groups.items():
            kind = "simulated" if sim else "live"
            path = f"raw/sensors/{kind}/date={day}/events-{int(time.time() * 1000)}.jsonl"
            body = "\n".join(json.dumps({k: v for k, v in serialize(e).items() if k != "id"}, default=str) for e in evs)
            try:
                await asyncio.to_thread(storage.write_bytes, path, body.encode() + b"\n")
                last = path
            except Exception as e:
                log.error("could not write stream batch to %s: %s", storage.kind, e)
                self.buffer = evs + self.buffer  # retry on next flush
        return last

    # ------------------------------------------------------------- metrics --
    def rate_per_minute(self) -> float:
        cutoff = time.time() - 60
        return float(sum(1 for t in self.received_times if t >= cutoff))

    def status(self) -> dict[str, Any]:
        return {"mode": self.mode, "kafka_bootstrap": get_settings().kafka_bootstrap,
                "kafka_topic": get_settings().kafka_topic, "kafka_error": self.kafka_error,
                "kafka_connected": self.mode == "kafka", "events_received": self.total_received,
                "events_rejected": self.total_rejected, "events_per_minute": self.rate_per_minute(),
                "last_event_at": self.last_event_at, "buffered_for_hdfs": len(self.buffer),
                "websocket_clients": manager.count, "broadcast_paused": self.paused,
                "simulator": {"running": self.sim_task is not None and not self.sim_task.done(),
                              "started_at": self.sim_started_at, **self.sim_config}}

    # ----------------------------------------------------------- simulator --
    async def start_simulator(self, interval_seconds: float, anomaly_probability: float, station_ids: list[str] | None) -> dict:
        await self.stop_simulator()
        sensors = await build_simulated_sensors(station_ids)
        if not sensors:
            raise ValueError("No stations with coordinates available; ingest a weather dataset first")
        self.sim_config = {"interval_seconds": interval_seconds, "anomaly_probability": anomaly_probability,
                           "sensors": [s["sensor_id"] for s in sensors]}
        self.sim_started_at = utcnow()
        self.sim_task = asyncio.create_task(self._simulate(sensors, interval_seconds, anomaly_probability))
        return self.status()["simulator"]

    async def stop_simulator(self) -> None:
        if self.sim_task:
            self.sim_task.cancel()
            self.sim_task = None

    async def _simulate(self, sensors: list[dict], interval: float, p_anomaly: float) -> None:
        rng = random.Random()
        state = {s["sensor_id"]: {"t": None} for s in sensors}
        try:
            while True:
                now = utcnow()
                for s in sensors:
                    clim = s["climatology"].get(now.month) or {}
                    base = clim.get("tavg_c")
                    if base is None:
                        continue
                    # Diurnal cycle around the station's real monthly mean, plus a random walk.
                    local_hour = (now.hour + s["longitude"] / 15) % 24
                    diurnal = (clim.get("range_c") or 8) / 2 * math.sin((local_hour - 9) / 24 * 2 * math.pi)
                    st = state[s["sensor_id"]]
                    st["t"] = (st["t"] or 0) * 0.9 + rng.gauss(0, 0.4)
                    t = base + diurnal + st["t"]
                    injected = rng.random() < p_anomaly
                    if injected:
                        t += rng.choice([-1, 1]) * rng.uniform(8, 14)
                    wet = rng.random() < (clim.get("wet_day_fraction") or 0.3) / 24
                    event = {"sensor_id": s["sensor_id"], "station_id": s["station_id"], "station_name": s["station_name"],
                             "region": s.get("region"), "latitude": s["latitude"], "longitude": s["longitude"],
                             "observed_at": now.isoformat(), "tavg_c": round(t, 2),
                             "humidity_pct": round(min(100, max(5, 65 + rng.gauss(0, 12) + (20 if wet else 0))), 1),
                             "prcp_mm": round(rng.expovariate(1 / 2.0), 2) if wet else 0.0,
                             "wind_ms": round(abs(rng.gauss(4, 2.5)), 2),
                             "pressure_hpa": round(1013 + rng.gauss(0, 6), 1),
                             "simulated": True, "source": "simulator", "injected_anomaly": injected}
                    await self.publish(event)
                await asyncio.sleep(interval)
        except asyncio.CancelledError:
            pass


async def build_simulated_sensors(station_ids: list[str] | None) -> list[dict]:
    """One simulated sensor per real station, co-located with it and seeded from the station's
    real monthly climatology. Labelled SIM-*; never presented as observations."""
    db = get_db()
    q: dict[str, Any] = {"simulated": {"$ne": True}, "latitude": {"$exists": True}}
    if station_ids:
        q["station_id"] = {"$in": station_ids}
    stations = await db.stations.find(q).to_list(50)
    out = []
    for st in stations:
        pipeline = [{"$match": {"station_id": st["station_id"], "simulated": False}},
                    {"$group": {"_id": {"$month": "$date"}, "tavg_c": {"$avg": "$tavg_c"},
                                "tmax": {"$avg": "$tmax_c"}, "tmin": {"$avg": "$tmin_c"},
                                "wet": {"$avg": {"$cond": [{"$gte": ["$prcp_mm", 1]}, 1, 0]}}}}]
        clim = {}
        async for row in db.observations.aggregate(pipeline):
            rng = (row["tmax"] - row["tmin"]) if row.get("tmax") is not None and row.get("tmin") is not None else None
            clim[row["_id"]] = {"tavg_c": row["tavg_c"], "range_c": rng, "wet_day_fraction": row["wet"]}
        out.append({"sensor_id": f"SIM-{st['station_id']}", "station_id": st["station_id"],
                    "station_name": f"{st.get('station_name', st['station_id'])} (simulated sensor)",
                    "region": st.get("region"), "latitude": st["latitude"], "longitude": st["longitude"],
                    "climatology": clim})
    return out


streaming = StreamingService()
