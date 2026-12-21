"""System configuration stored in MongoDB (`settings` collection, _id "system")."""
from __future__ import annotations

from typing import Any

from ..core.config import get_settings
from ..core.db import get_db, utcnow

DEFAULTS: dict[str, Any] = {
    "processing": {"engine": "auto", "reducers": 2},
    "streaming": {"simulator_interval_seconds": 2.0, "simulator_anomaly_probability": 0.02},
    "ml": {"forecast_horizon_months": 24, "anomaly_z_threshold": 3.0, "isolation_forest_contamination": 0.005},
    "alerts": {"default_cooldown_minutes": 60},
    "backup": {"enabled": True, "interval_hours": 24, "retention": 7},
    # Scheduled model refresh (leader instance): retrain when new observations arrive or a model is older than
    # interval_days; a challenger replaces the champion only if it passes the promotion rule.
    "ml_schedule": {"enabled": True, "interval_days": 7, "max_rmse_increase_pct": 10},
    # Data-protection retention periods (days); 0 keeps records indefinitely.
    "retention": {"login_history_days": 365, "audit_logs_days": 730, "system_events_days": 90,
                  "read_notifications_days": 180, "closed_tickets_days": 0},
    "application": {"organization": "EarthScape Climate Agency", "default_theme": "dark",
                    "maintenance_notice": ""},
}


def _merge(base: dict, override: dict) -> dict:
    out = dict(base)
    for k, v in (override or {}).items():
        out[k] = _merge(base[k], v) if isinstance(v, dict) and isinstance(base.get(k), dict) else v
    return out


async def get_system_settings() -> dict[str, Any]:
    doc = await get_db().settings.find_one({"_id": "system"}) or {}
    doc.pop("_id", None)
    merged = _merge(DEFAULTS, doc)
    s = get_settings()
    merged["storage"] = {"backend": s.storage_backend, "hdfs_url": s.hdfs_url, "hdfs_root": s.hdfs_root,
                         "max_upload_mb": s.max_upload_mb, "editable": False,
                         "note": "Storage backend is set in backend/.env (STORAGE_BACKEND) and requires a restart."}
    merged["kafka"] = {"enabled": s.kafka_enabled, "bootstrap": s.kafka_bootstrap, "topic": s.kafka_topic, "editable": False}
    return merged


async def update_system_settings(patch: dict[str, Any], user: dict) -> dict[str, Any]:
    clean = {k: v for k, v in patch.items() if k in DEFAULTS}
    current = await get_db().settings.find_one({"_id": "system"}) or {}
    current.pop("_id", None)
    merged = _merge(current, clean)
    merged["updated_at"] = utcnow()
    merged["updated_by"] = user["email"]
    await get_db().settings.replace_one({"_id": "system"}, merged, upsert=True)
    return await get_system_settings()
