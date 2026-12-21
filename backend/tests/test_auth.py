"""Authentication: login, JWT, refresh rotation and reuse detection, logout, registration, lockout, reset."""
import email
import email.policy
import re
from pathlib import Path

from app.core.config import get_settings

from .conftest import ADMIN, ANALYST, login


async def test_health_is_public(client):
    r = await client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] in ("ok", "degraded")


async def test_login_success_returns_user_and_sets_refresh_cookie(client):
    r = await client.post("/api/auth/login", json={"email": ADMIN[0], "password": ADMIN[1]})
    assert r.status_code == 200
    body = r.json()
    assert body["user"]["role"] == "ADMIN"
    assert "password_hash" not in body["user"]
    assert "es_refresh" in r.headers.get("set-cookie", "")
    assert "httponly" in r.headers["set-cookie"].lower()


async def test_login_wrong_password_is_generic_401(client):
    r = await client.post("/api/auth/login", json={"email": ANALYST[0], "password": "wrong-password"})
    assert r.status_code == 401
    assert r.json()["detail"] == "Invalid email or password"
    r2 = await client.post("/api/auth/login", json={"email": "nobody@earthscape.local", "password": "x"})
    assert r2.status_code == 401 and r2.json()["detail"] == r.json()["detail"]


async def test_me_requires_token(client, analyst_h):
    assert (await client.get("/api/auth/me")).status_code == 401
    assert (await client.get("/api/auth/me", headers={"Authorization": "Bearer not-a-jwt"})).status_code == 401
    r = await client.get("/api/auth/me", headers=analyst_h)
    assert r.status_code == 200 and r.json()["role"] == "ANALYST"
    assert "users:manage" not in r.json()["permissions"]


async def test_refresh_rotation_and_reuse_detection(client):
    client.cookies.clear()
    r = await client.post("/api/auth/login", json={"email": ANALYST[0], "password": ANALYST[1], "remember": True})
    first = r.cookies.get("es_refresh") or client.cookies.get("es_refresh")
    assert first
    r = await client.post("/api/auth/refresh")
    assert r.status_code == 200, r.text
    second = client.cookies.get("es_refresh")
    assert second and second != first
    # Replaying the rotated-out token is treated as theft: the whole session is revoked.
    client.cookies.set("es_refresh", first, path="/api/auth")
    r = await client.post("/api/auth/refresh")
    assert r.status_code == 401
    client.cookies.set("es_refresh", second, path="/api/auth")
    assert (await client.post("/api/auth/refresh")).status_code == 401
    client.cookies.clear()


async def test_logout_revokes_session(client):
    client.cookies.clear()
    h = await login(client, ANALYST)
    assert (await client.post("/api/auth/logout", headers=h)).status_code == 200
    assert (await client.get("/api/auth/me", headers=h)).status_code == 401
    assert (await client.post("/api/auth/refresh")).status_code == 401
    client.cookies.clear()


async def test_register_creates_analyst_and_enforces_password_policy(client):
    weak = await client.post("/api/auth/register", json={"email": "weak@test.local", "full_name": "Weak", "password": "short"})
    assert weak.status_code == 422
    r = await client.post("/api/auth/register", json={"email": "New.User@Test.local", "full_name": "New User",
                                                      "password": "Str0ng!Passw0rd", "accept_privacy": True})
    assert r.status_code == 201, r.text
    assert r.json()["user"]["role"] == "ANALYST"
    assert r.json()["user"]["email"] == "new.user@test.local"
    dup = await client.post("/api/auth/register", json={"email": "new.user@test.local", "full_name": "Again", "password": "Str0ng!Passw0rd", "accept_privacy": True})
    assert dup.status_code == 409
    client.cookies.clear()


async def test_lockout_after_repeated_failures(client, db):
    await client.post("/api/auth/register", json={"email": "lock@test.local", "full_name": "Lock Me", "password": "Str0ng!Passw0rd", "accept_privacy": True})
    client.cookies.clear()
    for _ in range(get_settings().max_failed_logins):
        await client.post("/api/auth/login", json={"email": "lock@test.local", "password": "bad"})
    r = await client.post("/api/auth/login", json={"email": "lock@test.local", "password": "Str0ng!Passw0rd", "accept_privacy": True})
    assert r.status_code in (401, 423)
    assert await db.login_history.count_documents({"email": "lock@test.local", "reason": "locked"}) >= 1


async def test_password_reset_flow_via_outbox(client):
    await client.post("/api/auth/register", json={"email": "reset@test.local", "full_name": "Reset Me", "password": "Str0ng!Passw0rd", "accept_privacy": True})
    client.cookies.clear()
    r = await client.post("/api/auth/forgot-password", json={"email": "reset@test.local"})
    assert r.status_code == 200
    # Same response for unknown accounts (no user enumeration).
    r2 = await client.post("/api/auth/forgot-password", json={"email": "ghost@test.local"})
    assert r2.json()["message"] == r.json()["message"]
    mails = sorted(Path(get_settings().mail_outbox_dir).glob("*.eml"), key=lambda p: p.stat().st_mtime)
    msg = email.message_from_bytes(mails[-1].read_bytes(), policy=email.policy.default)
    assert msg["To"] == "reset@test.local"
    text = msg.get_body(preferencelist=("plain",)).get_content()
    token = re.search(r"token=([A-Za-z0-9_\-]+)", text).group(1)
    r = await client.post("/api/auth/reset-password", json={"token": token, "new_password": "N3w!Password99"})
    assert r.status_code == 200, r.text
    assert (await client.post("/api/auth/reset-password", json={"token": token, "new_password": "N3w!Password98"})).status_code == 400
    ok = await client.post("/api/auth/login", json={"email": "reset@test.local", "password": "N3w!Password99"})
    assert ok.status_code == 200
    client.cookies.clear()
