"""Authentication: registration, login, refresh rotation, logout, profile, password reset, history."""
from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response, status
from pydantic import BaseModel, Field, field_validator

from ..core.config import get_settings
from ..core.db import get_db, serialize, utcnow
from ..core.deps import CurrentUser, public_user
from ..core.security import (Email, Role, create_access_token, hash_password, hash_token, new_opaque_token,
                             validate_password_strength, verify_password)
from ..services.mailer import send_mail
from ..services.privacy import PRIVACY_VERSION, erase_user, export_user_data

router = APIRouter(prefix="/api/auth", tags=["auth"])
COOKIE = "es_refresh"


class RegisterIn(BaseModel):
    email: Email
    full_name: str = Field(min_length=2, max_length=100)
    password: str
    organization: str | None = Field(default=None, max_length=120)
    accept_privacy: bool = Field(description="The user accepted the privacy notice (GET /api/privacy)")

    @field_validator("accept_privacy")
    @classmethod
    def consent(cls, v: bool) -> bool:
        if not v:
            raise ValueError("You must accept the privacy notice to create an account")
        return v

    @field_validator("password")
    @classmethod
    def strong(cls, v: str) -> str:
        validate_password_strength(v)
        return v


class LoginIn(BaseModel):
    email: Email
    password: str = Field(min_length=1, max_length=256)
    remember: bool = False


class ProfileIn(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=100)
    organization: str | None = Field(default=None, max_length=120)
    job_title: str | None = Field(default=None, max_length=120)
    preferences: dict[str, Any] | None = None


class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str

    @field_validator("new_password")
    @classmethod
    def strong(cls, v: str) -> str:
        validate_password_strength(v)
        return v


class ForgotIn(BaseModel):
    email: Email


class ResetIn(BaseModel):
    token: str = Field(min_length=20)
    new_password: str

    @field_validator("new_password")
    @classmethod
    def strong(cls, v: str) -> str:
        validate_password_strength(v)
        return v


def _client(request: Request) -> dict:
    return {"ip": request.client.host if request.client else None, "user_agent": request.headers.get("user-agent", "")[:300]}


async def _issue_session(user: dict, request: Request, response: Response, remember: bool) -> dict:
    s = get_settings()
    session_id = uuid.uuid4().hex
    token, token_hash = new_opaque_token()
    days = s.refresh_token_days if remember else 1
    await get_db().refresh_tokens.insert_one({
        "token_hash": token_hash, "user_id": str(user["_id"]), "session_id": session_id, "revoked": False,
        "created_at": utcnow(), "expires_at": utcnow() + timedelta(days=days), "remember": remember, **_client(request)})
    response.set_cookie(COOKIE, token, httponly=True, secure=s.cookie_secure, samesite="lax", path="/api/auth",
                        max_age=days * 86400)
    access, expires_in = create_access_token(str(user["_id"]), user["role"], session_id)
    return {"access_token": access, "token_type": "bearer", "expires_in": expires_in, "user": public_user(user)}


@router.post("/register", status_code=201)
async def register(body: RegisterIn, request: Request, response: Response):
    db = get_db()
    email = body.email.lower()
    if await db.users.find_one({"email": email}):
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")
    user = {"email": email, "full_name": body.full_name.strip(), "password_hash": hash_password(body.password),
            "role": Role.ANALYST.value, "is_active": True, "organization": body.organization, "created_at": utcnow(),
            "failed_logins": 0, "preferences": {"theme": "dark", "notifications": {"in_app": True, "min_severity": "low"}},
            "privacy_accepted_at": utcnow(), "privacy_version": PRIVACY_VERSION}
    res = await db.users.insert_one(user)
    user["_id"] = res.inserted_id
    await db.audit_logs.insert_one({"at": utcnow(), "user_id": str(res.inserted_id), "user_email": email,
                                    "method": "POST", "path": "/api/auth/register", "status": 201, **_client(request)})
    return await _issue_session(user, request, response, remember=False)


@router.post("/login")
async def login(body: LoginIn, request: Request, response: Response):
    s = get_settings()
    db = get_db()
    email = body.email.lower()
    user = await db.users.find_one({"email": email})
    now = utcnow()
    record = {"email": email, "at": now, **_client(request)}
    if user and user.get("locked_until") and user["locked_until"] > now:
        await db.login_history.insert_one({**record, "user_id": str(user["_id"]), "success": False, "reason": "locked"})
        raise HTTPException(status.HTTP_423_LOCKED, "Account temporarily locked after repeated failed logins. Try later.")
    if not user or not verify_password(body.password, user["password_hash"]):
        if user:
            fails = user.get("failed_logins", 0) + 1
            update: dict[str, Any] = {"failed_logins": fails}
            if fails >= s.max_failed_logins:
                update.update({"locked_until": now + timedelta(minutes=s.lockout_minutes), "failed_logins": 0})
            await db.users.update_one({"_id": user["_id"]}, {"$set": update})
            await db.login_history.insert_one({**record, "user_id": str(user["_id"]), "success": False, "reason": "bad_password"})
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    if not user["is_active"]:
        await db.login_history.insert_one({**record, "user_id": str(user["_id"]), "success": False, "reason": "inactive"})
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Account is deactivated. Contact an administrator.")
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"failed_logins": 0, "locked_until": None, "last_login_at": now}})
    await db.login_history.insert_one({**record, "user_id": str(user["_id"]), "success": True})
    user["last_login_at"] = now
    return await _issue_session(user, request, response, body.remember)


@router.post("/refresh")
async def refresh(request: Request, response: Response):
    token = request.cookies.get(COOKIE)
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "No refresh token")
    db = get_db()
    doc = await db.refresh_tokens.find_one({"token_hash": hash_token(token)})
    if not doc or doc["expires_at"] < utcnow():
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired")
    if doc["revoked"]:
        # Reuse of a rotated token: revoke the whole session (possible theft).
        await db.refresh_tokens.update_many({"session_id": doc["session_id"]}, {"$set": {"revoked": True}})
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session revoked")
    from bson import ObjectId
    user = await db.users.find_one({"_id": ObjectId(doc["user_id"])})
    if not user or not user["is_active"]:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account inactive")
    # Rotate: mark old token used and issue a new one in the same session.
    await db.refresh_tokens.update_one({"_id": doc["_id"]}, {"$set": {"revoked": True, "rotated_at": utcnow()}})
    new_token, new_hash = new_opaque_token()
    await db.refresh_tokens.insert_one({**{k: v for k, v in doc.items() if k != "_id"}, "token_hash": new_hash,
                                        "revoked": False, "created_at": utcnow(), **_client(request)})
    s = get_settings()
    response.set_cookie(COOKIE, new_token, httponly=True, secure=s.cookie_secure, samesite="lax", path="/api/auth",
                        max_age=int((doc["expires_at"] - utcnow()).total_seconds()))
    access, expires_in = create_access_token(str(user["_id"]), user["role"], doc["session_id"])
    return {"access_token": access, "token_type": "bearer", "expires_in": expires_in, "user": public_user(user)}


@router.post("/logout")
async def logout(request: Request, response: Response):
    token = request.cookies.get(COOKIE)
    if token:
        db = get_db()
        doc = await db.refresh_tokens.find_one({"token_hash": hash_token(token)})
        if doc:
            await db.refresh_tokens.update_many({"session_id": doc["session_id"]}, {"$set": {"revoked": True}})
    response.delete_cookie(COOKIE, path="/api/auth")
    return {"ok": True}


@router.get("/me")
async def me(user: CurrentUser):
    return public_user(user)


@router.patch("/me")
async def update_me(body: ProfileIn, user: CurrentUser):
    update = body.model_dump(exclude_none=True)
    if "preferences" in update:
        allowed = {"theme", "notifications", "default_station", "sidebar_collapsed"}
        update["preferences"] = {**user.get("preferences", {}), **{k: v for k, v in update["preferences"].items() if k in allowed}}
    if update:
        await get_db().users.update_one({"_id": user["_id"]}, {"$set": update})
    return public_user(await get_db().users.find_one({"_id": user["_id"]}))


@router.post("/change-password")
async def change_password(body: ChangePasswordIn, user: CurrentUser):
    if not verify_password(body.current_password, user["password_hash"]):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is incorrect")
    db = get_db()
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"password_hash": hash_password(body.new_password),
                                                             "password_changed_at": utcnow()}})
    # End every other session.
    await db.refresh_tokens.update_many({"user_id": str(user["_id"]), "session_id": {"$ne": user.get("_session_id")}},
                                        {"$set": {"revoked": True}})
    return {"ok": True}


@router.post("/forgot-password")
async def forgot_password(body: ForgotIn):
    db = get_db()
    user = await db.users.find_one({"email": body.email.lower(), "is_active": True})
    if user:
        token, token_hash = new_opaque_token()
        s = get_settings()
        await db.password_resets.insert_one({"token_hash": token_hash, "user_id": str(user["_id"]), "used": False,
                                             "created_at": utcnow(),
                                             "expires_at": utcnow() + timedelta(minutes=s.password_reset_minutes)})
        send_mail(user["email"], "Reset your EarthScape password",
                  f"Hello {user['full_name']},\n\nUse this link within {s.password_reset_minutes} minutes to reset your "
                  f"password:\n{s.frontend_url}/reset-password?token={token}\n\nIf you did not request this, ignore this email.")
    # Same response whether or not the account exists (no account enumeration).
    return {"ok": True, "message": "If an account exists for that email, a reset link has been sent."}


@router.post("/reset-password")
async def reset_password(body: ResetIn):
    db = get_db()
    doc = await db.password_resets.find_one({"token_hash": hash_token(body.token)})
    if not doc or doc["used"] or doc["expires_at"] < utcnow():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Reset link is invalid or has expired")
    from bson import ObjectId
    await db.users.update_one({"_id": ObjectId(doc["user_id"])}, {"$set": {
        "password_hash": hash_password(body.new_password), "password_changed_at": utcnow(), "failed_logins": 0,
        "locked_until": None}})
    await db.password_resets.update_one({"_id": doc["_id"]}, {"$set": {"used": True}})
    await db.refresh_tokens.update_many({"user_id": doc["user_id"]}, {"$set": {"revoked": True}})
    return {"ok": True}


@router.get("/login-history")
async def login_history(user: CurrentUser, limit: int = 50):
    rows = await get_db().login_history.find({"user_id": str(user["_id"])}).sort("at", -1).to_list(min(limit, 200))
    return serialize(rows)


@router.get("/me/export")
async def export_me(user: CurrentUser):
    """Right of access / portability: every record held about the signed-in user, as a JSON download."""
    data = await export_user_data(user["_id"])
    return Response(content=data, media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="earthscape-my-data-{utcnow():%Y%m%d}.json"'})


class EraseIn(BaseModel):
    password: str = Field(min_length=1, max_length=256)
    confirm: str = Field(description='Type "ERASE MY ACCOUNT" to confirm')


@router.post("/me/erase")
async def erase_me(body: EraseIn, request: Request, response: Response, user: CurrentUser):
    """Right to erasure: anonymise the account and delete personal records. Irreversible."""
    if body.confirm != "ERASE MY ACCOUNT":
        raise HTTPException(422, 'Type "ERASE MY ACCOUNT" to confirm')
    if not verify_password(body.password, user["password_hash"]):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Password is incorrect")
    try:
        summary = await erase_user(user["_id"], by=user)
    except ValueError as e:
        raise HTTPException(409, str(e))
    response.delete_cookie(COOKIE, path="/api/auth")
    return {"ok": True, **summary}


@router.get("/sessions")
async def sessions(user: CurrentUser):
    rows = await get_db().refresh_tokens.find({"user_id": str(user["_id"]), "revoked": False,
                                               "expires_at": {"$gt": utcnow()}},
                                              {"token_hash": 0}).sort("created_at", -1).to_list(50)
    out = serialize(rows)
    for r in out:
        r["current"] = r["session_id"] == user.get("_session_id")
    return out
