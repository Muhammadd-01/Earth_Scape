"""Compliance and reliability: privacy notice, account erasure by administrators, scheduled maintenance
windows (announced in advance), measured availability against the 99 % target, data retention."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, model_validator

from ..core.db import get_db, oid, serialize, utcnow
from ..core.deps import require
from ..services.privacy import erase_user, privacy_notice
from ..services.scheduler import apply_retention
from ..services.ws import manager

router = APIRouter(prefix="/api", tags=["compliance"])

UPTIME_TARGET = 99.0
BUCKET_MINUTES = 5
MIN_NOTICE_HOURS = 24


@router.get("/privacy")
async def privacy():
    """Public privacy notice (shown on the registration page)."""
    return await privacy_notice()


@router.post("/users/{user_id}/erase")
async def admin_erase(user_id: str, admin=Depends(require("users:manage"))):
    if user_id == str(admin["_id"]):
        raise HTTPException(409, "Use Settings → Privacy to erase your own account")
    try:
        return await erase_user(oid(user_id), by=admin)
    except ValueError as e:
        raise HTTPException(409, str(e))


# ------------------------------------------------------------------ maintenance windows
class MaintenanceIn(BaseModel):
    title: str = Field(min_length=3, max_length=120)
    message: str = Field(min_length=3, max_length=1000)
    starts_at: datetime
    ends_at: datetime
    impact: Literal["full_outage", "degraded", "read_only"] = "degraded"

    @model_validator(mode="after")
    def check(self):
        for f in ("starts_at", "ends_at"):
            v = getattr(self, f)
            if v.tzinfo is None:
                setattr(self, f, v.replace(tzinfo=timezone.utc))
        if self.ends_at <= self.starts_at:
            raise ValueError("The window must end after it starts")
        if self.ends_at - self.starts_at > timedelta(hours=24):
            raise ValueError("A maintenance window cannot exceed 24 hours")
        if self.starts_at < utcnow() + timedelta(hours=MIN_NOTICE_HOURS):
            raise ValueError(f"Maintenance must be announced at least {MIN_NOTICE_HOURS} hours in advance")
        return self


async def notify_all(title: str, message: str, severity: str = "info") -> int:
    db = get_db()
    users = await db.users.find({"is_active": True}, {"_id": 1}).to_list(5000)
    now = utcnow()
    docs = [{"user_id": str(u["_id"]), "title": title, "message": message, "severity": severity,
             "category": "maintenance", "read": False, "created_at": now} for u in users]
    if docs:
        await db.notifications.insert_many(docs)
        for d in docs:
            await manager.broadcast("notifications", "notification", serialize(d), user_id=d["user_id"])
    return len(docs)


def _window_public(w: dict) -> dict:
    d = serialize(w)
    now = utcnow()
    d["state"] = "active" if w["starts_at"] <= now < w["ends_at"] else ("upcoming" if now < w["starts_at"] else "completed")
    return d


@router.get("/maintenance")
async def maintenance(include_past: bool = False):
    """Public: upcoming and active windows (shown as a banner, including on the sign-in page)."""
    q = {"cancelled": {"$ne": True}} if include_past else {"cancelled": {"$ne": True}, "ends_at": {"$gt": utcnow()}}
    rows = await get_db().maintenance_windows.find(q).sort("starts_at", 1 if not include_past else -1).to_list(50)
    return [_window_public(w) for w in rows]


@router.post("/maintenance", status_code=201)
async def schedule_maintenance(body: MaintenanceIn, admin=Depends(require("settings:manage"))):
    doc = {**body.model_dump(), "created_at": utcnow(), "created_by": admin["email"], "reminded": False, "cancelled": False}
    res = await get_db().maintenance_windows.insert_one(doc)
    doc["_id"] = res.inserted_id
    when = f"{body.starts_at:%d %b %Y %H:%M} – {body.ends_at:%H:%M} UTC"
    doc["notified_users"] = await notify_all(f"Scheduled maintenance: {body.title}", f"{when}. {body.message}", "medium")
    await get_db().maintenance_windows.update_one({"_id": res.inserted_id}, {"$set": {"notified_users": doc["notified_users"]}})
    return _window_public(doc)


@router.delete("/maintenance/{window_id}")
async def cancel_maintenance(window_id: str, admin=Depends(require("settings:manage"))):
    w = await get_db().maintenance_windows.find_one({"_id": oid(window_id)})
    if not w or w.get("cancelled"):
        raise HTTPException(404, "Maintenance window not found")
    await get_db().maintenance_windows.update_one({"_id": w["_id"]}, {"$set": {"cancelled": True, "cancelled_by": admin["email"]}})
    await notify_all(f"Maintenance cancelled: {w['title']}", "The announced maintenance window will not take place.")
    return {"ok": True}


async def maintenance_reminders() -> int:
    """Called by the leader's scheduler: remind every user one hour before a window starts."""
    now = utcnow()
    n = 0
    async for w in get_db().maintenance_windows.find({"cancelled": {"$ne": True}, "reminded": False,
                                                      "starts_at": {"$lte": now + timedelta(hours=1), "$gt": now}}):
        await notify_all(f"Maintenance starts within the hour: {w['title']}", w["message"], "medium")
        await get_db().maintenance_windows.update_one({"_id": w["_id"]}, {"$set": {"reminded": True}})
        n += 1
    return n


# ------------------------------------------------------------------ availability
@router.get("/monitoring/availability")
async def availability(days: int = Query(30, ge=1, le=35), user=Depends(require("monitoring:read"))):
    """Measured availability of the API service from the 60-second health snapshots every live instance writes.
    A 5-minute period counts as *up* when at least one instance recorded a snapshot in it. Announced maintenance
    windows are excluded from the measurement period (standard SLA practice). No snapshots → no claim."""
    db = get_db()
    now = utcnow()
    first = await db.metrics_snapshots.find_one(sort=[("at", 1)])
    if not first:
        return {"target_percent": UPTIME_TARGET, "measured": False, "note": "No health snapshots recorded yet."}
    start = max(now - timedelta(days=days), first["at"])
    rows = await db.metrics_snapshots.aggregate([
        {"$match": {"at": {"$gte": start}}},
        {"$group": {"_id": {"$dateTrunc": {"date": "$at", "unit": "minute", "binSize": BUCKET_MINUTES}},
                    "instances": {"$addToSet": "$instance"}}},
        {"$sort": {"_id": 1}}]).to_list(20000)
    up = {r["_id"].replace(tzinfo=timezone.utc) if r["_id"].tzinfo is None else r["_id"] for r in rows}
    windows = await db.maintenance_windows.find({"cancelled": {"$ne": True}, "ends_at": {"$gt": start}, "starts_at": {"$lt": now}}).to_list(200)
    b0 = start.replace(second=0, microsecond=0, minute=start.minute - start.minute % BUCKET_MINUTES)
    expected = maint = 0
    down: list[dict] = []
    t = b0
    cur: dict | None = None
    while t + timedelta(minutes=BUCKET_MINUTES) <= now:
        in_maint = any(w["starts_at"] <= t < w["ends_at"] for w in windows)
        if in_maint:
            maint += 1
        else:
            expected += 1
            if t not in up:
                if cur and cur["end"] == t:
                    cur["end"] = t + timedelta(minutes=BUCKET_MINUTES)
                else:
                    cur = {"start": t, "end": t + timedelta(minutes=BUCKET_MINUTES)}
                    down.append(cur)
        t += timedelta(minutes=BUCKET_MINUTES)
    down_buckets = sum(int((d["end"] - d["start"]).total_seconds() // (BUCKET_MINUTES * 60)) for d in down)
    pct = round(100 * (expected - down_buckets) / expected, 3) if expected else None
    daily: dict[str, list[int]] = {}
    t = b0
    while t + timedelta(minutes=BUCKET_MINUTES) <= now:
        key = t.strftime("%Y-%m-%d")
        tot = daily.setdefault(key, [0, 0])
        if not any(w["starts_at"] <= t < w["ends_at"] for w in windows):
            tot[0] += 1
            tot[1] += t in up
        t += timedelta(minutes=BUCKET_MINUTES)
    return {
        "target_percent": UPTIME_TARGET, "measured": expected > 0, "availability_percent": pct,
        "meets_target": pct is not None and pct >= UPTIME_TARGET,
        "period": {"start": start, "end": now, "days_requested": days,
                   "days_measured": round((now - start).total_seconds() / 86400, 2)},
        "bucket_minutes": BUCKET_MINUTES, "expected_periods": expected, "down_periods": down_buckets,
        "maintenance_periods_excluded": maint,
        "incidents": [{"start": d["start"], "end": d["end"], "minutes": int((d["end"] - d["start"]).total_seconds() // 60)}
                      for d in down][-50:],
        "daily": [{"date": k, "availability_percent": round(100 * v[1] / v[0], 2) if v[0] else None} for k, v in daily.items()],
        "note": "Measured from this deployment's own health snapshots; a short measurement period is not evidence of long-term uptime.",
    }


# ------------------------------------------------------------------ retention
@router.get("/admin/retention")
async def retention_runs(admin=Depends(require("settings:manage"))):
    rows = await get_db().retention_runs.find().sort("at", -1).to_list(20)
    return serialize(rows)


@router.post("/admin/retention/run")
async def retention_run(admin=Depends(require("settings:manage"))):
    return {"removed": await apply_retention()}


# ------------------------------------------------------------------ cluster
@router.get("/monitoring/instances")
async def instances(user=Depends(require("monitoring:read"))):
    """Backend instances behind the load balancer, with the current leader (singleton services)."""
    from ..services import cluster
    rows = await get_db().instances.find().sort("last_seen", -1).to_list(50)
    cutoff = utcnow() - timedelta(seconds=cluster.INSTANCE_STALE_SECONDS)
    lock = await get_db().cluster_locks.find_one({"_id": "leader"})
    return {"this_instance": cluster.INSTANCE_ID, "leader": (lock or {}).get("holder"),
            "lease_expires": (lock or {}).get("expires"),
            "instances": [{**serialize({k: v for k, v in r.items() if k != "_id"}), "id": r["_id"],
                           "alive": r["last_seen"] >= cutoff} for r in rows]}
