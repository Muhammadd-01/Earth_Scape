"""Datasets: upload/validate/preview, commit with column mapping, management, exports, storage browser."""
from __future__ import annotations

import asyncio
import io
import json
import shutil
import uuid
from pathlib import Path
from typing import Any, Literal

import pandas as pd
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field

from ..core.config import get_settings
from ..core.db import get_db, oid, serialize, utcnow
from ..core.deps import CurrentUser, has_permission, require
from ..services import crypto, ingestion
from ..services.storage import StorageError, get_storage

router = APIRouter(prefix="/api/datasets", tags=["datasets"])
storage_router = APIRouter(prefix="/api/storage", tags=["storage"])
Category = Literal["weather", "sensors", "satellite", "emissions", "other"]


def access_filter(user: dict) -> dict:
    if has_permission(user, "datasets:manage"):
        return {}
    return {"$or": [{"access.mode": {"$ne": "restricted"}}, {"access.user_ids": str(user["_id"])}],
            "status": {"$in": ["ready"]}}


async def get_accessible(dataset_id: str, user: dict) -> dict:
    ds = await get_db().datasets.find_one({"_id": oid(dataset_id), "status": {"$ne": "deleted"}, **access_filter(user)})
    if not ds:
        raise HTTPException(404, "Dataset not found or not permitted")
    return ds


@router.post("/upload", status_code=201)
async def upload(user=Depends(require("datasets:manage")), file: UploadFile = File(...), category: Category = Form("weather")):
    s = get_settings()
    if not file.filename:
        raise HTTPException(400, "File name missing")
    name = Path(file.filename).name
    upload_id = uuid.uuid4().hex
    folder = ingestion.staging_dir() / upload_id
    folder.mkdir(parents=True)
    dest = folder / name
    size = 0
    limit = s.max_upload_mb * 1024 * 1024
    with open(dest, "wb") as out:
        while chunk := await file.read(1 << 20):
            size += len(chunk)
            if size > limit:
                out.close()
                shutil.rmtree(folder, ignore_errors=True)
                raise HTTPException(413, f"File exceeds the {s.max_upload_mb} MB upload limit")
            out.write(chunk)
    if size == 0:
        shutil.rmtree(folder, ignore_errors=True)
        raise HTTPException(400, "File is empty")
    head = dest.read_bytes()[:8192]
    try:
        fmt = ingestion.detect_format(name, head)
        df = await asyncio.to_thread(ingestion.read_dataframe, dest, fmt)
        if df.empty:
            raise ingestion.IngestionError("The file contains no records")
        profile = await asyncio.to_thread(ingestion.profile_dataframe, df)
    except ingestion.IngestionError as e:
        shutil.rmtree(folder, ignore_errors=True)
        raise HTTPException(422, str(e))
    doc = {"name": Path(name).stem.replace("_", " ").title(), "description": "", "source": "", "category": category,
           "file_format": fmt, "original_filename": name, "file_size": size, "status": "staged",
           "record_count": int(profile["row_count"]), "quality_score": profile["quality_score"],
           "staging_path": str(dest), "profile": profile, "uploaded_by": str(user["_id"]),
           "uploaded_by_name": user["full_name"], "created_at": utcnow(), "access": {"mode": "all"},
           "ingestion": {"stage": "staged", "progress": 0, "message": "Validated; awaiting confirmation", "log": []}}
    res = await get_db().datasets.insert_one(doc)
    doc["_id"] = res.inserted_id
    return serialize(doc)


class CommitIn(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    description: str = Field(default="", max_length=2000)
    source: str = Field(default="", max_length=300)
    category: Category
    column_mapping: dict[str, str] = {}
    temperature_unit: Literal["C", "F", "K"] = "C"
    drop_duplicates: bool = True
    drop_invalid_timestamps: bool = True
    drop_invalid_coordinates: bool = True
    flag_outliers: bool = True
    load_observations: bool = True
    is_simulated: bool = False
    access_mode: Literal["all", "restricted"] = "all"
    access_user_ids: list[str] = []


@router.post("/{dataset_id}/commit")
async def commit(dataset_id: str, body: CommitIn, background: BackgroundTasks, user=Depends(require("datasets:manage"))):
    db = get_db()
    ds = await db.datasets.find_one({"_id": oid(dataset_id)})
    if not ds:
        raise HTTPException(404, "Dataset not found")
    if ds["status"] != "staged":
        raise HTTPException(409, f"Dataset is {ds['status']}, not awaiting confirmation")
    columns = {c["name"] for c in ds["profile"]["columns"]}
    bad = {r: c for r, c in body.column_mapping.items() if c not in columns or r not in ingestion.ROLE_PATTERNS}
    if bad:
        raise HTTPException(422, f"Invalid column mapping: {bad}")
    await db.datasets.update_one({"_id": ds["_id"]}, {"$set": {
        "name": body.name, "description": body.description, "source": body.source, "category": body.category,
        "column_mapping": body.column_mapping, "is_simulated": body.is_simulated,
        "access": {"mode": body.access_mode, "user_ids": body.access_user_ids},
        "ingestion_options": body.model_dump(include={"temperature_unit", "drop_duplicates", "drop_invalid_timestamps",
                                                      "drop_invalid_coordinates", "flag_outliers", "load_observations"}),
        "status": "processing", "ingestion.stage": "queued", "ingestion.progress": 1, "ingestion.message": "Queued"}})
    background.add_task(ingestion.process_dataset, ds["_id"])
    return {"ok": True, "id": dataset_id}


@router.get("")
async def list_datasets(user=Depends(require("datasets:read")), q: str | None = None, category: str | None = None,
                        status: str | None = None, sort: str = "created_at", order: Literal["asc", "desc"] = "desc",
                        page: int = Query(1, ge=1), page_size: int = Query(10, ge=1, le=100)):
    filt: dict[str, Any] = {"status": {"$ne": "deleted"}, **access_filter(user)}
    if q:
        filt["$and"] = [{"$or": [{"name": {"$regex": q, "$options": "i"}}, {"description": {"$regex": q, "$options": "i"}},
                                 {"source": {"$regex": q, "$options": "i"}}]}]
    if category:
        filt["category"] = category
    if status:
        filt["status"] = status if has_permission(user, "datasets:manage") else "ready"
    allowed = {"created_at", "name", "record_count", "file_size", "quality_score"}
    sort = sort if sort in allowed else "created_at"
    db = get_db()
    total = await db.datasets.count_documents(filt)
    rows = await db.datasets.find(filt, {"profile.preview": 0, "ingestion.log": 0, "profile.columns": 0}) \
        .sort(sort, 1 if order == "asc" else -1).skip((page - 1) * page_size).to_list(page_size)
    return {"items": serialize(rows), "total": total, "page": page, "page_size": page_size}


@router.get("/{dataset_id}")
async def get_dataset(dataset_id: str, user=Depends(require("datasets:read"))):
    return serialize(await get_accessible(dataset_id, user))


@router.get("/{dataset_id}/preview")
async def preview(dataset_id: str, user=Depends(require("datasets:read")), limit: int = Query(50, ge=1, le=500)):
    ds = await get_accessible(dataset_id, user)
    if ds["status"] == "staged":
        return {"rows": ds["profile"]["preview"], "source": "staging"}
    parts = (ds.get("storage") or {}).get("normalized_parts") or []
    if not parts:
        return {"rows": [], "source": "none"}
    data = await asyncio.to_thread(crypto.read_plain, get_storage(), parts[-1]["path"])
    df = pd.read_csv(io.BytesIO(data), nrows=limit)
    return {"rows": json.loads(df.to_json(orient="records")), "source": parts[-1]["path"]}


@router.delete("/{dataset_id}")
async def delete_dataset(dataset_id: str, user=Depends(require("datasets:manage")), purge_storage: bool = True):
    db = get_db()
    ds = await db.datasets.find_one({"_id": oid(dataset_id)})
    if not ds or ds["status"] == "deleted":
        raise HTTPException(404, "Dataset not found")
    if ds["status"] == "processing":
        raise HTTPException(409, "Dataset is still being ingested")
    removed = []
    errors = []
    if purge_storage and ds.get("storage"):
        st = get_storage()
        for p in [ds["storage"].get("original_path")] + [x["path"] for x in ds["storage"].get("normalized_parts", [])]:
            if p:
                try:
                    if await asyncio.to_thread(st.delete, p):
                        removed.append(p)
                except StorageError as e:
                    errors.append(str(e))
    if ds.get("staging_path"):
        shutil.rmtree(Path(ds["staging_path"]).parent, ignore_errors=True)
    obs = await db.observations.delete_many({"dataset_id": ds["_id"]})
    await db.stations.update_many({"dataset_ids": ds["_id"]}, {"$pull": {"dataset_ids": ds["_id"]}})
    await db.stations.delete_many({"dataset_ids": {"$size": 0}})
    await db.datasets.update_one({"_id": ds["_id"]}, {"$set": {"status": "deleted", "deleted_at": utcnow(),
                                                               "deleted_by": user["email"]}})
    return {"ok": True, "files_removed": len(removed), "observations_removed": obs.deleted_count, "errors": errors}


@router.post("/{dataset_id}/verify")
async def verify_integrity(dataset_id: str, user=Depends(require("datasets:manage"))):
    ds = await get_accessible(dataset_id, user)
    st = ds.get("storage") or {}
    if not st.get("original_path"):
        raise HTTPException(409, "Dataset has no stored file")
    if st.get("encrypted"):  # authenticated decryption also detects tampering with the ciphertext
        try:
            actual = crypto.sha256(await asyncio.to_thread(crypto.read_plain, get_storage(), st["original_path"]))
        except ValueError:
            actual = "authentication-failed"
    else:
        actual = await asyncio.to_thread(get_storage().checksum, st["original_path"])
    ok = actual == ds.get("checksum_sha256")
    await get_db().datasets.update_one({"_id": ds["_id"]}, {"$set": {"last_integrity_check": {"at": utcnow(), "ok": ok}}})
    return {"ok": ok, "expected": ds.get("checksum_sha256"), "actual": actual, "path": st.get("original")}


@router.get("/{dataset_id}/export")
async def export_dataset(dataset_id: str, user=Depends(require("data:export")),
                         format: Literal["csv", "parquet", "xlsx", "json"] = "csv"):
    """Normalised dataset export (Tableau-ready CSV/Parquet/Excel)."""
    ds = await get_accessible(dataset_id, user)
    parts = (ds.get("storage") or {}).get("normalized_parts") or []
    if not parts:
        raise HTTPException(409, "Dataset has no processed data")

    def build() -> pd.DataFrame:
        st = get_storage()
        return pd.concat([pd.read_csv(io.BytesIO(crypto.read_plain(st, p["path"]))) for p in parts], ignore_index=True)

    df = await asyncio.to_thread(build)
    if format == "xlsx" and len(df) > 1_000_000:
        raise HTTPException(413, "Too many rows for Excel; export CSV or Parquet")
    return _frame_response(df, format, ingestion.slugify(ds["name"]))


def _frame_response(df: pd.DataFrame, fmt: str, base: str) -> Response:
    buf = io.BytesIO()
    if fmt == "csv":
        df.to_csv(buf, index=False)
        media = "text/csv"
    elif fmt == "parquet":
        df.to_parquet(buf, index=False)
        media = "application/vnd.apache.parquet"
    elif fmt == "xlsx":
        df.to_excel(buf, index=False)
        media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    else:
        buf.write(df.to_json(orient="records", date_format="iso").encode())
        media = "application/json"
    return Response(buf.getvalue(), media_type=media,
                    headers={"Content-Disposition": f'attachment; filename="{base}.{fmt}"'})


# ------------------------------------------------------------ storage ---

@storage_router.get("/status")
async def storage_status(user=Depends(require("datasets:read"))):
    st = get_storage()
    health = await asyncio.to_thread(st.health)
    usage = None
    if health.get("connected"):
        try:
            usage = await asyncio.to_thread(st.usage, "")
        except StorageError as e:
            usage = {"error": str(e)}
    return {"health": health, "usage": usage}


@storage_router.get("/browse")
async def browse(path: str = "", user=Depends(require("datasets:manage"))):
    try:
        items = await asyncio.to_thread(get_storage().list, path)
    except StorageError as e:
        raise HTTPException(404 if "not found" in str(e) else 503, str(e))
    return {"path": path, "absolute": get_storage().absolute(path), "items": [i.__dict__ for i in items]}


@storage_router.get("/download")
async def download(path: str, user=Depends(require("datasets:manage"))):
    st = get_storage()
    info = await asyncio.to_thread(st.stat, path)
    if not info or info.type != "FILE":
        raise HTTPException(404, "File not found")
    return StreamingResponse(st.stream(path), media_type="application/octet-stream",
                             headers={"Content-Disposition": f'attachment; filename="{info.name}"'})


@storage_router.delete("")
async def delete_path(path: str, user=Depends(require("datasets:manage")), recursive: bool = False):
    if path.strip("/") in ("", "raw", "processed", "analytics", "predictions", "reports", "models", "backups"):
        raise HTTPException(400, "Top-level directories cannot be deleted")
    try:
        ok = await asyncio.to_thread(get_storage().delete, path, recursive)
    except StorageError as e:
        raise HTTPException(400, str(e))
    return {"deleted": ok}


@storage_router.get("/stations")
async def stations(user: CurrentUser):
    rows = await get_db().stations.find({}, {"dataset_ids": 0}).sort("station_name", 1).to_list(2000)
    return serialize(rows)
