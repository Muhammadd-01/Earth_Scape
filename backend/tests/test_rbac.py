"""Role-based access control is enforced by the backend, not only hidden in the UI."""
import pytest

ADMIN_ONLY = [
    ("GET", "/api/users"),
    ("POST", "/api/users"),
    ("GET", "/api/admin/overview"),
    ("GET", "/api/admin/audit"),
    ("GET", "/api/admin/settings"),
    ("PUT", "/api/admin/settings"),
    ("GET", "/api/admin/backups"),
    ("POST", "/api/admin/backups"),
    ("GET", "/api/monitoring/health"),
    ("GET", "/api/monitoring/metrics"),
    ("POST", "/api/jobs"),
    ("POST", "/api/ml/train/impact"),
    ("POST", "/api/ml/anomalies/run"),
    ("POST", "/api/stream/simulator/start"),
    ("POST", "/api/stream/events"),
    ("GET", "/api/storage/browse"),
    ("DELETE", "/api/storage"),
    ("POST", "/api/maintenance"),
    ("GET", "/api/monitoring/availability"),
    ("POST", "/api/users/000000000000000000000000/erase"),
    ("GET", "/api/admin/retention"),
    ("POST", "/api/admin/retention/run"),
    ("POST", "/api/ml/schedule/run"),
    ("GET", "/api/monitoring/instances"),
]


@pytest.mark.parametrize("method,path", ADMIN_ONLY)
async def test_analyst_is_forbidden_from_admin_operations(client, analyst_h, method, path):
    r = await client.request(method, path, headers=analyst_h, json={})
    assert r.status_code == 403, f"{method} {path} -> {r.status_code}"


@pytest.mark.parametrize("method,path", ADMIN_ONLY[:6])
async def test_unauthenticated_requests_are_rejected(client, method, path):
    r = await client.request(method, path, json={})
    assert r.status_code == 401


async def test_analyst_upload_is_forbidden(client, analyst_h):
    r = await client.post("/api/datasets/upload", headers=analyst_h, files={"file": ("x.csv", b"a,b\n1,2\n", "text/csv")})
    assert r.status_code == 403


async def test_analyst_can_use_analytical_features(client, analyst_h, dataset):
    for path in ("/api/datasets", "/api/analytics/overview", "/api/analytics/explore", "/api/jobs", "/api/ml/models",
                 "/api/alerts", "/api/reports", "/api/support/tickets"):
        r = await client.get(path, headers=analyst_h)
        assert r.status_code == 200, f"{path} -> {r.status_code} {r.text[:200]}"


async def test_analyst_cannot_create_global_alert_rule(client, analyst_h):
    rule = {"name": "Global by analyst", "metric": "tavg_c", "operator": "gt", "threshold": 30, "scope": "global"}
    assert (await client.post("/api/alerts/rules", json=rule, headers=analyst_h)).status_code == 403
    rule["scope"] = "personal"
    assert (await client.post("/api/alerts/rules", json=rule, headers=analyst_h)).status_code == 201


async def test_admin_cannot_demote_self(client, admin_h):
    me = (await client.get("/api/auth/me", headers=admin_h)).json()
    r = await client.patch(f"/api/users/{me['id']}", json={"role": "ANALYST"}, headers=admin_h)
    assert r.status_code == 400


async def test_analyst_sees_only_own_tickets(client, admin_h, analyst_h):
    t = await client.post("/api/support/tickets", headers=admin_h, json={"subject": "Admin-only ticket", "category": "question",
                                                                        "description": "Visible to staff only."})
    assert t.status_code == 201
    mine = (await client.get("/api/support/tickets", headers=analyst_h)).json()
    assert all(x["id"] != t.json()["id"] for x in mine["items"])
    assert (await client.get(f"/api/support/tickets/{t.json()['id']}", headers=analyst_h)).status_code == 404
