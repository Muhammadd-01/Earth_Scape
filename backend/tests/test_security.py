"""Panel hardening: cross-site request blocking, body size cap, security headers, idle-session setting."""
from app.core.config import get_settings


async def test_cross_site_state_change_is_blocked(client, admin_h):
    r = await client.post("/api/auth/refresh", headers={"Origin": "https://evil.example"})
    assert r.status_code == 403 and "another website" in r.json()["detail"]
    r = await client.post("/api/support/tickets", json={}, headers={**admin_h, "Origin": "null"})
    assert r.status_code == 403


async def test_same_site_and_configured_origins_are_allowed(client, admin_h):
    me = await client.patch("/api/auth/me", json={"job_title": "Analyst lead"},
                            headers={**admin_h, "Origin": "http://testserver"})
    assert me.status_code == 200
    me = await client.patch("/api/auth/me", json={"job_title": "Analyst lead"},
                            headers={**admin_h, "Origin": get_settings().cors_origins[0]})
    assert me.status_code == 200


async def test_oversized_json_body_is_rejected(client, admin_h):
    big = "x" * (get_settings().max_json_body_kb * 1024 + 10)
    r = await client.patch("/api/auth/me", content=f'{{"job_title":"{big}"}}',
                           headers={**admin_h, "Content-Type": "application/json"})
    assert r.status_code == 413


async def test_security_headers_and_no_store_on_api(client, admin_h):
    r = await client.get("/api/auth/me", headers=admin_h)
    h = r.headers
    assert h["cache-control"] == "no-store"
    assert "frame-ancestors 'none'" in h["content-security-policy"]
    assert h["x-frame-options"] == "DENY" and h["x-content-type-options"] == "nosniff"
    assert "camera=()" in h["permissions-policy"]
    assert h["cross-origin-opener-policy"] == "same-origin"
    assert r.json()["session_idle_minutes"] == get_settings().session_idle_minutes


async def test_errors_never_leak_internals(client, admin_h):
    r = await client.get("/api/analytics/does-not-exist", headers=admin_h)
    assert r.status_code == 404
    assert "Traceback" not in r.text and "File \"" not in r.text
