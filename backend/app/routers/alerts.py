"""Alerts, alert rules (thresholds) and in-app notifications."""
from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, model_validator

from ..core.db import get_db, oid, serialize, utcnow
from ..core.deps import CurrentUser, has_permission, require
from ..services import alerts as engine

router = APIRouter(prefix="/api/alerts", tags=["alerts"])
notif_router = APIRouter(prefix="/api/notifications", tags=["notifications"])
Severity = Literal["info", "low", "medium", "high", "critical"]
Metric = Literal["tavg_c", "tmax_c", "tmin_c", "prcp_mm", "humidity_pct", "wind_ms", "pressure_hpa",
                 "anomaly", "job_failure", "ingestion_failure"]
SYSTEM_METRICS = {"job_failure", "ingestion_failure"}


class RuleIn(BaseModel):
    name: str = Field(min_length=3, max_length=120)
    description: str = Field(default="", max_length=500)
    metric: Metric
    operator: Literal["gt", "gte", "lt", "lte", "outside"] = "gt"
    threshold: float | None = None
    threshold_high: float | None = None
    station_id: str | None = None
    region: str | None = None
    severity: Severity = "medium"
    cooldown_minutes: int = Field(60, ge=0, le=10080)
    min_anomaly_severity: Severity = "high"
    scope: Literal["global", "personal"] = "personal"
    enabled: bool = True

    @model_validator(mode="after")
    def check(self):
        if self.metric in engine.NUMERIC_METRICS:
            if self.threshold is None:
                raise ValueError("threshold is required for measurement rules")
            if self.operator == "outside" and (self.threshold_high is None or self.threshold_high <= self.threshold):
                raise ValueError("'outside' needs threshold_high greater than threshold")
        return self


def _rule_visibility(user: dict) -> dict:
    if has_permission(user, "alerts:configure"):
        return {}
    return {"$or": [{"scope": "global"}, {"owner_id": str(user["_id"])}]}


def _can_edit(rule: dict, user: dict) -> bool:
    return has_permission(user, "alerts:configure") or (rule.get("scope") == "personal" and rule.get("owner_id") == str(user["_id"]))


@router.get("/rules")
async def list_rules(user=Depends(require("alerts:read"))):
    rows = await get_db().alert_rules.find(_rule_visibility(user)).sort("created_at", -1).to_list(500)
    out = serialize(rows)
    for r, raw in zip(out, rows):
        r["editable"] = _can_edit(raw, user)
    return out


@router.post("/rules", status_code=201)
async def create_rule(body: RuleIn, user=Depends(require("alerts:personal"))):
    is_admin = has_permission(user, "alerts:configure")
    if not is_admin and (body.scope == "global" or body.metric in SYSTEM_METRICS):
        raise HTTPException(403, "Analysts can only create personal measurement or anomaly rules")
    doc = {**body.model_dump(), "owner_id": str(user["_id"]), "owner_name": user["full_name"], "created_at": utcnow()}
    res = await get_db().alert_rules.insert_one(doc)
    engine.invalidate_rules()
    doc["_id"] = res.inserted_id
    return serialize(doc)


@router.put("/rules/{rule_id}")
async def update_rule(rule_id: str, body: RuleIn, user=Depends(require("alerts:personal"))):
    db = get_db()
    rule = await db.alert_rules.find_one({"_id": oid(rule_id)})
    if not rule:
        raise HTTPException(404, "Rule not found")
    if not _can_edit(rule, user):
        raise HTTPException(403, "You cannot modify this rule")
    if not has_permission(user, "alerts:configure") and (body.scope == "global" or body.metric in SYSTEM_METRICS):
        raise HTTPException(403, "Analysts can only manage personal measurement or anomaly rules")
    await db.alert_rules.update_one({"_id": rule["_id"]}, {"$set": {**body.model_dump(), "updated_at": utcnow()}})
    engine.invalidate_rules()
    return serialize(await db.alert_rules.find_one({"_id": rule["_id"]}))


@router.delete("/rules/{rule_id}")
async def delete_rule(rule_id: str, user=Depends(require("alerts:personal"))):
    db = get_db()
    rule = await db.alert_rules.find_one({"_id": oid(rule_id)})
    if not rule:
        raise HTTPException(404, "Rule not found")
    if not _can_edit(rule, user):
        raise HTTPException(403, "You cannot delete this rule")
    await db.alert_rules.delete_one({"_id": rule["_id"]})
    engine.invalidate_rules()
    return {"ok": True}


@router.post("/rules/{rule_id}/test")
async def test_rule(rule_id: str, user=Depends(require("alerts:personal"))):
    """Evaluate the rule against the latest real observation of its station (dry run, no alert)."""
    db = get_db()
    rule = await db.alert_rules.find_one({"_id": oid(rule_id)})
    if not rule or rule["metric"] not in engine.NUMERIC_METRICS:
        raise HTTPException(422, "Only measurement rules can be tested")
    q: dict[str, Any] = {"simulated": False, rule["metric"]: {"$ne": None}}
    if rule.get("station_id"):
        q["station_id"] = rule["station_id"]
    if rule.get("region"):
        q["region"] = rule["region"]
    obs = await db.observations.find_one(q, sort=[("date", -1)])
    if not obs:
        return {"evaluated": False, "reason": "No matching observation"}
    hit = engine.OPERATORS[rule["operator"]](float(obs[rule["metric"]]), rule)
    return {"evaluated": True, "would_trigger": hit, "observation": serialize({k: obs.get(k) for k in
            ("station_id", "station_name", "date", rule["metric"])})}


@router.get("")
async def list_alerts(user=Depends(require("alerts:read")), status: str | None = None, severity: str | None = None,
                      category: str | None = None, q: str | None = None,
                      page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=200)):
    filt: dict[str, Any] = {}
    if not has_permission(user, "monitoring:read"):
        filt["admin_only"] = {"$ne": True}
    for k, v in (("status", status), ("severity", severity), ("category", category)):
        if v:
            filt[k] = v
    if q:
        filt["title"] = {"$regex": q, "$options": "i"}
    db = get_db()
    total = await db.alerts.count_documents(filt)
    rows = await db.alerts.find(filt).sort("created_at", -1).skip((page - 1) * page_size).to_list(page_size)
    counts = await db.alerts.aggregate([{"$match": {k: v for k, v in filt.items() if k == "admin_only"}},
                                        {"$group": {"_id": "$status", "n": {"$sum": 1}}}]).to_list(5)
    return {"items": serialize(rows), "total": total, "page": page, "page_size": page_size,
            "counts": {c["_id"]: c["n"] for c in counts}}


class AlertAction(BaseModel):
    action: Literal["acknowledge", "resolve", "reopen", "assign"]
    assigned_to: str | None = None
    note: str | None = Field(default=None, max_length=1000)


@router.post("/{alert_id}/action")
async def alert_action(alert_id: str, body: AlertAction, user=Depends(require("alerts:read"))):
    db = get_db()
    alert = await db.alerts.find_one({"_id": oid(alert_id)})
    if not alert or (alert.get("admin_only") and not has_permission(user, "monitoring:read")):
        raise HTTPException(404, "Alert not found")
    now = utcnow()
    upd: dict[str, Any] = {}
    if body.action == "acknowledge":
        upd = {"status": "acknowledged", "acknowledged_at": now, "acknowledged_by": user["full_name"]}
    elif body.action == "resolve":
        upd = {"status": "resolved", "resolved_at": now, "resolved_by": user["full_name"]}
    elif body.action == "reopen":
        upd = {"status": "open", "resolved_at": None}
    elif body.action == "assign":
        if not has_permission(user, "alerts:configure"):
            raise HTTPException(403, "Only administrators can assign alerts")
        target = await db.users.find_one({"_id": oid(body.assigned_to or "")})
        if not target:
            raise HTTPException(404, "Assignee not found")
        upd = {"assigned_to": str(target["_id"]), "assigned_to_name": target["full_name"]}
    update: dict[str, Any] = {"$set": upd}
    update["$push"] = {"history": {"at": now, "by": user["full_name"], "action": body.action, "note": body.note}}
    await db.alerts.update_one({"_id": alert["_id"]}, update)
    return serialize(await db.alerts.find_one({"_id": alert["_id"]}))


# ------------------------------------------------------------ notifications

@notif_router.get("")
async def notifications(user: CurrentUser, unread_only: bool = False, limit: int = Query(30, ge=1, le=200)):
    q: dict[str, Any] = {"user_id": str(user["_id"])}
    if unread_only:
        q["read"] = False
    db = get_db()
    rows = await db.notifications.find(q).sort("created_at", -1).to_list(limit)
    unread = await db.notifications.count_documents({"user_id": str(user["_id"]), "read": False})
    return {"items": serialize(rows), "unread": unread}


@notif_router.post("/{notification_id}/read")
async def mark_read(notification_id: str, user: CurrentUser, read: bool = True):
    await get_db().notifications.update_one({"_id": oid(notification_id), "user_id": str(user["_id"])}, {"$set": {"read": read}})
    return {"ok": True}


@notif_router.post("/read-all")
async def mark_all(user: CurrentUser):
    res = await get_db().notifications.update_many({"user_id": str(user["_id"]), "read": False}, {"$set": {"read": True}})
    return {"updated": res.modified_count}
