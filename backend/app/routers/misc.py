"""Reports, support tickets, system monitoring, administration, settings, backups, audit log."""
from __future__ import annotations

import asyncio
from datetime import timedelta
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field

from ..core.db import get_db, next_sequence, oid, serialize, utcnow
from ..core.deps import CurrentUser, has_permission, require
from ..core.middleware import metrics
from ..services import backup as backup_svc
from ..services import monitoring as mon
from ..services import reports as rep
from ..services.ingestion import slugify
from ..services.storage import get_storage
from ..services.system_settings import get_system_settings, update_system_settings
from ..services.ws import manager

reports_router = APIRouter(prefix="/api/reports", tags=["reports"])
support_router = APIRouter(prefix="/api/support", tags=["support"])
monitoring_router = APIRouter(prefix="/api/monitoring", tags=["monitoring"])
admin_router = APIRouter(prefix="/api/admin", tags=["admin"])


# =============================================================== reports ===

class ReportIn(BaseModel):
    report_type: str
    format: Literal["pdf", "xlsx", "csv", "json", "parquet"] = "pdf"
    title: str | None = Field(default=None, max_length=150)
    start: str | None = None
    end: str | None = None
    station_ids: list[str] = []
    model_id: str | None = None


@reports_router.get("/types")
async def report_types(user=Depends(require("reports:read"))):
    return [{"type": k, "name": v} for k, v in rep.REPORT_TYPES.items()]


@reports_router.post("", status_code=201)
async def create_report(body: ReportIn, user=Depends(require("reports:create"))):
    if body.report_type not in rep.REPORT_TYPES:
        raise HTTPException(422, "Unknown report type")
    if body.report_type in ("processing", "ingestion") and not has_permission(user, "monitoring:read"):
        raise HTTPException(403, "Operational reports are restricted to administrators")
    try:
        doc = await rep.generate_report(body.report_type, body.format, body.model_dump(exclude={"report_type", "format"}), user)
    except rep.ReportUnavailable as e:
        raise HTTPException(422, str(e))
    return serialize(doc)


@reports_router.get("")
async def list_reports(user=Depends(require("reports:read")), page: int = Query(1, ge=1), page_size: int = Query(20, le=100)):
    q = {} if has_permission(user, "monitoring:read") else {"created_by": str(user["_id"])}
    db = get_db()
    total = await db.reports.count_documents(q)
    rows = await db.reports.find(q).sort("created_at", -1).skip((page - 1) * page_size).to_list(page_size)
    return {"items": serialize(rows), "total": total}


@reports_router.get("/{report_id}/download")
async def download_report(report_id: str, user=Depends(require("reports:read"))):
    r = await get_db().reports.find_one({"_id": oid(report_id)})
    if not r or (not has_permission(user, "monitoring:read") and r["created_by"] != str(user["_id"])):
        raise HTTPException(404, "Report not found")
    data = await asyncio.to_thread(get_storage().read_bytes, r["storage_path"])
    fname = f"{slugify(r['title'])}-{report_id[-6:]}.{r['format']}"
    return Response(data, media_type=rep.FORMATS[r["format"]], headers={"Content-Disposition": f'attachment; filename="{fname}"'})


@reports_router.delete("/{report_id}")
async def delete_report(report_id: str, user=Depends(require("reports:create"))):
    db = get_db()
    r = await db.reports.find_one({"_id": oid(report_id)})
    if not r or (not has_permission(user, "monitoring:read") and r["created_by"] != str(user["_id"])):
        raise HTTPException(404, "Report not found")
    try:
        await asyncio.to_thread(get_storage().delete, r["storage_path"])
    except Exception:
        pass
    await db.reports.delete_one({"_id": r["_id"]})
    return {"ok": True}


# =============================================================== support ===

TicketStatus = Literal["open", "in_progress", "waiting", "resolved", "closed"]


class TicketIn(BaseModel):
    subject: str = Field(min_length=5, max_length=150)
    category: Literal["technical_issue", "question", "feedback", "data_request", "bug", "account"]
    priority: Literal["low", "medium", "high", "urgent"] = "medium"
    description: str = Field(min_length=10, max_length=5000)


class MessageIn(BaseModel):
    body: str = Field(min_length=1, max_length=5000)
    internal: bool = False


class TicketUpdate(BaseModel):
    status: TicketStatus | None = None
    priority: Literal["low", "medium", "high", "urgent"] | None = None
    assigned_to: str | None = None


async def _ticket_for(ticket_id: str, user: dict) -> dict:
    t = await get_db().tickets.find_one({"_id": oid(ticket_id)})
    if not t or (not has_permission(user, "support:manage") and t["created_by"] != str(user["_id"])):
        raise HTTPException(404, "Ticket not found")
    return t


async def _notify_user(user_id: str, title: str, message: str) -> None:
    doc = {"user_id": user_id, "title": title, "message": message, "severity": "info", "category": "support",
           "read": False, "created_at": utcnow()}
    await get_db().notifications.insert_one(doc)
    await manager.broadcast("notifications", "notification", serialize(doc), user_id=user_id)


@support_router.post("/tickets", status_code=201)
async def create_ticket(body: TicketIn, user=Depends(require("support:create"))):
    now = utcnow()
    doc = {"number": await next_sequence("tickets"), "subject": body.subject, "category": body.category,
           "priority": body.priority, "status": "open", "created_by": str(user["_id"]), "created_by_name": user["full_name"],
           "created_by_email": user["email"], "assigned_to": None, "created_at": now, "updated_at": now,
           "messages": [{"author_id": str(user["_id"]), "author_name": user["full_name"], "body": body.description,
                         "at": now, "internal": False, "staff": False}],
           "history": [{"at": now, "by": user["full_name"], "change": "created"}]}
    res = await get_db().tickets.insert_one(doc)
    doc["_id"] = res.inserted_id
    for admin in await get_db().users.find({"role": "ADMIN", "is_active": True}).to_list(100):
        if str(admin["_id"]) != str(user["_id"]):
            await _notify_user(str(admin["_id"]), f"New support ticket #{doc['number']}", body.subject)
    return serialize(doc)


@support_router.get("/tickets")
async def list_tickets(user=Depends(require("support:create")), status: str | None = None, category: str | None = None,
                       priority: str | None = None, mine: bool = False, q: str | None = None,
                       page: int = Query(1, ge=1), page_size: int = Query(20, le=100)):
    filt: dict[str, Any] = {}
    if not has_permission(user, "support:manage") or mine:
        filt["created_by"] = str(user["_id"])
    for k, v in (("status", status), ("category", category), ("priority", priority)):
        if v:
            filt[k] = v
    if q:
        filt["subject"] = {"$regex": q, "$options": "i"}
    db = get_db()
    total = await db.tickets.count_documents(filt)
    rows = await db.tickets.find(filt, {"messages": 0}).sort("updated_at", -1).skip((page - 1) * page_size).to_list(page_size)
    counts = await db.tickets.aggregate([{"$match": {k: v for k, v in filt.items() if k == "created_by"}},
                                         {"$group": {"_id": "$status", "n": {"$sum": 1}}}]).to_list(10)
    return {"items": serialize(rows), "total": total, "counts": {c["_id"]: c["n"] for c in counts}}


@support_router.get("/tickets/{ticket_id}")
async def get_ticket(ticket_id: str, user=Depends(require("support:create"))):
    t = await _ticket_for(ticket_id, user)
    if not has_permission(user, "support:manage"):
        t["messages"] = [m for m in t["messages"] if not m.get("internal")]
    return serialize(t)


@support_router.post("/tickets/{ticket_id}/messages", status_code=201)
async def add_message(ticket_id: str, body: MessageIn, user=Depends(require("support:create"))):
    t = await _ticket_for(ticket_id, user)
    staff = has_permission(user, "support:manage")
    if body.internal and not staff:
        raise HTTPException(403, "Only staff can add internal notes")
    if t["status"] == "closed":
        raise HTTPException(409, "Ticket is closed")
    msg = {"author_id": str(user["_id"]), "author_name": user["full_name"], "body": body.body, "at": utcnow(),
           "internal": body.internal, "staff": staff}
    new_status = t["status"]
    if staff and not body.internal and t["status"] in ("open", "in_progress"):
        new_status = "waiting"
    elif not staff and t["status"] in ("waiting", "resolved"):
        new_status = "open"
    await get_db().tickets.update_one({"_id": t["_id"]}, {"$push": {"messages": msg}, "$set": {"updated_at": utcnow(), "status": new_status}})
    if staff and not body.internal:
        await _notify_user(t["created_by"], f"Reply on ticket #{t['number']}", body.body[:140])
    return serialize(await get_db().tickets.find_one({"_id": t["_id"]}))


@support_router.patch("/tickets/{ticket_id}")
async def update_ticket(ticket_id: str, body: TicketUpdate, user=Depends(require("support:create"))):
    t = await _ticket_for(ticket_id, user)
    staff = has_permission(user, "support:manage")
    upd = body.model_dump(exclude_none=True)
    if not staff:
        # Requesters may only close or reopen their own tickets.
        if set(upd) - {"status"} or upd.get("status") not in ("closed", "open"):
            raise HTTPException(403, "Only support staff can change priority, assignment or workflow status")
    if "assigned_to" in upd:
        a = await get_db().users.find_one({"_id": oid(upd["assigned_to"]), "role": "ADMIN"})
        if not a:
            raise HTTPException(404, "Assignee must be an administrator")
        upd["assigned_to_name"] = a["full_name"]
    hist = [{"at": utcnow(), "by": user["full_name"], "change": f"{k} → {v}"} for k, v in upd.items() if k != "assigned_to_name"]
    await get_db().tickets.update_one({"_id": t["_id"]}, {"$set": {**upd, "updated_at": utcnow()}, "$push": {"history": {"$each": hist}}})
    if staff and "status" in upd:
        await _notify_user(t["created_by"], f"Ticket #{t['number']} is now {upd['status'].replace('_', ' ')}", t["subject"])
    return serialize(await get_db().tickets.find_one({"_id": t["_id"]}))


# ============================================================ monitoring ===

@monitoring_router.get("/health")
async def health(user=Depends(require("monitoring:read"))):
    return await mon.health_summary()


@monitoring_router.get("/metrics")
async def metrics_now(user=Depends(require("monitoring:read")), window: int = Query(3600, ge=60, le=86400)):
    return {"api": metrics.summary(window), "resources": mon.resources()}


@monitoring_router.get("/history")
async def history(user=Depends(require("monitoring:read")), hours: int = Query(6, ge=1, le=168)):
    rows = await get_db().metrics_snapshots.find({"at": {"$gte": utcnow() - timedelta(hours=hours)}}, {"_id": 0}).sort("at", 1).to_list(20000)
    return serialize(rows)


@monitoring_router.get("/events")
async def events(user=Depends(require("monitoring:read")), level: str | None = None, limit: int = Query(100, le=500)):
    q = {"level": level} if level else {}
    return serialize(await get_db().system_events.find(q).sort("at", -1).to_list(limit))


@monitoring_router.get("/jobs")
async def job_history(user=Depends(require("monitoring:read"))):
    rows = await get_db().jobs.find({}, {"logs": 0, "input_paths": 0}).sort("created_at", -1).to_list(100)
    return serialize(rows)


# ================================================================= admin ===

@admin_router.get("/overview")
async def admin_overview(user=Depends(require("users:manage"))):
    db = get_db()
    week = utcnow() - timedelta(days=7)
    storage_usage = None
    try:
        storage_usage = await asyncio.to_thread(get_storage().usage, "")
    except Exception as e:
        storage_usage = {"error": str(e)}
    jobs = await db.jobs.aggregate([{"$group": {"_id": "$status", "n": {"$sum": 1},
                                                "avg": {"$avg": "$duration_seconds"}}}]).to_list(10)
    ds = await db.datasets.aggregate([{"$match": {"status": {"$ne": "deleted"}}},
                                      {"$group": {"_id": "$category", "n": {"$sum": 1}, "records": {"$sum": "$record_count"},
                                                  "bytes": {"$sum": "$file_size"}}}]).to_list(10)
    return {
        "users": {"total": await db.users.count_documents({}),
                  "active": await db.users.count_documents({"is_active": True}),
                  "active_last_7_days": await db.users.count_documents({"last_login_at": {"$gte": week}}),
                  "analysts": await db.users.count_documents({"role": "ANALYST"}),
                  "admins": await db.users.count_documents({"role": "ADMIN"}),
                  "active_sessions": len(await db.refresh_tokens.distinct("session_id", {"revoked": False, "expires_at": {"$gt": utcnow()}}))},
        "datasets": [{"category": d["_id"], "count": d["n"], "records": d["records"], "bytes": d["bytes"]} for d in ds],
        "storage": storage_usage,
        "jobs": {j["_id"]: {"count": j["n"], "avg_duration_s": round(j["avg"] or 0, 1)} for j in jobs},
        "failed_jobs": serialize(await db.jobs.find({"status": "failed"}, {"logs": 0}).sort("created_at", -1).to_list(5)),
        "health": (await mon.health_summary())["services"],
        "recent_activity": serialize(await db.audit_logs.find({}).sort("at", -1).to_list(15)),
    }


@admin_router.get("/audit")
async def audit(user=Depends(require("audit:read")), user_id: str | None = None, page: int = Query(1, ge=1),
                page_size: int = Query(50, le=200)):
    q = {"user_id": user_id} if user_id else {}
    db = get_db()
    total = await db.audit_logs.count_documents(q)
    rows = await db.audit_logs.find(q).sort("at", -1).skip((page - 1) * page_size).to_list(page_size)
    return {"items": serialize(rows), "total": total}


@admin_router.get("/settings")
async def read_settings(user=Depends(require("settings:manage"))):
    return await get_system_settings()


@admin_router.put("/settings")
async def write_settings(patch: dict[str, Any], user=Depends(require("settings:manage"))):
    return await update_system_settings(patch, user)


@admin_router.get("/backups")
async def backups(user=Depends(require("backups:manage"))):
    return serialize(await get_db().backups.find({}).sort("created_at", -1).to_list(50))


@admin_router.post("/backups", status_code=201)
async def create_backup(user=Depends(require("backups:manage"))):
    return serialize(await backup_svc.create_backup("manual", user))


@admin_router.post("/backups/{backup_id}/verify")
async def verify_backup(backup_id: str, user=Depends(require("backups:manage"))):
    b = await get_db().backups.find_one({"_id": oid(backup_id)})
    if not b:
        raise HTTPException(404, "Backup not found")
    res = await asyncio.to_thread(backup_svc.verify_backup, b["path"])
    return {"ok": res["ok"], "problems": res["problems"], "collections": res["manifest"]["collections"]}


class RestoreIn(BaseModel):
    collections: list[str] | None = None
    confirm: bool = False


@admin_router.post("/backups/{backup_id}/restore")
async def restore_backup(backup_id: str, body: RestoreIn, user=Depends(require("backups:manage"))):
    if not body.confirm:
        raise HTTPException(400, "Restoring overwrites current data; set confirm=true")
    b = await get_db().backups.find_one({"_id": oid(backup_id)})
    if not b:
        raise HTTPException(404, "Backup not found")
    try:
        res = await backup_svc.restore_backup(b["path"], body.collections)
    except ValueError as e:
        raise HTTPException(422, str(e))
    return res


@admin_router.get("/permissions")
async def permissions(user: CurrentUser):
    from ..core.security import ROLE_PERMISSIONS
    return {k: sorted(v) for k, v in ROLE_PERMISSIONS.items()}
