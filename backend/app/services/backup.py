"""Automated MongoDB backups (gzip JSON lines, optional Fernet encryption, SHA-256 manifest),
copied to storage `backups/`, with verified restore."""
from __future__ import annotations

import asyncio
import gzip
import hashlib
import json
import logging
import shutil
from pathlib import Path
from typing import Any

from bson import json_util
from cryptography.fernet import Fernet

from ..core.config import get_settings
from ..core.db import get_db, utcnow
from .storage import get_storage

log = logging.getLogger("earthscape.backup")
EXCLUDE = {"metrics_snapshots", "stream_events", "refresh_tokens", "password_resets"}  # transient / security-sensitive


def _fernet() -> Fernet | None:
    key = get_settings().backup_encryption_key
    return Fernet(key.encode()) if key else None


async def create_backup(trigger: str = "manual", user: dict | None = None, db=None) -> dict:
    db = db if db is not None else get_db()
    s = get_settings()
    stamp = utcnow().strftime("%Y%m%dT%H%M%SZ")
    folder = Path(s.backup_dir) / f"backup-{stamp}"
    folder.mkdir(parents=True, exist_ok=True)
    f = _fernet()
    manifest: dict[str, Any] = {"created_at": utcnow().isoformat(), "database": db.name, "encrypted": f is not None,
                                "collections": {}}
    for name in sorted(await db.list_collection_names()):
        if name in EXCLUDE or name.startswith("system."):
            continue
        lines = []
        async for doc in db[name].find({}):
            lines.append(json_util.dumps(doc, json_options=json_util.CANONICAL_JSON_OPTIONS))
        data = gzip.compress(("\n".join(lines)).encode())
        if f:
            data = f.encrypt(data)
        fname = f"{name}.jsonl.gz" + (".enc" if f else "")
        (folder / fname).write_bytes(data)
        manifest["collections"][name] = {"file": fname, "documents": len(lines), "bytes": len(data),
                                         "sha256": hashlib.sha256(data).hexdigest()}
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2))
    total = sum(c["bytes"] for c in manifest["collections"].values())
    copied_to = None
    try:
        storage = get_storage()
        for p in folder.iterdir():
            await asyncio.to_thread(storage.write_file, f"backups/{folder.name}/{p.name}", p)
        copied_to = storage.absolute(f"backups/{folder.name}")
    except Exception as e:
        log.warning("backup %s kept locally only; storage copy failed: %s", folder.name, e)
    doc = {"name": folder.name, "path": str(folder), "storage_copy": copied_to, "trigger": trigger, "bytes": total,
           "documents": sum(c["documents"] for c in manifest["collections"].values()),
           "collections": len(manifest["collections"]), "encrypted": f is not None, "created_at": utcnow(),
           "created_by": str(user["_id"]) if user else None, "status": "completed"}
    res = await db.backups.insert_one(doc)
    doc["_id"] = res.inserted_id
    await _apply_retention(db)
    return doc


async def _apply_retention(db) -> None:
    keep = get_settings().backup_retention
    old = await db.backups.find({"status": "completed"}).sort("created_at", -1).skip(keep).to_list(100)
    for b in old:
        shutil.rmtree(b["path"], ignore_errors=True)
        await db.backups.update_one({"_id": b["_id"]}, {"$set": {"status": "expired"}})


def verify_backup(path: str) -> dict:
    folder = Path(path)
    manifest = json.loads((folder / "manifest.json").read_text())
    problems = []
    for name, info in manifest["collections"].items():
        p = folder / info["file"]
        if not p.exists():
            problems.append(f"{name}: file missing")
        elif hashlib.sha256(p.read_bytes()).hexdigest() != info["sha256"]:
            problems.append(f"{name}: checksum mismatch")
    return {"ok": not problems, "problems": problems, "manifest": manifest}


async def restore_backup(path: str, collections: list[str] | None = None, db=None) -> dict:
    db = db if db is not None else get_db()
    check = await asyncio.to_thread(verify_backup, path)
    if not check["ok"]:
        raise ValueError("Backup failed integrity verification: " + "; ".join(check["problems"]))
    manifest = check["manifest"]
    f = _fernet()
    if manifest["encrypted"] and not f:
        raise ValueError("Backup is encrypted but BACKUP_ENCRYPTION_KEY is not configured")
    restored = {}
    for name, info in manifest["collections"].items():
        if collections and name not in collections:
            continue
        if name == "backups":
            continue  # keep the live backup catalogue
        data = (Path(path) / info["file"]).read_bytes()
        if manifest["encrypted"]:
            data = f.decrypt(data)
        text = gzip.decompress(data).decode()
        docs = [json_util.loads(l) for l in text.splitlines() if l.strip()]
        await db[name].delete_many({})
        if docs:
            for i in range(0, len(docs), 5000):
                await db[name].insert_many(docs[i:i + 5000], ordered=False, bypass_document_validation=True)
        restored[name] = len(docs)
    return {"restored": restored}


async def backup_loop() -> None:
    while True:
        doc = await get_db().settings.find_one({"_id": "system"}) or {}
        hours = float((doc.get("backup") or {}).get("interval_hours") or get_settings().backup_interval_hours)
        enabled = (doc.get("backup") or {}).get("enabled", True)
        last = await get_db().backups.find_one({"status": "completed"}, sort=[("created_at", -1)])
        due = last is None or (utcnow() - last["created_at"]).total_seconds() >= hours * 3600
        if enabled and due:
            try:
                await create_backup("scheduled")
                log.info("scheduled backup completed")
            except Exception:
                log.exception("scheduled backup failed")
        await asyncio.sleep(600)
