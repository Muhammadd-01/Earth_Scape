"""Password hashing (bcrypt), JWT access tokens, opaque refresh/reset tokens and RBAC permissions."""
from __future__ import annotations

import hashlib
import re
import secrets
from datetime import timedelta
from enum import Enum

import bcrypt
import jwt

from .config import get_settings
from .db import utcnow


class Role(str, Enum):
    ADMIN = "ADMIN"
    ANALYST = "ANALYST"


# Permission catalogue. The backend checks these on every protected endpoint; the frontend only
# uses them to decide what to show.
ANALYST_PERMISSIONS = {
    "datasets:read", "data:explore", "data:export",
    "jobs:read", "analytics:run",
    "ml:read", "predictions:run",
    "anomalies:read", "anomalies:investigate",
    "reports:create", "reports:read",
    "alerts:read", "alerts:personal",
    "support:create",
    "stream:read",
    "profile:manage",
}
ADMIN_ONLY_PERMISSIONS = {
    "users:manage", "roles:manage",
    "datasets:manage", "ingestion:configure",
    "jobs:execute", "ml:manage",
    "alerts:configure", "monitoring:read",
    "settings:manage", "support:manage",
    "stream:control", "backups:manage", "audit:read",
}
ROLE_PERMISSIONS: dict[str, set[str]] = {
    Role.ANALYST.value: ANALYST_PERMISSIONS,
    Role.ADMIN.value: ANALYST_PERMISSIONS | ADMIN_ONLY_PERMISSIONS,
}

PASSWORD_RULE = re.compile(r"^(?=.*[a-z])(?=.*[A-Z])(?=.*\d)(?=.*[^A-Za-z0-9]).{10,128}$")
PASSWORD_HELP = "At least 10 characters with upper- and lower-case letters, a digit and a symbol."


def validate_password_strength(password: str) -> None:
    if not PASSWORD_RULE.match(password):
        raise ValueError(PASSWORD_HELP)


def hash_password(password: str) -> str:
    # bcrypt only uses the first 72 bytes; pre-hash so long passphrases keep full entropy.
    digest = hashlib.sha256(password.encode()).hexdigest().encode()
    return bcrypt.hashpw(digest, bcrypt.gensalt(rounds=12)).decode()


def verify_password(password: str, hashed: str) -> bool:
    digest = hashlib.sha256(password.encode()).hexdigest().encode()
    try:
        return bcrypt.checkpw(digest, hashed.encode())
    except ValueError:
        return False


def create_access_token(user_id: str, role: str, session_id: str) -> tuple[str, int]:
    s = get_settings()
    now = utcnow()
    exp = now + timedelta(minutes=s.access_token_minutes)
    payload = {"sub": user_id, "role": role, "sid": session_id, "iat": int(now.timestamp()),
               "exp": int(exp.timestamp()), "type": "access", "iss": "earthscape"}
    return jwt.encode(payload, s.jwt_secret, algorithm=s.jwt_algorithm), s.access_token_minutes * 60


def decode_access_token(token: str) -> dict:
    s = get_settings()
    payload = jwt.decode(token, s.jwt_secret, algorithms=[s.jwt_algorithm], issuer="earthscape",
                         options={"require": ["exp", "sub", "type"]})
    if payload.get("type") != "access":
        raise jwt.InvalidTokenError("wrong token type")
    return payload


def new_opaque_token() -> tuple[str, str]:
    """Return (token, sha256 hash). Only the hash is stored."""
    token = secrets.token_urlsafe(48)
    return token, hash_token(token)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


# Email addresses: syntax check only (deliverability checks would reject internal domains such as
# `.local` used by on-premises agency directories).
_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+'-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$")


def _check_email(value: str) -> str:
    value = value.strip().lower()
    if len(value) > 254 or not _EMAIL_RE.match(value):
        raise ValueError("Enter a valid email address")
    return value


from typing import Annotated  # noqa: E402

from pydantic import AfterValidator  # noqa: E402

Email = Annotated[str, AfterValidator(_check_email)]
