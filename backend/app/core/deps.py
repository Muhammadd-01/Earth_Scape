"""FastAPI dependencies: authentication and permission-based authorisation."""
from __future__ import annotations

from typing import Annotated, Any

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .config import get_settings
from .db import get_db, oid
from .security import ROLE_PERMISSIONS, decode_access_token

bearer = HTTPBearer(auto_error=False)


async def user_from_token(token: str) -> dict:
    try:
        payload = decode_access_token(token)
    except jwt.ExpiredSignatureError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired", headers={"WWW-Authenticate": "Bearer"})
    except jwt.InvalidTokenError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token", headers={"WWW-Authenticate": "Bearer"})
    user = await get_db().users.find_one({"_id": oid(payload["sub"])})
    if not user or not user.get("is_active"):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account inactive or not found")
    # The session must still exist (logout / admin revocation invalidates outstanding access tokens).
    sid = payload.get("sid")
    if sid and not await get_db().refresh_tokens.find_one({"session_id": sid, "revoked": False}):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session ended")
    user["_session_id"] = sid
    return user


async def get_current_user(
    request: Request, creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]
) -> dict:
    if creds is None or creds.scheme.lower() != "bearer":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated", headers={"WWW-Authenticate": "Bearer"})
    user = await user_from_token(creds.credentials)
    request.state.user = user
    return user


CurrentUser = Annotated[dict, Depends(get_current_user)]


def has_permission(user: dict, permission: str) -> bool:
    return permission in ROLE_PERMISSIONS.get(user.get("role", ""), set())


def require(*permissions: str):
    """Dependency factory: the user must hold every listed permission."""

    async def checker(user: CurrentUser) -> dict:
        missing = [p for p in permissions if not has_permission(user, p)]
        if missing:
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Missing permission: {', '.join(missing)}")
        return user

    return checker


def public_user(user: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(user["_id"]),
        "email": user["email"],
        "full_name": user["full_name"],
        "role": user["role"],
        "is_active": user["is_active"],
        "organization": user.get("organization"),
        "job_title": user.get("job_title"),
        "created_at": user.get("created_at"),
        "last_login_at": user.get("last_login_at"),
        "preferences": user.get("preferences", {}),
        "permissions": sorted(ROLE_PERMISSIONS.get(user["role"], set())),
        "session_idle_minutes": get_settings().session_idle_minutes,
    }
