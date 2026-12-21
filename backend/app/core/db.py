"""MongoDB connection, collection schema validation and indexes."""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from pymongo import ASCENDING, DESCENDING, IndexModel
from pymongo.errors import CollectionInvalid, OperationFailure

from .config import get_settings

log = logging.getLogger("earthscape.db")

_client: AsyncIOMotorClient | None = None
_db: AsyncIOMotorDatabase | None = None


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def get_db() -> AsyncIOMotorDatabase:
    if _db is None:
        raise RuntimeError("database not initialised")
    return _db


async def connect(db_name: str | None = None) -> AsyncIOMotorDatabase:
    global _client, _db
    s = get_settings()
    _client = AsyncIOMotorClient(s.mongo_uri, serverSelectionTimeoutMS=5000, tz_aware=True)
    _db = _client[db_name or s.mongo_db]
    await _db.command("ping")
    await ensure_schema(_db)
    return _db


async def disconnect() -> None:
    global _client, _db
    if _client is not None:
        _client.close()
    _client = None
    _db = None


def oid(value: str | ObjectId) -> ObjectId:
    if isinstance(value, ObjectId):
        return value
    if not ObjectId.is_valid(value):
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Resource not found")
    return ObjectId(value)


def serialize(doc: Any) -> Any:
    """Convert Mongo documents to JSON-friendly structures (ObjectId -> str, `_id` -> `id`)."""
    if isinstance(doc, list):
        return [serialize(d) for d in doc]
    if isinstance(doc, dict):
        out = {}
        for k, v in doc.items():
            key = "id" if k == "_id" else k
            out[key] = serialize(v)
        return out
    if isinstance(doc, ObjectId):
        return str(doc)
    return doc


# ---------------------------------------------------------------- schema ---

VALIDATORS: dict[str, dict] = {
    "users": {
        "bsonType": "object",
        "required": ["email", "full_name", "password_hash", "role", "is_active", "created_at"],
        "properties": {
            "email": {"bsonType": "string", "pattern": "^[^@\\s]+@[^@\\s]+$"},
            "full_name": {"bsonType": "string", "minLength": 1},
            "password_hash": {"bsonType": "string"},
            "role": {"enum": ["ADMIN", "ANALYST"]},
            "is_active": {"bsonType": "bool"},
        },
    },
    "datasets": {
        "bsonType": "object",
        "required": ["name", "category", "file_format", "status", "uploaded_by", "created_at"],
        "properties": {
            "category": {"enum": ["weather", "sensors", "satellite", "emissions", "other"]},
            "status": {"enum": ["staged", "processing", "ready", "failed", "deleted"]},
            "record_count": {"bsonType": ["int", "long"]},
            "quality_score": {"bsonType": ["double", "int", "null"]},
        },
    },
    "alerts": {
        "bsonType": "object",
        "required": ["title", "category", "severity", "status", "created_at"],
        "properties": {
            "severity": {"enum": ["info", "low", "medium", "high", "critical"]},
            "status": {"enum": ["open", "acknowledged", "resolved"]},
        },
    },
    "tickets": {
        "bsonType": "object",
        "required": ["number", "subject", "category", "priority", "status", "created_by", "created_at"],
        "properties": {
            "status": {"enum": ["open", "in_progress", "waiting", "resolved", "closed"]},
            "priority": {"enum": ["low", "medium", "high", "urgent"]},
        },
    },
    "jobs": {
        "bsonType": "object",
        "required": ["job_type", "status", "engine", "created_at"],
        "properties": {
            "status": {"enum": ["queued", "running", "succeeded", "failed", "cancelled"]},
            "engine": {"enum": ["hadoop", "local"]},
        },
    },
}

INDEXES: dict[str, list[IndexModel]] = {
    "users": [IndexModel([("email", ASCENDING)], unique=True), IndexModel([("role", ASCENDING)])],
    "refresh_tokens": [IndexModel([("token_hash", ASCENDING)], unique=True),
                       IndexModel([("expires_at", ASCENDING)], expireAfterSeconds=0),
                       IndexModel([("user_id", ASCENDING)])],
    "password_resets": [IndexModel([("token_hash", ASCENDING)], unique=True),
                        IndexModel([("expires_at", ASCENDING)], expireAfterSeconds=0)],
    "login_history": [IndexModel([("user_id", ASCENDING), ("at", DESCENDING)])],
    "audit_logs": [IndexModel([("at", DESCENDING)]), IndexModel([("user_id", ASCENDING)])],
    "datasets": [IndexModel([("name", "text"), ("description", "text"), ("source", "text")]),
                 IndexModel([("created_at", DESCENDING)]), IndexModel([("category", ASCENDING), ("status", ASCENDING)])],
    "observations": [IndexModel([("station_id", ASCENDING), ("date", ASCENDING)]),
                     IndexModel([("dataset_id", ASCENDING)]), IndexModel([("date", ASCENDING)]),
                     IndexModel([("region", ASCENDING), ("date", ASCENDING)])],
    "stations": [IndexModel([("station_id", ASCENDING)], unique=True)],
    "jobs": [IndexModel([("created_at", DESCENDING)]), IndexModel([("job_type", ASCENDING), ("status", ASCENDING)])],
    "analytics_results": [IndexModel([("job_id", ASCENDING), ("record_type", ASCENDING)]),
                          IndexModel([("job_type", ASCENDING), ("record_type", ASCENDING), ("key", ASCENDING)])],
    "stream_events": [IndexModel([("received_at", ASCENDING)], expireAfterSeconds=7 * 24 * 3600),
                      IndexModel([("sensor_id", ASCENDING), ("observed_at", DESCENDING)])],
    "sensors": [IndexModel([("sensor_id", ASCENDING)], unique=True)],
    "ml_models": [IndexModel([("model_type", ASCENDING), ("version", DESCENDING)])],
    "predictions": [IndexModel([("model_id", ASCENDING)]), IndexModel([("created_at", DESCENDING)])],
    "anomalies": [IndexModel([("station_id", ASCENDING), ("date", DESCENDING)]),
                  IndexModel([("severity", ASCENDING)]), IndexModel([("run_id", ASCENDING)]),
                  IndexModel([("station_id", ASCENDING), ("date", ASCENDING), ("metric", ASCENDING)], unique=True)],
    "alert_rules": [IndexModel([("enabled", ASCENDING)])],
    "alerts": [IndexModel([("dedupe_key", ASCENDING), ("status", ASCENDING)]), IndexModel([("created_at", DESCENDING)])],
    "notifications": [IndexModel([("user_id", ASCENDING), ("read", ASCENDING), ("created_at", DESCENDING)])],
    "reports": [IndexModel([("created_at", DESCENDING)]), IndexModel([("created_by", ASCENDING)])],
    "tickets": [IndexModel([("number", ASCENDING)], unique=True), IndexModel([("created_by", ASCENDING)]),
                IndexModel([("status", ASCENDING)])],
    "metrics_snapshots": [IndexModel([("at", ASCENDING)], expireAfterSeconds=35 * 24 * 3600)],
    "instances": [IndexModel([("last_seen", DESCENDING)])],
    "ml_tasks": [IndexModel([("started_at", DESCENDING)])],
    "retrain_runs": [IndexModel([("at", DESCENDING)])],
    "retention_runs": [IndexModel([("at", DESCENDING)])],
    "maintenance_windows": [IndexModel([("starts_at", ASCENDING)])],
    "system_events": [IndexModel([("at", DESCENDING)]), IndexModel([("level", ASCENDING)])],
    "backups": [IndexModel([("created_at", DESCENDING)])],
    "counters": [],
    "settings": [],
}


async def ensure_schema(db: AsyncIOMotorDatabase) -> None:
    existing = set(await db.list_collection_names())
    for name, schema in VALIDATORS.items():
        if name not in existing:
            try:
                await db.create_collection(name, validator={"$jsonSchema": schema}, validationLevel="moderate")
            except CollectionInvalid:
                pass
        else:
            await db.command({"collMod": name, "validator": {"$jsonSchema": schema}, "validationLevel": "moderate"})
    for name, models in INDEXES.items():
        if not models:
            continue
        try:
            await db[name].create_indexes(models)
        except OperationFailure as e:
            # A TTL period changed (e.g. metrics retention): update the existing index in place.
            if e.code not in (85, 86):  # IndexOptionsConflict / IndexKeySpecsConflict
                raise
            for m in models:
                spec = m.document
                if "expireAfterSeconds" in spec:
                    await db.command({"collMod": name, "index": {"keyPattern": dict(spec["key"]),
                                                                 "expireAfterSeconds": spec["expireAfterSeconds"]}})
            await db[name].create_indexes(models)


async def next_sequence(name: str) -> int:
    doc = await get_db().counters.find_one_and_update(
        {"_id": name}, {"$inc": {"value": 1}}, upsert=True, return_document=True
    )
    return int(doc["value"])
