"""Data protection: privacy notice, personal-data export (right of access) and account erasure (right to erasure).

Erasure anonymises rather than deletes the user document so that references from shared records (datasets,
jobs, models, audit entries) stay consistent, while every personal attribute is removed."""
from __future__ import annotations

import json
import secrets
from typing import Any

from bson import ObjectId

from ..core.db import get_db, serialize, utcnow
from ..core.security import hash_password
from .system_settings import get_system_settings

PRIVACY_VERSION = "2026-12"

PERSONAL_FIELDS = ("email", "full_name", "organization", "phone", "preferences", "avatar")


async def privacy_notice() -> dict[str, Any]:
    r = (await get_system_settings())["retention"]
    days = lambda v: "kept indefinitely" if not v else f"deleted after {v} days"  # noqa: E731
    return {
        "version": PRIVACY_VERSION,
        "controller": "EarthScape Climate Agency",
        "purpose": "Accounts exist to give staff and analysts role-based access to climate data, analytics and alerts.",
        "personal_data": ["name, email and organisation", "password hash (bcrypt; the password itself is never stored)",
                          "sign-in history: time, IP address, browser", "active sessions (hashed refresh tokens)",
                          "in-app notifications, support tickets and messages", "audit log of the actions you perform"],
        "climate_data": "Observation datasets are environmental, not personal, data. Datasets marked restricted are encrypted at rest.",
        "legal_basis": "Legitimate interest of the agency in operating a secure platform; consent recorded at registration.",
        "retention": {"sign-in history": days(r["login_history_days"]), "audit log": days(r["audit_logs_days"]),
                      "system event log": days(r["system_events_days"]), "read notifications": days(r["read_notifications_days"]),
                      "closed support tickets": days(r["closed_tickets_days"])},
        "security": ["TLS (HTTPS) between the browser and the server when deployed behind the Apache gateway",
                     "bcrypt password hashing, short-lived access tokens, rotating refresh tokens",
                     "Fernet (AES-128-CBC + HMAC-SHA256) encryption of backups and restricted datasets",
                     "role-based access control and an audit trail"],
        "your_rights": ["access and portability: Settings → Privacy → Download my data",
                        "rectification: edit your profile in Settings",
                        "erasure: Settings → Privacy → Erase my account (irreversible)",
                        "objection or questions: open a support ticket (category: account)"],
        "processors": "None. No data is sent to third-party services; email is written to a local outbox in development.",
    }


async def export_user_data(user_id: ObjectId) -> bytes:
    db = get_db()
    uid = str(user_id)
    user = await db.users.find_one({"_id": user_id}, {"password_hash": 0})
    out = {
        "exported_at": utcnow(), "privacy_version": PRIVACY_VERSION,
        "profile": user,
        "login_history": await db.login_history.find({"user_id": uid}).sort("at", -1).to_list(5000),
        "sessions": await db.refresh_tokens.find({"user_id": uid}, {"token_hash": 0}).to_list(500),
        "notifications": await db.notifications.find({"user_id": uid}).to_list(5000),
        "support_tickets": await db.tickets.find({"created_by": uid}).to_list(1000),
        "personal_alert_rules": await db.alert_rules.find({"owner_id": uid}).to_list(500),
        "reports": await db.reports.find({"created_by": uid}, {"content": 0}).to_list(1000),
        "audit_log": await db.audit_logs.find({"user_id": uid}).sort("at", -1).to_list(10000),
    }
    return json.dumps(serialize(out), default=str, indent=2).encode("utf-8")


async def erase_user(user_id: ObjectId, by: dict) -> dict[str, Any]:
    db = get_db()
    user = await db.users.find_one({"_id": user_id})
    if not user:
        raise ValueError("User not found")
    if user.get("erased_at"):
        raise ValueError("Account already erased")
    if user["role"] == "ADMIN" and await db.users.count_documents({"role": "ADMIN", "is_active": True, "erased_at": None}) <= 1:
        raise ValueError("The last active administrator cannot be erased")
    uid = str(user_id)
    alias = f"erased-{uid[-8:]}"
    await db.users.update_one({"_id": user_id}, {
        "$set": {"email": f"{alias}@erased.invalid", "full_name": "Erased user", "is_active": False, "erased_at": utcnow(),
                 "password_hash": hash_password(secrets.token_urlsafe(32)), "preferences": {}},
        "$unset": {f: "" for f in PERSONAL_FIELDS if f not in ("email", "full_name", "preferences")}})
    removed = {
        "sessions": (await db.refresh_tokens.delete_many({"user_id": uid})).deleted_count,
        "password_resets": (await db.password_resets.delete_many({"user_id": uid})).deleted_count,
        "login_history": (await db.login_history.delete_many({"user_id": uid})).deleted_count,
        "notifications": (await db.notifications.delete_many({"user_id": uid})).deleted_count,
        "personal_alert_rules": (await db.alert_rules.delete_many({"owner_id": uid, "scope": "personal"})).deleted_count,
    }
    # Shared records keep their reference but lose the personal details.
    await db.tickets.update_many({"created_by": uid}, {"$set": {"created_by_name": "Erased user", "created_by_email": None}})
    await db.tickets.update_many({"messages.author_id": uid}, {"$set": {"messages.$[m].author_name": "Erased user"}},
                                 array_filters=[{"m.author_id": uid}])
    await db.audit_logs.update_many({"user_id": uid}, {"$set": {"user_email": f"{alias}@erased.invalid", "ip": None, "user_agent": None}})
    await db.audit_logs.insert_one({"at": utcnow(), "user_id": str(by["_id"]), "user_email": by.get("email"), "method": "POST",
                                    "path": f"/privacy/erase/{uid}", "status": 200, "action": "account_erased"})
    return {"erased_user": uid, "removed": removed}
