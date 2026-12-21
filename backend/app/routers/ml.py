"""Machine learning: training, model catalogue/versions, predictions, anomalies, correlation, impact."""
from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from ..core.db import get_db, oid, serialize, utcnow
from ..core.deps import require
from ..services import ml
from ..services.ws import manager

router = APIRouter(prefix="/api/ml", tags=["machine-learning"])

# Training task registry, stored in MongoDB so every instance behind the load balancer reports the same status.
_bg: set[asyncio.Task] = set()


async def _background(task_id: str, coro) -> None:
    db = get_db()
    await db.ml_tasks.update_one({"_id": task_id}, {"$set": {"status": "running"}})
    try:
        model = await coro
        upd = {"status": "succeeded", "model_id": str(model["_id"]), "finished_at": utcnow()}
    except Exception as e:
        upd = {"status": "failed", "error": str(e), "finished_at": utcnow()}
    await db.ml_tasks.update_one({"_id": task_id}, {"$set": upd})
    doc = await db.ml_tasks.find_one({"_id": task_id})
    await manager.broadcast("jobs", "ml_task", _task_public(doc))


def _task_public(doc: dict) -> dict:
    d = serialize({k: v for k, v in doc.items() if k != "_id"})
    d["id"] = doc["_id"]
    return d


async def _launch(kind: str, coro, user: dict) -> dict:
    from ..services.cluster import INSTANCE_ID
    task_id = f"{kind}-{int(datetime.now().timestamp() * 1000)}"
    doc = {"_id": task_id, "kind": kind, "status": "queued", "started_at": utcnow(), "by": user["full_name"], "instance": INSTANCE_ID}
    await get_db().ml_tasks.insert_one(doc)
    t = asyncio.create_task(_background(task_id, coro))
    _bg.add(t)
    t.add_done_callback(_bg.discard)
    return _task_public(doc)


class TrainTrend(BaseModel):
    station_id: str
    horizon_months: int = Field(24, ge=1, le=120)
    test_months: int = Field(24, ge=12, le=60, description="Forecast window per backtest fold")


class AnomalyRun(BaseModel):
    station_ids: list[str] | None = None
    z_threshold: float = Field(3.0, ge=2.0, le=6.0)
    contamination: float = Field(0.005, gt=0, le=0.1)


class PredictIn(BaseModel):
    model_id: str
    horizon_months: int = Field(24, ge=1, le=120)


@router.post("/train/trend", status_code=202)
async def train_trend(body: TrainTrend, user=Depends(require("ml:manage"))):
    return await _launch("trend", ml.train_trend_model(body.station_id, body.horizon_months, user, body.test_months), user)


@router.post("/train/impact", status_code=202)
async def train_impact(user=Depends(require("ml:manage"))):
    return await _launch("impact", ml.train_impact_model(user), user)


@router.post("/anomalies/run", status_code=202)
async def run_anomalies(body: AnomalyRun, user=Depends(require("ml:manage"))):
    return await _launch("anomaly", ml.run_anomaly_detection(user, body.station_ids, body.z_threshold, body.contamination), user)


@router.post("/correlation/run", status_code=202)
async def run_correlation(station_ids: list[str] | None = None, user=Depends(require("analytics:run"))):
    return await _launch("correlation", ml.run_correlation(user, station_ids), user)


@router.get("/tasks")
async def tasks(user=Depends(require("ml:read"))):
    rows = await get_db().ml_tasks.find().sort("started_at", -1).to_list(30)
    return [_task_public(r) for r in rows]


@router.get("/schedule")
async def schedule(user=Depends(require("ml:read"))):
    """Scheduled refresh configuration and the latest champion/challenger decisions."""
    from ..services.system_settings import get_system_settings
    cfg = (await get_system_settings())["ml_schedule"]
    runs = await get_db().retrain_runs.find().sort("at", -1).to_list(50)
    return {"config": cfg, "runs": serialize(runs),
            "rule": "A retrained model (challenger) replaces the active one (champion) only if it beats the seasonal-naive "
                    f"baseline and its backtest RMSE is at most {cfg['max_rmse_increase_pct']}% worse than the champion's."}


@router.post("/schedule/run", status_code=202)
async def schedule_run(force: bool = False, user=Depends(require("ml:manage"))):
    """Run the scheduled refresh now (normally hourly on the leader instance)."""
    from ..services.scheduler import refresh_models

    async def go():
        runs = await refresh_models(force=force)
        return {"_id": f"refresh:{len(runs)}"}
    return await _launch("refresh", go(), user)


@router.get("/models")
async def models(user=Depends(require("ml:read")), model_type: str | None = None, status: str | None = None):
    q: dict[str, Any] = {}
    if model_type:
        q["model_type"] = model_type
    if status:
        q["status"] = status
    rows = await get_db().ml_models.find(q, {"result": 0, "summary": 0, "outlook": 0}).sort("created_at", -1).to_list(300)
    return serialize(rows)


@router.get("/models/{model_id}")
async def model(model_id: str, user=Depends(require("ml:read"))):
    m = await get_db().ml_models.find_one({"_id": oid(model_id)})
    if not m:
        raise HTTPException(404, "Model not found")
    return serialize(m)


@router.post("/models/{model_id}/activate")
async def activate(model_id: str, user=Depends(require("ml:manage"))):
    db = get_db()
    m = await db.ml_models.find_one({"_id": oid(model_id)})
    if not m:
        raise HTTPException(404, "Model not found")
    await db.ml_models.update_many({"model_type": m["model_type"], "scope": m["scope"]}, {"$set": {"status": "archived"}})
    await db.ml_models.update_one({"_id": m["_id"]}, {"$set": {"status": "active"}})
    return {"ok": True}


@router.get("/latest/{model_type}")
async def latest(model_type: Literal["correlation", "impact", "anomaly"], user=Depends(require("ml:read"))):
    m = await get_db().ml_models.find_one({"model_type": model_type, "status": "active"}, sort=[("created_at", -1)])
    return serialize(m) if m else None


@router.post("/predict", status_code=201)
async def predict(body: PredictIn, user=Depends(require("predictions:run"))):
    try:
        p = await ml.predict_with_model(body.model_id, body.horizon_months, user)
    except ValueError as e:
        raise HTTPException(422, str(e))
    return serialize(p)


@router.get("/predictions")
async def predictions(user=Depends(require("ml:read")), scope: str | None = None, limit: int = Query(20, le=100)):
    q = {"scope": scope} if scope else {}
    rows = await get_db().predictions.find(q, {"history": 0}).sort("created_at", -1).to_list(limit)
    return serialize(rows)


@router.get("/predictions/{prediction_id}")
async def prediction(prediction_id: str, user=Depends(require("ml:read"))):
    p = await get_db().predictions.find_one({"_id": oid(prediction_id)})
    if not p:
        raise HTTPException(404, "Prediction not found")
    return serialize(p)


# ---------------------------------------------------------------- anomalies

class AnomalyUpdate(BaseModel):
    status: Literal["new", "investigating", "confirmed", "dismissed"]
    note: str | None = Field(default=None, max_length=1000)


@router.get("/anomalies")
async def anomalies(user=Depends(require("anomalies:read")), station_id: str | None = None, severity: str | None = None,
                    metric: str | None = None, status: str | None = None, start: str | None = None, end: str | None = None,
                    page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=500)):
    q: dict[str, Any] = {}
    for k, v in (("station_id", station_id), ("severity", severity), ("metric", metric), ("status", status)):
        if v:
            q[k] = v
    if start or end:
        q["date"] = {}
        if start:
            q["date"]["$gte"] = datetime.fromisoformat(start)
        if end:
            q["date"]["$lte"] = datetime.fromisoformat(end)
    db = get_db()
    total = await db.anomalies.count_documents(q)
    rows = await db.anomalies.find(q).sort("date", -1).skip((page - 1) * page_size).to_list(page_size)
    return {"items": serialize(rows), "total": total, "page": page, "page_size": page_size}


@router.get("/anomalies/summary")
async def anomaly_summary(user=Depends(require("anomalies:read"))):
    db = get_db()
    by_sev = await db.anomalies.aggregate([{"$group": {"_id": "$severity", "n": {"$sum": 1}}}]).to_list(10)
    by_year = await db.anomalies.aggregate([{"$group": {"_id": {"y": {"$year": "$date"}, "s": "$severity"}, "n": {"$sum": 1}}},
                                            {"$sort": {"_id.y": 1}}]).to_list(1000)
    by_station = await db.anomalies.aggregate([{"$group": {"_id": "$station_id", "name": {"$first": "$station_name"},
                                                            "n": {"$sum": 1}}}, {"$sort": {"n": -1}}]).to_list(100)
    by_metric = await db.anomalies.aggregate([{"$group": {"_id": "$metric", "n": {"$sum": 1}}}]).to_list(10)
    return {"by_severity": {r["_id"]: r["n"] for r in by_sev},
            "by_year": [{"year": r["_id"]["y"], "severity": r["_id"]["s"], "count": r["n"]} for r in by_year],
            "by_station": [{"station_id": r["_id"], "station_name": r["name"], "count": r["n"]} for r in by_station],
            "by_metric": {r["_id"]: r["n"] for r in by_metric}}


@router.patch("/anomalies/{anomaly_id}")
async def update_anomaly(anomaly_id: str, body: AnomalyUpdate, user=Depends(require("anomalies:investigate"))):
    db = get_db()
    update: dict[str, Any] = {"$set": {"status": body.status, "reviewed_by": user["full_name"], "reviewed_at": utcnow()}}
    if body.note:
        update["$push"] = {"notes": {"by": user["full_name"], "at": utcnow(), "text": body.note}}
    res = await db.anomalies.update_one({"_id": oid(anomaly_id)}, update)
    if not res.matched_count:
        raise HTTPException(404, "Anomaly not found")
    return serialize(await db.anomalies.find_one({"_id": oid(anomaly_id)}))
