"""User management (ADMIN only)."""
from __future__ import annotations

import secrets
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator

from ..core.config import get_settings
from ..core.db import get_db, oid, serialize, utcnow
from ..core.deps import public_user, require
from ..core.security import Email, hash_password, new_opaque_token, validate_password_strength
from ..services.mailer import send_mail

router = APIRouter(prefix="/api/users", tags=["users"])
Admin = Depends(require("users:manage"))


class UserCreate(BaseModel):
    email: Email
    full_name: str = Field(min_length=2, max_length=100)
    role: Literal["ADMIN", "ANALYST"] = "ANALYST"
    password: str | None = None
    organization: str | None = None
    job_title: str | None = None

    @field_validator("password")
    @classmethod
    def strong(cls, v):
        if v is not None:
            validate_password_strength(v)
        return v


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=100)
    role: Literal["ADMIN", "ANALYST"] | None = None
    is_active: bool | None = None
    organization: str | None = None
    job_title: str | None = None


@router.get("")
async def list_users(admin=Admin, q: str | None = None, role: str | None = None, active: bool | None = None,
                     page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100)):
    filt: dict = {}
    if q:
        filt["$or"] = [{"email": {"$regex": q, "$options": "i"}}, {"full_name": {"$regex": q, "$options": "i"}}]
    if role:
        filt["role"] = role
    if active is not None:
        filt["is_active"] = active
    db = get_db()
    total = await db.users.count_documents(filt)
    rows = await db.users.find(filt).sort("created_at", -1).skip((page - 1) * page_size).to_list(page_size)
    return {"items": [public_user(u) for u in rows], "total": total, "page": page, "page_size": page_size}


@router.post("", status_code=201)
async def create_user(body: UserCreate, admin=Admin):
    db = get_db()
    email = body.email.lower()
    if await db.users.find_one({"email": email}):
        raise HTTPException(409, "An account with this email already exists")
    invite = body.password is None
    password = body.password or secrets.token_urlsafe(24) + "aA1!"
    doc = {"email": email, "full_name": body.full_name, "role": body.role, "is_active": True,
           "password_hash": hash_password(password), "organization": body.organization, "job_title": body.job_title,
           "created_at": utcnow(), "created_by": admin["email"], "failed_logins": 0,
           "preferences": {"theme": "dark", "notifications": {"in_app": True, "min_severity": "low"}}}
    res = await db.users.insert_one(doc)
    doc["_id"] = res.inserted_id
    if invite:
        await _send_reset(doc, "Your EarthScape account", "An administrator created an account for you.")
    return public_user(doc)


@router.get("/{user_id}")
async def get_user(user_id: str, admin=Admin):
    db = get_db()
    u = await db.users.find_one({"_id": oid(user_id)})
    if not u:
        raise HTTPException(404, "User not found")
    activity = await db.audit_logs.find({"user_id": user_id}).sort("at", -1).to_list(30)
    logins = await db.login_history.find({"user_id": user_id}).sort("at", -1).to_list(20)
    return {**public_user(u), "activity": serialize(activity), "logins": serialize(logins)}


@router.patch("/{user_id}")
async def update_user(user_id: str, body: UserUpdate, admin=Admin):
    db = get_db()
    target = await db.users.find_one({"_id": oid(user_id)})
    if not target:
        raise HTTPException(404, "User not found")
    update = body.model_dump(exclude_none=True)
    if str(target["_id"]) == str(admin["_id"]) and (update.get("role") == "ANALYST" or update.get("is_active") is False):
        raise HTTPException(400, "You cannot demote or deactivate your own account")
    if target["role"] == "ADMIN" and (update.get("role") == "ANALYST" or update.get("is_active") is False):
        if await db.users.count_documents({"role": "ADMIN", "is_active": True}) <= 1:
            raise HTTPException(400, "At least one active administrator is required")
    if update:
        await db.users.update_one({"_id": target["_id"]}, {"$set": {**update, "updated_at": utcnow()}})
    if update.get("is_active") is False or "role" in update:
        await db.refresh_tokens.update_many({"user_id": user_id}, {"$set": {"revoked": True}})
    return public_user(await db.users.find_one({"_id": target["_id"]}))


async def _send_reset(user: dict, subject: str, intro: str) -> None:
    s = get_settings()
    token, token_hash = new_opaque_token()
    await get_db().password_resets.insert_one({"token_hash": token_hash, "user_id": str(user["_id"]), "used": False,
                                               "created_at": utcnow(), "expires_at": utcnow() + timedelta(hours=24)})
    send_mail(user["email"], subject, f"Hello {user['full_name']},\n\n{intro}\nSet your password within 24 hours:\n"
                                      f"{s.frontend_url}/reset-password?token={token}\n")


@router.post("/{user_id}/reset-credentials")
async def reset_credentials(user_id: str, admin=Admin):
    """Secure reset: revokes sessions, invalidates the password and emails a one-time reset link."""
    db = get_db()
    u = await db.users.find_one({"_id": oid(user_id)})
    if not u:
        raise HTTPException(404, "User not found")
    await db.users.update_one({"_id": u["_id"]}, {"$set": {"password_hash": hash_password(secrets.token_urlsafe(32) + "aA1!")}})
    await db.refresh_tokens.update_many({"user_id": user_id}, {"$set": {"revoked": True}})
    await _send_reset(u, "EarthScape password reset by administrator", "An administrator reset your credentials.")
    return {"ok": True, "message": f"Sessions revoked and a reset link was sent to {u['email']}"}


@router.post("/{user_id}/revoke-sessions")
async def revoke_sessions(user_id: str, admin=Admin):
    res = await get_db().refresh_tokens.update_many({"user_id": user_id, "revoked": False}, {"$set": {"revoked": True}})
    return {"revoked": res.modified_count}


@router.get("/{user_id}/datasets-access")
async def datasets_access(user_id: str, admin=Admin):
    rows = await get_db().datasets.find({"access.mode": "restricted", "access.user_ids": user_id},
                                        {"name": 1}).to_list(200)
    return serialize(rows)


