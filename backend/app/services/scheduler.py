"""Leader-only scheduled services: model refresh (champion / challenger) and data retention."""
from __future__ import annotations

import asyncio
import logging
from datetime import timedelta
from typing import Any

from ..core.db import get_db, utcnow
from . import ml
from .system_settings import get_system_settings

log = logging.getLogger("earthscape.scheduler")

SYSTEM_USER = {"_id": "system:scheduler", "full_name": "Model scheduler", "email": "scheduler@system", "role": "ADMIN"}
CHECK_SECONDS = 3600


def promotion_decision(champion: dict | None, challenger: dict, max_increase_pct: float) -> tuple[bool, str]:
    """A challenger is promoted when it still beats the seasonal-naive baseline and its backtest RMSE is not more
    than max_increase_pct worse than the champion's. A small tolerance is allowed because the challenger is
    evaluated on newer (different) backtest windows than the champion was."""
    skill = (challenger.get("skill") or {}).get("seasonal_naive")
    if skill is None or skill <= 0:
        return False, "challenger does not beat the seasonal-naive baseline"
    if champion is None:
        return True, "no active model"
    c_rmse, n_rmse = champion["metrics"]["rmse"], challenger["metrics"]["rmse"]
    if n_rmse > c_rmse * (1 + max_increase_pct / 100):
        return False, f"backtest RMSE {n_rmse:.3f} is more than {max_increase_pct:g}% worse than the champion's {c_rmse:.3f}"
    return True, f"backtest RMSE {n_rmse:.3f} vs champion {c_rmse:.3f}"


async def _latest_observation(station_id: str):
    doc = await get_db().observations.find_one({"station_id": station_id}, {"date": 1}, sort=[("date", -1)])
    return doc["date"] if doc else None


async def refresh_models(force: bool = False) -> list[dict[str, Any]]:
    """Retrain stale trend models and refresh the analysis models. Returns one record per decision."""
    db = get_db()
    cfg = (await get_system_settings())["ml_schedule"]
    max_age = timedelta(days=float(cfg["interval_days"]))
    now = utcnow()
    out: list[dict[str, Any]] = []
    for champ in await db.ml_models.find({"model_type": "trend", "status": "active"}).to_list(200):
        station = champ["scope"]
        latest = await _latest_observation(station)
        # "checked_through" is the newest raw observation seen when this champion was last evaluated; the model itself
        # only uses complete months, so comparing against its last_observed would re-trigger on every partial month.
        seen = champ.get("checked_through") or champ.get("last_observed")
        newer = latest is not None and seen and str(latest)[:7] > str(seen)[:7]
        old = now - champ["created_at"] >= max_age
        if not (force or newer or old):
            continue
        reason = "forced" if force else ("new observations" if newer else f"older than {cfg['interval_days']} days")
        rec: dict[str, Any] = {"at": now, "model_type": "trend", "scope": station, "trigger": reason,
                               "champion_id": str(champ["_id"]), "champion_version": champ["version"]}
        try:
            chal = await ml.train_trend_model(station, int(champ.get("horizon") or 24), SYSTEM_USER,
                                              int((champ.get("validation") or {}).get("test_months") or 24), activate=False)
            promote, why = promotion_decision(champ, chal, float(cfg["max_rmse_increase_pct"]))
            if promote and chal.get("last_observed") == champ.get("last_observed") \
                    and abs(float(chal["metrics"]["rmse"]) - float(champ["metrics"]["rmse"])) < 1e-9:
                promote, why = False, "no new complete months: the retrained model is identical, champion kept"
            if latest is not None:
                await db.ml_models.update_one({"_id": champ["_id"]}, {"$set": {"checked_through": str(latest)[:10]}})
            if promote:
                await db.ml_models.update_many({"model_type": "trend", "scope": station, "status": "active"}, {"$set": {"status": "archived"}})
                await db.ml_models.update_one({"_id": chal["_id"]}, {"$set": {"status": "active", "promotion": why,
                                                                              "checked_through": str(latest)[:10] if latest else None}})
            else:
                await db.ml_models.update_one({"_id": chal["_id"]}, {"$set": {"status": "rejected", "promotion": why}})
            rec.update({"challenger_id": str(chal["_id"]), "challenger_version": chal["version"], "promoted": promote, "reason": why,
                        "champion_rmse": champ["metrics"]["rmse"], "challenger_rmse": chal["metrics"]["rmse"]})
        except Exception as e:  # recorded and retried at the next check
            rec.update({"promoted": False, "reason": f"training failed: {e}"})
        await db.retrain_runs.insert_one(dict(rec))
        out.append(rec)
    # Analysis models: re-run when data was ingested after the current version or it is older than the interval.
    last_ingest = await db.datasets.find_one({"status": "ready"}, {"updated_at": 1, "created_at": 1}, sort=[("created_at", -1)])
    ingested_at = (last_ingest or {}).get("created_at")
    for mtype, run in (("anomaly", lambda: ml.run_anomaly_detection(SYSTEM_USER, None)),
                       ("correlation", lambda: ml.run_correlation(SYSTEM_USER, None)),
                       ("impact", lambda: ml.train_impact_model(SYSTEM_USER))):
        cur = await db.ml_models.find_one({"model_type": mtype, "status": "active"}, sort=[("created_at", -1)])
        stale = cur is None or force or now - cur["created_at"] >= max_age or (ingested_at and ingested_at > cur["created_at"])
        if not stale:
            continue
        rec = {"at": now, "model_type": mtype, "scope": "all", "trigger": "forced" if force else "stale or new data"}
        try:
            new = await run()
            rec.update({"promoted": True, "challenger_id": str(new["_id"]), "challenger_version": new["version"], "reason": "analysis refreshed"})
        except Exception as e:
            rec.update({"promoted": False, "reason": f"failed: {e}"})
        await db.retrain_runs.insert_one(dict(rec))
        out.append(rec)
    return out


async def retrain_loop() -> None:
    await asyncio.sleep(120)  # let the instance settle after start-up
    while True:
        try:
            cfg = (await get_system_settings())["ml_schedule"]
            if cfg.get("enabled", True):
                done = await refresh_models()
                if done:
                    log.info("scheduled model refresh: %d decision(s)", len(done))
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("scheduled model refresh failed")
        await asyncio.sleep(CHECK_SECONDS)


async def apply_retention() -> dict[str, int]:
    """Delete personal and operational records older than the configured retention periods."""
    db = get_db()
    cfg = (await get_system_settings())["retention"]
    now = utcnow()
    plan = [("login_history", "at", {}, cfg["login_history_days"]),
            ("audit_logs", "at", {}, cfg["audit_logs_days"]),
            ("system_events", "at", {}, cfg["system_events_days"]),
            ("notifications", "created_at", {"read": True}, cfg["read_notifications_days"]),
            ("tickets", "updated_at", {"status": "closed"}, cfg["closed_tickets_days"])]
    removed: dict[str, int] = {}
    for coll, field, extra, days in plan:
        if not days:
            continue
        res = await db[coll].delete_many({field: {"$lt": now - timedelta(days=float(days))}, **extra})
        removed[coll] = res.deleted_count
    await db.retention_runs.insert_one({"at": now, "removed": removed, "policy": cfg})
    return removed


async def retention_loop() -> None:
    from ..routers.compliance import maintenance_reminders
    last_retention = None
    while True:
        try:
            await maintenance_reminders()
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("maintenance reminder failed")
        if last_retention and (utcnow() - last_retention).total_seconds() < 24 * 3600:
            await asyncio.sleep(300)
            continue
        last_retention = utcnow()
        try:
            removed = await apply_retention()
            if any(removed.values()):
                log.info("retention policy removed %s", removed)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("retention run failed")
        await asyncio.sleep(300)
