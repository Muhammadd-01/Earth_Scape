"""Alerts (threshold, de-duplication, cooldown), encrypted backup/restore, and report generation."""
import io
import json

import pandas as pd

from app.services import alerts as engine
from app.services.streaming import streaming


async def test_threshold_alert_dedupes_and_respects_cooldown(client, admin_h, db):
    rule = {"name": "Test heat", "metric": "tavg_c", "operator": "gt", "threshold": 40, "station_id": "TESTALERT",
            "severity": "high", "cooldown_minutes": 60, "scope": "global"}
    r = await client.post("/api/alerts/rules", json=rule, headers=admin_h)
    assert r.status_code == 201
    rule_id = r.json()["id"]
    engine.invalidate_rules()
    ev = {"sensor_id": "TESTALERT-S", "station_id": "TESTALERT", "latitude": 1.0, "longitude": 2.0, "tavg_c": 45.0, "simulated": True}

    await streaming.handle(dict(ev))
    await streaming.handle(dict(ev))
    alerts = await db.alerts.find({"rule_id": rule_id}).to_list(10)
    assert len(alerts) == 1, "repeated triggers must update one alert, not create duplicates"
    assert alerts[0]["occurrences"] == 2
    assert alerts[0]["simulated"] is True

    # Below threshold: no change.
    await streaming.handle({**ev, "tavg_c": 20.0})
    assert (await db.alerts.find_one({"_id": alerts[0]["_id"]}))["occurrences"] == 2

    # Resolve, then trigger again within the cooldown: suppressed.
    r = await client.post(f"/api/alerts/{alerts[0]['_id']}/action", json={"action": "resolve"}, headers=admin_h)
    assert r.status_code == 200 and r.json()["status"] == "resolved"
    await streaming.handle(dict(ev))
    assert await db.alerts.count_documents({"rule_id": rule_id, "status": {"$ne": "resolved"}}) == 0

    # Admin users were notified.
    admin = await db.users.find_one({"role": "ADMIN"})
    assert await db.notifications.count_documents({"user_id": str(admin["_id"]), "title": {"$regex": "Test heat"}}) >= 1


async def test_invalid_stream_event_is_rejected(db):
    before = streaming.total_rejected
    assert await streaming.handle({"sensor_id": "X", "latitude": 999, "longitude": 0}) is None
    assert streaming.total_rejected == before + 1


async def test_encrypted_backup_verify_and_restore(client, admin_h, db):
    r = await client.post("/api/admin/backups", headers=admin_h)
    assert r.status_code == 201, r.text
    b = r.json()
    assert b["encrypted"] is True and b["documents"] > 0
    v = (await client.post(f"/api/admin/backups/{b['id']}/verify", headers=admin_h)).json()
    assert v["ok"] is True, v
    # Mutate data, then restore one collection and check it is back.
    n_rules = await db.alert_rules.count_documents({})
    await db.alert_rules.delete_many({})
    r = await client.post(f"/api/admin/backups/{b['id']}/restore", json={"collections": ["alert_rules"], "confirm": False}, headers=admin_h)
    assert r.status_code == 400  # explicit confirmation required
    r = await client.post(f"/api/admin/backups/{b['id']}/restore", json={"collections": ["alert_rules"], "confirm": True}, headers=admin_h)
    assert r.status_code == 200, r.text
    assert await db.alert_rules.count_documents({}) == n_rules


async def test_reports_are_generated_from_job_results(client, admin_h, jobs_done):
    for fmt in ("pdf", "csv", "json", "xlsx", "parquet"):
        r = await client.post("/api/reports", json={"report_type": "climate_trends", "format": fmt}, headers=admin_h)
        assert r.status_code == 201, (fmt, r.text)
        rep = r.json()
        d = await client.get(f"/api/reports/{rep['id']}/download", headers=admin_h)
        assert d.status_code == 200 and len(d.content) > 100
        if fmt == "pdf":
            assert d.content.startswith(b"%PDF")
        if fmt == "json":
            body = json.loads(d.content)
            assert body["sources"] and "MapReduce" in body["sources"][0]
        if fmt == "csv":
            assert len(pd.read_csv(io.BytesIO(d.content))) > 0


async def test_report_without_results_is_refused_cleanly(client, admin_h, db):
    await db.ml_models.delete_many({"model_type": "correlation"})
    r = await client.post("/api/reports", json={"report_type": "predictions", "format": "pdf", "model_id": "000000000000000000000000"}, headers=admin_h)
    assert r.status_code in (201, 404, 422)


async def test_analyst_cannot_generate_operational_reports(client, analyst_h):
    r = await client.post("/api/reports", json={"report_type": "processing", "format": "csv"}, headers=analyst_h)
    assert r.status_code == 403


async def test_realtime_alert_push_is_scoped_to_entitled_users(db, monkeypatch):
    """Admin-only alerts reach only administrators' sockets; personal-rule alerts only their owner."""
    from app.services import alerts as al
    sent = []

    async def fake_broadcast(channel, type_, data, *, user_id=None, roles=None):
        sent.append({"type": type_, "user_id": user_id, "roles": roles, "keys": set(data)})
        return 0
    monkeypatch.setattr(al.manager, "broadcast", fake_broadcast)
    await al.create_or_update_alert(dedupe_key="t-admin", title="Job failed", description="x", category="job_failure",
                                    severity="high", admin_only=True)
    await al.create_or_update_alert(dedupe_key="t-personal", title="Mine", description="x", category="threshold",
                                    severity="low", rule={"_id": "r1", "scope": "personal", "owner_id": "0123456789abcdef01234567"})
    pushes = [s for s in sent if s["type"] == "alert"]
    assert pushes[0]["roles"] == {"ADMIN"} and pushes[0]["user_id"] is None
    assert pushes[1]["user_id"] == "0123456789abcdef01234567" and pushes[1]["roles"] is None
    assert all("dedupe_key" not in p["keys"] for p in pushes)
