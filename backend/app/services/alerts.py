"""Alert engine: threshold rules on observations/stream events, system alerts, deduplication and
cooldown, and in-app notification fan-out."""
from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from bson import ObjectId

from ..core.db import get_db, next_sequence, serialize, utcnow
from .ws import manager

log = logging.getLogger("earthscape.alerts")

SEVERITY_ORDER = {"info": 0, "low": 1, "medium": 2, "high": 3, "critical": 4}
NUMERIC_METRICS = {"tavg_c", "tmax_c", "tmin_c", "prcp_mm", "humidity_pct", "wind_ms", "pressure_hpa"}
EVENT_METRICS = {"anomaly", "job_failure", "ingestion_failure"}
OPERATORS = {
    "gt": lambda v, r: v > r["threshold"],
    "gte": lambda v, r: v >= r["threshold"],
    "lt": lambda v, r: v < r["threshold"],
    "lte": lambda v, r: v <= r["threshold"],
    "outside": lambda v, r: v < r["threshold"] or v > r["threshold_high"],
}
OP_TEXT = {"gt": ">", "gte": "≥", "lt": "<", "lte": "≤", "outside": "outside"}

# Small cache of enabled rules, refreshed when rules change.
_rules_cache: list[dict] | None = None


def invalidate_rules() -> None:
    global _rules_cache
    _rules_cache = None


async def enabled_rules() -> list[dict]:
    global _rules_cache
    if _rules_cache is None:
        _rules_cache = await get_db().alert_rules.find({"enabled": True}).to_list(1000)
    return _rules_cache


def rule_matches_location(rule: dict, event: dict) -> bool:
    if rule.get("station_id") and rule["station_id"] != event.get("station_id") and rule["station_id"] != event.get("sensor_id"):
        return False
    if rule.get("region") and rule["region"] != event.get("region"):
        return False
    return True


async def recipients_for(rule_or_scope: dict, severity: str) -> list[dict]:
    db = get_db()
    if rule_or_scope.get("scope") == "personal" and rule_or_scope.get("owner_id"):
        users = await db.users.find({"_id": ObjectId(rule_or_scope["owner_id"]), "is_active": True}).to_list(1)
    else:
        users = await db.users.find({"is_active": True}).to_list(5000)
    out = []
    for u in users:
        prefs = (u.get("preferences") or {}).get("notifications") or {}
        if prefs.get("in_app", True) is False:
            continue
        if SEVERITY_ORDER.get(severity, 0) < SEVERITY_ORDER.get(prefs.get("min_severity", "info"), 0):
            continue
        muted = set(prefs.get("muted_categories") or [])
        if rule_or_scope.get("category") in muted:
            continue
        # System/operational alerts go to admins only unless the analyst owns the rule.
        if rule_or_scope.get("admin_only") and u["role"] != "ADMIN":
            continue
        out.append(u)
    return out


async def _notify(alert: dict, users: list[dict]) -> None:
    db = get_db()
    if not users:
        return
    now = utcnow()
    docs = [{"user_id": str(u["_id"]), "alert_id": alert["_id"], "title": alert["title"],
             "message": alert.get("description", ""), "severity": alert["severity"], "category": alert["category"],
             "read": False, "created_at": now} for u in users]
    await db.notifications.insert_many(docs)
    for d in docs:
        await manager.broadcast("notifications", "notification", serialize(d), user_id=d["user_id"])


async def create_or_update_alert(*, dedupe_key: str, title: str, description: str, category: str, severity: str,
                                 cooldown_minutes: int = 60, rule: dict | None = None, region: str | None = None,
                                 station_id: str | None = None, trigger_value: Any = None, threshold: Any = None,
                                 extra: dict | None = None, admin_only: bool = False) -> tuple[dict | None, str]:
    """Return (alert, outcome) where outcome is created | updated | suppressed."""
    db = get_db()
    now = utcnow()
    active = await db.alerts.find_one({"dedupe_key": dedupe_key, "status": {"$in": ["open", "acknowledged"]}})
    if active:
        # Same unchanged condition: update the existing alert instead of notifying again.
        await db.alerts.update_one({"_id": active["_id"]}, {"$set": {"last_seen_at": now, "last_value": trigger_value},
                                                            "$inc": {"occurrences": 1}})
        return active, "updated"
    last = await db.alerts.find_one({"dedupe_key": dedupe_key, "status": "resolved"}, sort=[("resolved_at", -1)])
    if last and last.get("resolved_at") and last["resolved_at"] + timedelta(minutes=cooldown_minutes) > now:
        return None, "suppressed"
    alert = {
        "number": await next_sequence("alerts"), "title": title, "description": description, "category": category,
        "severity": severity, "status": "open", "region": region, "station_id": station_id,
        "trigger_value": trigger_value, "threshold": threshold, "rule_id": str(rule["_id"]) if rule else None,
        "dedupe_key": dedupe_key, "occurrences": 1, "assigned_to": None, "created_at": now, "last_seen_at": now,
        "last_value": trigger_value, "admin_only": admin_only, **(extra or {}),
    }
    res = await db.alerts.insert_one(alert)
    alert["_id"] = res.inserted_id
    scope = {"scope": (rule or {}).get("scope", "global"), "owner_id": (rule or {}).get("owner_id"),
             "category": category, "admin_only": admin_only}
    await _notify(alert, await recipients_for(scope, severity))
    # Real-time push only to users allowed to see this alert: admin-only alerts to administrators, personal-rule
    # alerts to the rule's owner, global alerts to everyone signed in.
    public = {k: v for k, v in serialize(alert).items() if k not in ("dedupe_key", "rule_id", "assigned_to")}
    if admin_only:
        await manager.broadcast("notifications", "alert", public, roles={"ADMIN"})
    elif scope["scope"] == "personal" and scope["owner_id"]:
        await manager.broadcast("notifications", "alert", public, user_id=str(scope["owner_id"]))
    else:
        await manager.broadcast("notifications", "alert", public)
    return alert, "created"


async def evaluate_event(event: dict) -> list[str]:
    """Evaluate numeric threshold rules against an observation / stream event."""
    outcomes = []
    for rule in await enabled_rules():
        metric = rule.get("metric")
        if metric not in NUMERIC_METRICS or metric not in event or event[metric] is None:
            continue
        if not rule_matches_location(rule, event):
            continue
        op = OPERATORS.get(rule.get("operator"))
        if op is None or not op(float(event[metric]), rule):
            continue
        where = event.get("station_name") or event.get("sensor_id") or event.get("station_id") or "unknown site"
        thr = (f"{rule['threshold']}–{rule['threshold_high']}" if rule["operator"] == "outside" else rule["threshold"])
        sim = " (SIMULATED sensor)" if event.get("simulated") else ""
        _, outcome = await create_or_update_alert(
            dedupe_key=f"rule:{rule['_id']}:{event.get('sensor_id') or event.get('station_id')}",
            title=f"{rule['name']}: {metric} {event[metric]} at {where}{sim}",
            description=(f"{metric} = {event[metric]} is {OP_TEXT[rule['operator']]} configured threshold {thr} "
                         f"at {where}{sim}."),
            category="threshold", severity=rule.get("severity", "medium"),
            cooldown_minutes=int(rule.get("cooldown_minutes", 60)), rule=rule, region=event.get("region"),
            station_id=event.get("sensor_id") or event.get("station_id"), trigger_value=event[metric], threshold=thr,
            extra={"simulated": bool(event.get("simulated"))})
        outcomes.append(outcome)
    return outcomes


async def raise_system_alert(category: str, title: str, description: str, severity: str = "high",
                             dedupe_key: str | None = None) -> None:
    """Operational alerts (failed jobs, failed ingestion) — sent to administrators."""
    try:
        rules = [r for r in await enabled_rules() if r.get("metric") == category]
        # A system rule (if configured) can override severity; otherwise defaults apply.
        if rules:
            severity = rules[0].get("severity", severity)
        await create_or_update_alert(dedupe_key=dedupe_key or f"system:{category}:{title}", title=title,
                                     description=description, category=category, severity=severity,
                                     cooldown_minutes=30, admin_only=True)
    except Exception:
        log.exception("could not raise system alert %s", title)


async def alert_for_anomalies(anomalies: list[dict], recent_days: int = 45) -> int:
    """Create alerts for high/critical anomalies in recent data (historical ones are only listed)."""
    rules = [r for r in await enabled_rules() if r.get("metric") == "anomaly"]
    if not rules:
        return 0
    rule = rules[0]
    min_sev = SEVERITY_ORDER.get(rule.get("min_anomaly_severity", "high"), 3)
    cutoff = utcnow() - timedelta(days=recent_days)
    created = 0
    for a in anomalies:
        if SEVERITY_ORDER.get(a["severity"], 0) < min_sev or a["date"] < cutoff:
            continue
        _, outcome = await create_or_update_alert(
            dedupe_key=f"anomaly:{a['station_id']}:{a['date'].date()}:{a['metric']}",
            title=f"Climate anomaly: {a['metric']} at {a.get('station_name', a['station_id'])}",
            description=a.get("explanation", ""), category="anomaly", severity=a["severity"], rule=rule,
            region=a.get("region"), station_id=a["station_id"], trigger_value=a.get("value"),
            threshold=f"|z| ≥ {a.get('zscore_threshold', 3)}")
        created += outcome == "created"
    return created
