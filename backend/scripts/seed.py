"""Create the development admin/analyst accounts and default alert rules (idempotent).

Usage (from backend/):  .venv\\Scripts\\python -m scripts.seed
"""
from __future__ import annotations

import asyncio

from app.core import db as dbmod
from app.core.config import get_settings
from app.core.db import utcnow
from app.core.security import hash_password


async def seed(db, verbose: bool = True) -> None:
    """Create the two demo accounts and the default alert rules if they do not exist (idempotent)."""
    s = get_settings()
    say = print if verbose else (lambda *a, **k: None)
    accounts = [(s.seed_admin_email, "EarthScape Administrator", "ADMIN", s.seed_admin_password),
                (s.seed_analyst_email, "Climate Analyst", "ANALYST", s.seed_analyst_password)]
    admin_id = None
    for email, name, role, pw in accounts:
        existing = await db.users.find_one({"email": email})
        if existing:
            say(f"exists: {email}")
            if role == "ADMIN":
                admin_id = str(existing["_id"])
            continue
        res = await db.users.insert_one({
            "email": email, "full_name": name, "role": role, "is_active": True, "password_hash": hash_password(pw),
            "organization": "EarthScape Climate Agency", "created_at": utcnow(), "failed_logins": 0,
            "preferences": {"theme": "dark", "notifications": {"in_app": True, "min_severity": "low"}}})
        if role == "ADMIN":
            admin_id = str(res.inserted_id)
        say(f"created {role}: {email}")
    if not await db.alert_rules.count_documents({}):
        base = {"scope": "global", "enabled": True, "owner_id": admin_id, "owner_name": "System", "created_at": utcnow(),
                "station_id": None, "region": None, "threshold_high": None, "description": "Default rule"}
        await db.alert_rules.insert_many([
            {**base, "name": "Extreme heat", "metric": "tavg_c", "operator": "gt", "threshold": 35.0, "severity": "high",
             "cooldown_minutes": 60},
            {**base, "name": "Severe cold", "metric": "tavg_c", "operator": "lt", "threshold": -25.0, "severity": "high",
             "cooldown_minutes": 60},
            {**base, "name": "Heavy rainfall", "metric": "prcp_mm", "operator": "gt", "threshold": 50.0, "severity": "medium",
             "cooldown_minutes": 120},
            {**base, "name": "Humidity sensor out of range", "metric": "humidity_pct", "operator": "outside", "threshold": 1.0,
             "threshold_high": 99.5, "severity": "low", "cooldown_minutes": 30},
            {**base, "name": "New high-severity anomaly", "metric": "anomaly", "operator": "gt", "threshold": None,
             "severity": "high", "min_anomaly_severity": "high", "cooldown_minutes": 1440},
            {**base, "name": "Processing job failed", "metric": "job_failure", "operator": "gt", "threshold": None,
             "severity": "high", "cooldown_minutes": 30},
            {**base, "name": "Ingestion failed", "metric": "ingestion_failure", "operator": "gt", "threshold": None,
             "severity": "high", "cooldown_minutes": 30},
        ])
        say("default alert rules created")


async def main() -> None:
    db = await dbmod.connect()
    await seed(db)
    await dbmod.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
