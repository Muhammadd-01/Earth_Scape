"""Test fixtures.

Tests run against an isolated MongoDB database (dropped before and after the run), local storage in a temporary
directory, no Kafka and no background loops, so they never touch the development data, HDFS or the cluster.
The CSV used here is generated synthetically inside the test run and is clearly test data, never presented as
real observations.
"""
from __future__ import annotations

import asyncio
import io
import math
import os
import random
import shutil
import tempfile
import uuid
from datetime import date, timedelta
from pathlib import Path

import pytest

_TMP = Path(tempfile.mkdtemp(prefix="earthscape-test-"))
os.environ.update({
    "ENVIRONMENT": "test",
    "MONGO_DB": f"earthscape_test_{uuid.uuid4().hex[:8]}",
    "STORAGE_BACKEND": "local",
    "LOCAL_STORAGE_DIR": str(_TMP / "storage"),
    "STAGING_DIR": str(_TMP / "staging"),
    "BACKUP_DIR": str(_TMP / "backups"),
    "MAIL_OUTBOX_DIR": str(_TMP / "outbox"),
    "KAFKA_ENABLED": "false",
    "START_BACKGROUND_SERVICES": "false",
    "MAPREDUCE_ENGINE": "local",
    "RATE_LIMIT_AUTH_PER_MINUTE": "10000",
    "RATE_LIMIT_DEFAULT_PER_MINUTE": "100000",
    "JWT_SECRET": "test-secret-" + "x" * 40,
    "BACKUP_ENCRYPTION_KEY": "",
    # Throw-away key for the restricted-dataset encryption tests (generated per run).
    "DATA_ENCRYPTION_KEY": __import__("cryptography.fernet", fromlist=["Fernet"]).Fernet.generate_key().decode(),
})

from cryptography.fernet import Fernet  # noqa: E402

os.environ["BACKUP_ENCRYPTION_KEY"] = Fernet.generate_key().decode()

import httpx  # noqa: E402

from app.core import db as dbmod  # noqa: E402
from app.core.config import get_settings  # noqa: E402

get_settings.cache_clear()
from app.main import app  # noqa: E402
from app.services.storage import get_storage  # noqa: E402
from scripts.seed import seed  # noqa: E402

ADMIN = (get_settings().seed_admin_email, get_settings().seed_admin_password)
ANALYST = (get_settings().seed_analyst_email, get_settings().seed_analyst_password)

STATIONS = [  # synthetic test stations
    ("TEST0001", "Test Station North", "Testland", "Europe", 55.0, 10.0, 12.0, 9.0),
    ("TEST0002", "Test Station South", "Testland", "Africa", -5.0, 30.0, 26.0, 3.0),
    ("TEST0003", "Test Station East", "Testland", "Asia", 35.0, 120.0, 15.0, 11.0),
]


def synthetic_csv(years: tuple[int, int] = (2000, 2011), spike: tuple[str, str] | None = ("TEST0001", "2010-07-15")) -> bytes:
    """Daily synthetic series: seasonal cycle + 0.3 °C/decade trend + noise; one injected +15 °C spike."""
    rng = random.Random(42)
    out = io.StringIO()
    out.write("station_id,station_name,country,region,latitude,longitude,date,tmax_c,tmin_c,tavg_c,prcp_mm\n")
    d0, d1 = date(years[0], 1, 1), date(years[1], 12, 31)
    for sid, name, country, region, lat, lon, mean, amp in STATIONS:
        d = d0
        while d <= d1:
            doy = d.timetuple().tm_yday
            t = mean + amp * math.sin(2 * math.pi * (doy - 110) / 365.25) + 0.03 * (d.year - years[0]) + rng.gauss(0, 1.2)
            if spike and sid == spike[0] and d.isoformat() == spike[1]:
                t += 15
            p = max(0.0, rng.expovariate(1 / 3) - 2) if rng.random() < 0.35 else 0.0
            out.write(f"{sid},{name},{country},{region},{lat},{lon},{d.isoformat()},{t + 4:.1f},{t - 4:.1f},{t:.1f},{p:.1f}\n")
            d += timedelta(days=1)
    return out.getvalue().encode()


@pytest.fixture(scope="session")
async def db():
    s = get_settings()
    database = await dbmod.connect()
    await database.client.drop_database(s.mongo_db)
    database = await dbmod.connect()
    await asyncio.to_thread(get_storage().ensure_layout)
    await seed(database, verbose=False)
    yield database
    await database.client.drop_database(s.mongo_db)
    await dbmod.disconnect()
    shutil.rmtree(_TMP, ignore_errors=True)


@pytest.fixture(scope="session")
async def client(db):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as c:
        yield c


async def login(client: httpx.AsyncClient, creds: tuple[str, str]) -> dict:
    r = await client.post("/api/auth/login", json={"email": creds[0], "password": creds[1]})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="session")
async def admin_h(client):
    return await login(client, ADMIN)


@pytest.fixture(scope="session")
async def analyst_h(client):
    return await login(client, ANALYST)


async def wait_for(fn, timeout: float = 120, interval: float = 0.5):
    loop = asyncio.get_running_loop()
    end = loop.time() + timeout
    while True:
        res = await fn()
        if res:
            return res
        if loop.time() > end:
            raise AssertionError("timed out waiting for condition")
        await asyncio.sleep(interval)


@pytest.fixture(scope="session")
async def dataset(client, admin_h):
    """Synthetic weather dataset ingested through the real upload → validate → commit pipeline."""
    files = {"file": ("synthetic_test_stations.csv", synthetic_csv(), "text/csv")}
    r = await client.post("/api/datasets/upload", files=files, data={"category": "weather"}, headers=admin_h)
    assert r.status_code == 201, r.text
    staged = r.json()
    body = {"name": "Synthetic test stations", "category": "weather", "source": "pytest (synthetic)",
            # Not flagged simulated so the ML/analytics paths (which exclude simulated rows) can be exercised;
            # this lives only in the throw-away test database. test_ingestion checks the simulated exclusion.
            "column_mapping": staged["profile"]["suggested_mapping"], "is_simulated": False}
    r = await client.post(f"/api/datasets/{staged['id']}/commit", json=body, headers=admin_h)
    assert r.status_code == 200, r.text

    async def ready():
        d = (await client.get(f"/api/datasets/{staged['id']}", headers=admin_h)).json()
        assert d["status"] != "failed", d.get("ingestion")
        return d if d["status"] == "ready" else None

    return await wait_for(ready)


@pytest.fixture(scope="session")
async def jobs_done(client, admin_h, dataset):
    """Run the temperature, trend and quality MapReduce jobs on the local streaming runner."""
    out = {}
    for jt in ("temperature_analysis", "climate_trends", "data_quality", "precipitation_analysis"):
        r = await client.post("/api/jobs", json={"job_type": jt, "dataset_ids": [dataset["id"]], "engine": "local"}, headers=admin_h)
        assert r.status_code == 201, r.text
        jid = r.json()["id"]

        async def done():
            j = (await client.get(f"/api/jobs/{jid}", headers=admin_h)).json()
            return j if j["status"] in ("succeeded", "failed", "cancelled") else None

        out[jt] = await wait_for(done, timeout=300)
    return out
