"""SRS non-functional requirements: data protection, reliability (maintenance + measured uptime),
scheduled model refresh, and the multi-instance (horizontal scaling) primitives."""
from datetime import timedelta

import pytest

from app.core.db import get_db, utcnow
from app.services import cluster
from app.services.scheduler import apply_retention, promotion_decision
from tests.conftest import login, synthetic_csv, wait_for

PW = "Str0ng!Passw0rd"


async def _register(client, email):
    r = await client.post("/api/auth/register", json={"email": email, "full_name": "Privacy Test", "password": PW, "accept_privacy": True})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def test_registration_requires_privacy_consent(client):
    base = {"email": "consent@test.local", "full_name": "No Consent", "password": PW}
    assert (await client.post("/api/auth/register", json=base)).status_code == 422
    assert (await client.post("/api/auth/register", json={**base, "accept_privacy": False})).status_code == 422
    notice = (await client.get("/api/privacy")).json()
    assert notice["version"] and "retention" in notice and notice["your_rights"]


async def test_personal_data_export_contains_records_but_no_secrets(client):
    await _register(client, "export@test.local")
    h = await login(client, ("export@test.local", PW))
    r = await client.get("/api/auth/me/export", headers=h)
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    data = r.json()
    assert data["profile"]["email"] == "export@test.local"
    assert "password_hash" not in data["profile"]
    assert data["login_history"] and all("token_hash" not in s for s in data["sessions"])


async def test_account_erasure_anonymises_and_blocks_login(client):
    h = await _register(client, "erase@test.local")
    bad = await client.post("/api/auth/me/erase", headers=h, json={"password": PW, "confirm": "yes"})
    assert bad.status_code == 422
    r = await client.post("/api/auth/me/erase", headers=h, json={"password": PW, "confirm": "ERASE MY ACCOUNT"})
    assert r.status_code == 200, r.text
    u = await get_db().users.find_one({"_id": __import__("bson").ObjectId(r.json()["erased_user"])})
    assert u["email"].endswith("@erased.invalid") and u["full_name"] == "Erased user" and not u["is_active"]
    assert await get_db().login_history.count_documents({"user_id": r.json()["erased_user"]}) == 0
    login_again = await client.post("/api/auth/login", json={"email": "erase@test.local", "password": PW})
    assert login_again.status_code == 401


async def test_last_admin_cannot_be_erased(client, admin_h):
    from app.services.privacy import erase_user
    admins = await get_db().users.find({"role": "ADMIN", "is_active": True, "erased_at": None}).to_list(10)
    if len(admins) == 1:
        with pytest.raises(ValueError):
            await erase_user(admins[0]["_id"], by=admins[0])


async def test_maintenance_must_be_announced_in_advance_and_notifies_users(client, admin_h, analyst_h):
    start = utcnow() + timedelta(hours=30)
    body = {"title": "HDFS upgrade", "message": "Uploads paused", "starts_at": start.isoformat(),
            "ends_at": (start + timedelta(hours=2)).isoformat(), "impact": "degraded"}
    assert (await client.post("/api/maintenance", headers=analyst_h, json=body)).status_code == 403
    soon = {**body, "starts_at": (utcnow() + timedelta(hours=2)).isoformat(), "ends_at": (utcnow() + timedelta(hours=3)).isoformat()}
    assert (await client.post("/api/maintenance", headers=admin_h, json=soon)).status_code == 422
    r = await client.post("/api/maintenance", headers=admin_h, json=body)
    assert r.status_code == 201, r.text
    assert r.json()["notified_users"] >= 2 and r.json()["state"] == "upcoming"
    public = (await client.get("/api/maintenance")).json()
    assert any(w["title"] == "HDFS upgrade" for w in public)
    notes = (await client.get("/api/notifications", headers=analyst_h)).json()["items"]
    assert any("HDFS upgrade" in n["title"] for n in notes)


async def test_availability_is_measured_from_snapshots_and_excludes_maintenance(client, admin_h):
    db = get_db()
    await db.metrics_snapshots.delete_many({})
    await db.maintenance_windows.delete_many({})
    now = utcnow().replace(second=0, microsecond=0)
    t0 = now - timedelta(hours=2)
    # 2 hours of snapshots every minute with a 20-minute outage in the middle.
    docs = [{"at": t0 + timedelta(minutes=m), "instance": "test"} for m in range(120) if not 50 <= m < 70]
    await db.metrics_snapshots.insert_many(docs)
    r = (await client.get("/api/monitoring/availability?days=1", headers=admin_h)).json()
    assert r["measured"] and r["target_percent"] == 99.0
    assert 75 <= r["availability_percent"] <= 90 and r["meets_target"] is False
    assert r["incidents"] and r["incidents"][0]["minutes"] >= 15
    # The same outage inside an announced maintenance window is not counted as downtime.
    await db.maintenance_windows.insert_one({"title": "m", "message": "m", "starts_at": t0 + timedelta(minutes=45),
                                             "ends_at": t0 + timedelta(minutes=75), "cancelled": False, "reminded": True})
    r2 = (await client.get("/api/monitoring/availability?days=1", headers=admin_h)).json()
    assert r2["availability_percent"] > r["availability_percent"] and r2["maintenance_periods_excluded"] >= 5
    await db.metrics_snapshots.delete_many({})
    await db.maintenance_windows.delete_many({})


async def test_retention_policy_removes_only_expired_records(client):
    db = get_db()
    old, new = utcnow() - timedelta(days=400), utcnow() - timedelta(days=5)
    await db.login_history.insert_many([{"user_id": "ret", "at": old}, {"user_id": "ret", "at": new}])
    removed = await apply_retention()
    assert removed["login_history"] >= 1
    assert await db.login_history.count_documents({"user_id": "ret"}) == 1


def test_champion_challenger_promotion_rule():
    champ = {"metrics": {"rmse": 1.00}}
    good = {"metrics": {"rmse": 1.05}, "skill": {"seasonal_naive": 0.2}}
    worse = {"metrics": {"rmse": 1.20}, "skill": {"seasonal_naive": 0.1}}
    no_skill = {"metrics": {"rmse": 0.9}, "skill": {"seasonal_naive": -0.01}}
    assert promotion_decision(champ, good, 10)[0] is True
    assert promotion_decision(champ, worse, 10)[0] is False
    assert promotion_decision(champ, no_skill, 10)[0] is False
    assert promotion_decision(None, good, 10)[0] is True


async def test_scheduled_refresh_keeps_or_promotes_with_a_recorded_decision(client, admin_h, dataset):
    from app.services import ml
    from app.services.scheduler import SYSTEM_USER, refresh_models
    sid = "TEST0001"
    await ml.train_trend_model(sid, 12, SYSTEM_USER)
    runs = await refresh_models(force=True)
    trend = [r for r in runs if r["model_type"] == "trend" and r["scope"] == sid]
    assert trend and "reason" in trend[0]
    active = await get_db().ml_models.count_documents({"model_type": "trend", "scope": sid, "status": "active"})
    assert active == 1  # never zero, never two
    sched = (await client.get("/api/ml/schedule", headers=admin_h)).json()
    assert sched["runs"] and "champion" in sched["rule"]
    # Same data: the retrained model is identical, so the champion is kept rather than re-versioned ...
    assert trend[0]["promoted"] is False and "identical" in trend[0]["reason"]
    # ... and an unforced check with no newer observations does not retrain at all, even if a partial
    # month of live data exists beyond the model's last complete month.
    again = [r for r in await refresh_models(force=False) if r["model_type"] == "trend" and r["scope"] == sid]
    assert again == []


async def test_leader_lease_is_exclusive_and_expires(monkeypatch):
    db = get_db()
    await db.cluster_locks.delete_many({})
    monkeypatch.setattr(cluster, "INSTANCE_ID", "node-a")
    assert await cluster._try_lease() is True
    monkeypatch.setattr(cluster, "INSTANCE_ID", "node-b")
    assert await cluster._try_lease() is False and cluster.state.leader_id == "node-a"
    await db.cluster_locks.update_one({"_id": "leader"}, {"$set": {"expires": utcnow() - timedelta(seconds=1)}})
    assert await cluster._try_lease() is True  # node-a stopped renewing: node-b takes over
    await db.cluster_locks.delete_many({})


async def test_event_bus_carries_broadcasts_between_instances():
    from app.services.ws import ensure_bus, manager
    await ensure_bus()
    try:
        before = await get_db().event_bus.count_documents({})
        await manager.broadcast("jobs", "job_status", {"id": "x"})
        doc = await get_db().event_bus.find_one(sort=[("$natural", -1)])
        assert await get_db().event_bus.count_documents({}) == before + 1
        assert doc["origin"] == cluster.INSTANCE_ID and '"job_status"' in doc["message"]
    finally:
        manager.bus_enabled = False


async def test_restricted_dataset_is_encrypted_at_rest_and_kept_out_of_mapreduce(client, admin_h, analyst_h):
    from app.services.storage import get_storage
    files = {"file": ("restricted_stations.csv", synthetic_csv((2001, 2003), spike=None), "text/csv")}
    staged = (await client.post("/api/datasets/upload", files=files, data={"category": "weather"}, headers=admin_h)).json()
    body = {"name": "Restricted synthetic", "category": "weather", "source": "pytest (synthetic)", "is_simulated": True,
            "column_mapping": staged["profile"]["suggested_mapping"], "access_mode": "restricted", "access_user_ids": [],
            "load_observations": False}
    assert (await client.post(f"/api/datasets/{staged['id']}/commit", json=body, headers=admin_h)).status_code == 200

    async def ready():
        d = (await client.get(f"/api/datasets/{staged['id']}", headers=admin_h)).json()
        assert d["status"] != "failed", d.get("ingestion")
        return d if d["status"] == "ready" else None
    ds = await wait_for(ready)
    st = ds["storage"]
    assert st["encrypted"] and st["original_path"].startswith("secure/") and st["original_path"].endswith(".enc")
    raw = get_storage().read_bytes(st["normalized_parts"][0]["path"])
    assert b"TEST0001" not in raw and b"station_id" not in raw  # ciphertext only on disk / in HDFS
    preview = (await client.get(f"/api/datasets/{staged['id']}/preview", headers=admin_h)).json()
    assert preview["rows"] and "station_id" in preview["rows"][0]  # transparently decrypted for authorised users
    assert (await client.post(f"/api/datasets/{staged['id']}/verify", headers=admin_h)).json()["ok"] is True
    # Not visible to an analyst who is not on the access list.
    assert (await client.get(f"/api/datasets/{staged['id']}", headers=analyst_h)).status_code == 404
    # MapReduce refuses encrypted input rather than processing ciphertext.
    r = await client.post("/api/jobs", json={"job_type": "temperature_analysis", "dataset_ids": [staged["id"]], "engine": "local"}, headers=admin_h)
    assert r.status_code in (400, 422) and "encrypted" in r.text


async def test_follower_reports_the_leaders_stream_status(client, monkeypatch):
    from app.core.config import get_settings
    from app.services import cluster
    monkeypatch.setattr(get_settings(), "start_background_services", True)
    monkeypatch.setattr(cluster.state, "is_leader", False)
    await get_db().instances.delete_many({})
    # No live leader: the follower says so instead of presenting its own idle consumer as the deployment's state.
    assert "no live leader" in (await cluster.stream_status())["note"]
    await get_db().instances.insert_one({"_id": "api-leader", "leader": True, "last_seen": utcnow(),
                                         "stream": {"mode": "kafka", "kafka_connected": True, "kafka_bootstrap": "x:9092"}})
    s = await cluster.stream_status()
    assert s["mode"] == "kafka" and s["kafka_connected"] and s["reported_by"] == "api-leader"
