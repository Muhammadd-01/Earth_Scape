"""Big Data Processing: MapReduce job catalogue, execution, inspection, cancellation, results."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel

from ..core.db import get_db, oid, serialize
from ..core.deps import require
from ..services import cluster, mapreduce as mr

router = APIRouter(prefix="/api/jobs", tags=["processing"])


class StartJob(BaseModel):
    job_type: str
    dataset_ids: list[str] = []
    engine: Literal["auto", "hadoop", "local"] | None = None


@router.get("/definitions")
async def definitions(user=Depends(require("jobs:read"))):
    db = get_db()
    out = []
    for key, d in mr.JOB_DEFINITIONS.items():
        last = await db.jobs.find_one({"job_type": key}, {"logs": 0}, sort=[("created_at", -1)])
        out.append({"job_type": key, "name": d["name"], "description": d["description"],
                    "input_category": d["input_category"], "output_area": d["output_area"],
                    "mapper": f"{d['script']}_mapper.py", "reducer": f"{d['script']}_reducer.py",
                    "last_run": serialize(last) if last else None})
    return out


@router.get("/cluster")
async def cluster(user=Depends(require("jobs:read"))):
    return {"yarn": await mr.yarn_status(), "configured_engine": await mr.configured_engine()}


@router.post("", status_code=201)
async def start(body: StartJob, user=Depends(require("jobs:execute"))):
    try:
        job = await mr.start_job(body.job_type, body.dataset_ids, body.engine, user)
    except (ValueError, RuntimeError) as e:
        raise HTTPException(422, str(e))
    return mr.job_public(job)


@router.get("")
async def list_jobs(user=Depends(require("jobs:read")), job_type: str | None = None, status: str | None = None,
                    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100)):
    filt = {}
    if job_type:
        filt["job_type"] = job_type
    if status:
        filt["status"] = status
    db = get_db()
    total = await db.jobs.count_documents(filt)
    rows = await db.jobs.find(filt, {"logs": 0}).sort("created_at", -1).skip((page - 1) * page_size).to_list(page_size)
    return {"items": serialize(rows), "total": total, "page": page, "page_size": page_size}


@router.get("/{job_id}")
async def get_job(job_id: str, user=Depends(require("jobs:read"))):
    job = await get_db().jobs.find_one({"_id": oid(job_id)})
    if not job:
        raise HTTPException(404, "Job not found")
    return mr.job_public(job, with_logs=True)


@router.post("/{job_id}/cancel")
async def cancel(job_id: str, request: Request, user=Depends(require("jobs:execute"))):
    if await mr.cancel_job(job_id):
        return {"ok": True}
    # The job may be running on another instance behind the load balancer: forward the request there.
    job = await get_db().jobs.find_one({"_id": oid(job_id)}, {"instance": 1, "status": 1})
    if job and job.get("status") in ("queued", "running") and job.get("instance") != cluster.INSTANCE_ID \
            and not request.headers.get("x-forwarded-by"):
        url = await cluster.instance_url(job["instance"]) if job.get("instance") else None
        if url:
            return await cluster.forward(request, url)
    raise HTTPException(409, "Job is not running")


@router.post("/{job_id}/retry", status_code=201)
async def retry(job_id: str, user=Depends(require("jobs:execute"))):
    job = await get_db().jobs.find_one({"_id": oid(job_id)})
    if not job:
        raise HTTPException(404, "Job not found")
    if job["status"] not in ("failed", "cancelled"):
        raise HTTPException(409, "Only failed or cancelled jobs can be retried")
    try:
        new = await mr.start_job(job["job_type"], [d["id"] for d in job["input_datasets"]], None, user)
    except (ValueError, RuntimeError) as e:
        raise HTTPException(422, str(e))
    return mr.job_public(new)


@router.get("/{job_id}/results")
async def results(job_id: str, user=Depends(require("jobs:read")), record_type: str | None = None,
                  key: str | None = None, page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=1000)):
    filt = {"job_id": job_id}
    if record_type:
        filt["record_type"] = record_type
    if key:
        filt["key"] = {"$regex": key, "$options": "i"}
    db = get_db()
    total = await db.analytics_results.count_documents(filt)
    types = await db.analytics_results.distinct("record_type", {"job_id": job_id})
    rows = await db.analytics_results.find(filt, {"_id": 0, "record_type": 1, "key": 1, "values": 1}) \
        .sort([("record_type", 1), ("key", 1)]).skip((page - 1) * page_size).to_list(page_size)
    return {"items": rows, "total": total, "record_types": sorted(types), "page": page, "page_size": page_size}
