"""Hadoop MapReduce job management.

Jobs are Hadoop Streaming jobs (Python mapper/reducer in backend/mapreduce/jobs). Two engines:
  * hadoop - submitted to YARN with `hadoop jar hadoop-streaming.jar` (distributed, real HDFS I/O)
  * local  - the *same* scripts run as map -> sort -> reduce subprocesses on this machine.
             Recorded as engine="local" and shown as "not distributed" everywhere.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import shlex
import subprocess
import sys
import tempfile
import threading
import time
from collections import defaultdict
from pathlib import Path, PurePosixPath
from typing import Any

import httpx
from bson import ObjectId

from ..core.config import BACKEND_DIR, PROJECT_DIR, get_settings
from ..core.db import get_db, serialize, utcnow
from .storage import StorageError, get_storage
from .cluster import INSTANCE_ID, live_instances
from .ws import manager

log = logging.getLogger("earthscape.mapreduce")
JOBS_DIR = BACKEND_DIR / "mapreduce" / "jobs"

JOB_DEFINITIONS: dict[str, dict[str, Any]] = {
    "temperature_analysis": {
        "name": "Temperature Analysis", "script": "temperature", "input_category": "weather",
        "output_area": "processed/temperature",
        "description": "Average, maximum and minimum temperature by station, region, year and month "
                       "(missing TAVG derived from (TMAX+TMIN)/2 and counted).",
    },
    "precipitation_analysis": {
        "name": "Precipitation Analysis", "script": "precipitation", "input_category": "weather",
        "output_area": "processed/precipitation",
        "description": "Total and average precipitation, maximum daily rainfall, wet days, regional and "
                       "seasonal patterns.",
    },
    "climate_trends": {
        "name": "Climate Trend Analysis", "script": "trend", "input_category": "weather",
        "output_area": "analytics/trends",
        "description": "Annual means and anomalies (1991-2020 baseline), long-term OLS trend in °C/decade and "
                       "seasonal trends per station; years with <80% coverage excluded.",
    },
    "data_quality": {
        "name": "Data Quality Analysis", "script": "quality", "input_category": ["weather", "sensors"],
        "output_area": "analytics/quality",
        "description": "Missing values, duplicate station-days, invalid coordinates and timestamps, "
                       "physically implausible values and Tmin>Tmax inconsistencies.",
    },
    "ghg_analysis": {
        "name": "Greenhouse Gas Analysis", "script": "ghg", "input_category": "emissions",
        "output_area": "processed/emissions",
        "description": "CO2, CH4, N2O and total GHG by country, continent, year and gas; CO2 by source "
                       "category. Only values present in the data are aggregated.",
    },
}

PROGRESS_RE = re.compile(r"map (\d+)% reduce (\d+)%")
JOBID_RE = re.compile(r"Running job: (job_\d+_\d+)")
TRACK_RE = re.compile(r"The url to track the job: (\S+)")
COUNTER_RE = re.compile(r"reporter:counter:([^,]+),([^,]+),(-?\d+)")

_running: dict[str, dict] = {}  # job_id -> {"process": Popen|None, "cancel": bool, "app_id": str|None}


def to_wsl_path(p: Path) -> str:
    s = str(p.resolve())
    if get_settings().path_translation == "wsl" and re.match(r"^[A-Za-z]:\\", s):
        return "/mnt/" + s[0].lower() + s[2:].replace("\\", "/")
    return s.replace("\\", "/")


def hadoop_command(inner: str) -> list[str]:
    s = get_settings()
    env_script = s.hadoop_env_script or to_wsl_path(PROJECT_DIR / "infra" / "scripts" / "env.sh")
    full = f"source {shlex.quote(env_script)} >/dev/null 2>&1; {inner}"
    prefix = shlex.split(s.hadoop_shell_prefix) if s.hadoop_shell_prefix else ["bash", "-lc"]
    return prefix + [full]


async def yarn_status() -> dict[str, Any]:
    s = get_settings()
    try:
        async with httpx.AsyncClient(timeout=4) as c:
            info = (await c.get(f"{s.yarn_url}/ws/v1/cluster/info")).json()["clusterInfo"]
            m = (await c.get(f"{s.yarn_url}/ws/v1/cluster/metrics")).json()["clusterMetrics"]
        return {"connected": True, "state": info.get("state"), "hadoop_version": info.get("hadoopVersion"),
                "active_nodes": m.get("activeNodes"), "apps_running": m.get("appsRunning"),
                "apps_completed": m.get("appsCompleted"), "apps_failed": m.get("appsFailed"),
                "memory_total_mb": m.get("totalMB"), "memory_allocated_mb": m.get("allocatedMB"),
                "vcores_total": m.get("totalVirtualCores")}
    except Exception as e:
        return {"connected": False, "error": str(e)}


async def configured_engine() -> str:
    doc = await get_db().settings.find_one({"_id": "system"}) or {}
    return (doc.get("processing") or {}).get("engine") or get_settings().mapreduce_engine


async def resolve_engine(requested: str | None) -> tuple[str, str]:
    requested = requested or await configured_engine()
    storage = get_storage()
    if requested == "local":
        return "local", "Local engine requested"
    yarn = await yarn_status()
    hadoop_ok = storage.kind == "hdfs" and storage.health().get("connected") and yarn["connected"]
    if requested == "hadoop":
        if not hadoop_ok:
            raise RuntimeError("Hadoop engine requested but HDFS/YARN is not reachable "
                               f"(storage={storage.kind}, yarn={yarn.get('error', 'ok')})")
        return "hadoop", "Hadoop/YARN requested"
    if hadoop_ok:
        return "hadoop", "Auto: HDFS and YARN reachable"
    return "local", "Auto: Hadoop unavailable, used the local streaming runner (not distributed)"


def _input_globs(datasets: list[dict]) -> list[str]:
    """One glob per dataset partition depth, e.g. raw/weather/source=x/*/*/part-<id>.csv"""
    globs = set()
    for ds in datasets:
        base = ds["storage"]["normalized_base"]
        for part in ds["storage"]["normalized_parts"]:
            rel = PurePosixPath(part["path"]).relative_to(base)
            stars = ["*"] * (len(rel.parts) - 1)
            globs.add("/".join([base, *stars, rel.name]))
    return sorted(globs)


async def start_job(job_type: str, dataset_ids: list[str], engine: str | None, user: dict) -> dict:
    if job_type not in JOB_DEFINITIONS:
        raise ValueError(f"Unknown job type {job_type}")
    definition = JOB_DEFINITIONS[job_type]
    db = get_db()
    cats = definition["input_category"]
    cats = cats if isinstance(cats, list) else [cats]
    query: dict[str, Any] = {"status": "ready", "category": {"$in": cats}}
    if dataset_ids:
        query["_id"] = {"$in": [ObjectId(i) for i in dataset_ids if ObjectId.is_valid(i)]}
    datasets = await db.datasets.find(query).to_list(100)
    encrypted = [d["name"] for d in datasets if (d.get("storage") or {}).get("encrypted")]
    if dataset_ids and encrypted:
        raise ValueError(f"Restricted datasets are encrypted at rest and cannot be processed by MapReduce: {', '.join(encrypted)}")
    datasets = [d for d in datasets if not (d.get("storage") or {}).get("encrypted")]
    if not datasets:
        raise ValueError(f"No ready datasets of category {', '.join(cats)} selected for this job")
    resolved, reason = await resolve_engine(engine)
    for ds in datasets:
        if resolved == "hadoop" and ds["storage"]["backend"] != "hdfs":
            raise ValueError(f"Dataset '{ds['name']}' is stored on the local filesystem, not HDFS; re-ingest it "
                             "with HDFS available or use the local engine")
    columns = {tuple(ds.get("columns") or []) for ds in datasets}
    job = {
        "job_type": job_type, "name": definition["name"], "description": definition["description"],
        "status": "queued", "engine": resolved, "engine_reason": reason,
        "input_datasets": [{"id": str(d["_id"]), "name": d["name"], "records": d.get("record_count")} for d in datasets],
        "input_paths": _input_globs(datasets), "es_columns": ",".join(columns.pop()) if len(columns) == 1 else None,
        "progress": {"map": 0, "reduce": 0}, "logs": [], "counters": {}, "created_at": utcnow(),
        "created_by": str(user["_id"]), "created_by_name": user["full_name"], "instance": INSTANCE_ID,
    }
    res = await db.jobs.insert_one(job)
    job["_id"] = res.inserted_id
    job_id = str(res.inserted_id)
    job["output_path"] = f"{definition['output_area']}/{job_type}-{job_id}"
    await db.jobs.update_one({"_id": res.inserted_id}, {"$set": {"output_path": job["output_path"],
                             "output_location": get_storage().absolute(job["output_path"])}})
    asyncio.create_task(_run(job_id))
    return job


def _hadoop_thread(job: dict, state: dict) -> None:
    d = JOB_DEFINITIONS[job["job_type"]]
    storage = get_storage()
    s = get_settings()
    script = d["script"]
    files = ",".join(to_wsl_path(JOBS_DIR / f) for f in (f"{script}_mapper.py", f"{script}_reducer.py", "es_mr.py"))
    inputs = " ".join(f"-input {shlex.quote(storage.absolute(p))}" for p in job["input_paths"])
    cmdenv = f"-cmdenv ES_COLUMNS={shlex.quote(job['es_columns'])} " if job.get("es_columns") else ""
    out = storage.absolute(job["output_path"])
    inner = (f"hadoop jar {s.hadoop_streaming_jar} "
             f"-D mapreduce.job.name={shlex.quote('EarthScape ' + d['name'] + ' ' + str(job['_id']))} "
             f"-D mapreduce.job.reduces=2 -D mapreduce.input.fileinputformat.input.dir.recursive=true "
             # Partitioned data produces many small files; combine them into <=128 MB splits so YARN
             # starts a few map containers instead of one JVM per file (the HDFS small-files problem).
             f"-D mapreduce.input.fileinputformat.split.maxsize=134217728 -D stream.map.input.ignoreKey=true "
             f"-files {files} {cmdenv}"
             f"-inputformat org.apache.hadoop.mapred.lib.CombineTextInputFormat "
             f"-mapper {shlex.quote(s.hadoop_python + ' ' + script + '_mapper.py')} "
             f"-reducer {shlex.quote(s.hadoop_python + ' ' + script + '_reducer.py')} "
             f"{inputs} -output {shlex.quote(out)}")
    state["command"] = inner
    proc = subprocess.Popen(hadoop_command(inner), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            encoding="utf-8", errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    _running[str(job["_id"])]["process"] = proc
    for line in proc.stdout:  # type: ignore[union-attr]
        line = line.rstrip()
        if not line:
            continue
        state["logs"].append(line[:500])
        if m := PROGRESS_RE.search(line):
            state["progress"] = {"map": int(m.group(1)), "reduce": int(m.group(2))}
        if m := JOBID_RE.search(line):
            state["hadoop_job_id"] = m.group(1)
            _running[str(job["_id"])]["app_id"] = m.group(1).replace("job_", "application_")
        if m := TRACK_RE.search(line):
            state["tracking_url"] = m.group(1)
        # Final counter dump lines look like "\t\tName=value"
        if m := re.match(r"^\s+([A-Za-z_][\w ]+)=(\d+)$", line):
            state["counters"][m.group(1).strip()] = int(m.group(2))
    state["returncode"] = proc.wait()


def _local_thread(job: dict, state: dict) -> None:
    d = JOB_DEFINITIONS[job["job_type"]]
    storage = get_storage()
    script = d["script"]
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    if job.get("es_columns"):
        env["ES_COLUMNS"] = job["es_columns"]
    with tempfile.TemporaryDirectory(prefix="es-mr-") as tmp:
        tmpd = Path(tmp)
        inp = tmpd / "input.csv"
        n_files = 0
        with open(inp, "wb") as f:
            for g in job["input_paths"]:
                base = g.split("/*")[0] if "*" in g else str(PurePosixPath(g).parent)
                name = PurePosixPath(g).name
                for info in storage.walk_files(base):
                    if info.name == name:
                        block = b"\n"
                        for block in storage.stream(info.path):
                            f.write(block)
                        if not block.endswith(b"\n"):
                            f.write(b"\n")
                        n_files += 1
        state["logs"].append(f"[local] staged {n_files} input split(s), {inp.stat().st_size:,} bytes")
        state["progress"] = {"map": 5, "reduce": 0}

        def run(stage: str, stdin_path: Path, stdout_path: Path, script_file: str) -> None:
            with open(stdin_path, "rb") as i, open(stdout_path, "wb") as o:
                p = subprocess.Popen([sys.executable, "-I", str(JOBS_DIR / script_file)], stdin=i, stdout=o,
                                     stderr=subprocess.PIPE, cwd=str(JOBS_DIR), env=env,
                                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                _running[str(job["_id"])]["process"] = p
                _, err = p.communicate()
            counters: dict[str, int] = defaultdict(int)
            for line in err.decode("utf-8", "replace").splitlines():
                if m := COUNTER_RE.match(line):
                    counters[m.group(2)] += int(m.group(3))
                elif line.strip() and not line.startswith("reporter:"):
                    state["logs"].append(f"[{stage}] {line[:500]}")
            for k, v in counters.items():
                state["counters"][k] = state["counters"].get(k, 0) + v
            if p.returncode != 0:
                raise RuntimeError(f"{stage} exited with code {p.returncode}")

        # The `-I` flag isolates the interpreter, so add the jobs dir to the import path explicitly.
        env["PYTHONPATH"] = str(JOBS_DIR)
        mapped = tmpd / "map.out"
        state["logs"].append(f"[local] map: python {script}_mapper.py")
        t0 = time.time()
        run("map", inp, mapped, f"{script}_mapper.py")
        state["logs"].append(f"[local] map finished in {time.time() - t0:.1f}s")
        state["progress"] = {"map": 100, "reduce": 10}
        lines = mapped.read_bytes().splitlines(keepends=True)
        lines.sort(key=lambda l: l.split(b"\t", 1)[0])  # shuffle/sort by key (byte order, like LC_ALL=C)
        sorted_path = tmpd / "sorted.out"
        sorted_path.write_bytes(b"".join(lines))
        state["logs"].append(f"[local] sorted {len(lines):,} intermediate records")
        if _running[str(job["_id"])].get("cancel"):
            state["returncode"] = -1
            return
        out = tmpd / "part-00000"
        t0 = time.time()
        run("reduce", sorted_path, out, f"{script}_reducer.py")
        state["logs"].append(f"[local] reduce finished in {time.time() - t0:.1f}s")
        try:
            storage.delete(job["output_path"], recursive=True)
        except StorageError:
            pass
        storage.write_file(f"{job['output_path']}/part-00000", out)
        storage.write_bytes(f"{job['output_path']}/_SUCCESS", b"")
        state["progress"] = {"map": 100, "reduce": 100}
        state["returncode"] = 0


async def _flush(job_id: ObjectId, state: dict, sent: int) -> int:
    logs = state["logs"]
    update: dict[str, Any] = {"$set": {"progress": state["progress"], "counters": state["counters"],
                                       "hadoop_job_id": state.get("hadoop_job_id"),
                                       "tracking_url": state.get("tracking_url")}}
    if len(logs) > sent:
        update["$push"] = {"logs": {"$each": logs[sent:], "$slice": -600}}
    await get_db().jobs.update_one({"_id": job_id}, update)
    await manager.broadcast("jobs", "job_progress", {"id": str(job_id), "progress": state["progress"],
                                                     "logs": logs[sent:][-20:]})
    return len(logs)


async def _run(job_id: str) -> None:
    db = get_db()
    oid = ObjectId(job_id)
    job = await db.jobs.find_one({"_id": oid})
    _running[job_id] = {"process": None, "cancel": False, "app_id": None}
    state: dict[str, Any] = {"logs": [], "progress": {"map": 0, "reduce": 0}, "counters": {}, "returncode": None}
    started = utcnow()
    await db.jobs.update_one({"_id": oid}, {"$set": {"status": "running", "started_at": started}})
    await manager.broadcast("jobs", "job_status", {"id": job_id, "status": "running"})
    target = _hadoop_thread if job["engine"] == "hadoop" else _local_thread
    error: str | None = None
    thread_exc: list[BaseException] = []

    def runner():
        try:
            target(job, state)
        except BaseException as e:  # reported below
            thread_exc.append(e)

    t = threading.Thread(target=runner, daemon=True)
    t.start()
    sent = 0
    while t.is_alive():
        await asyncio.sleep(2)
        sent = await _flush(oid, state, sent)
    sent = await _flush(oid, state, sent)
    cancelled = _running.get(job_id, {}).get("cancel", False)
    if thread_exc:
        error = str(thread_exc[0])
    elif state["returncode"] != 0 and not cancelled:
        tail = [l for l in state["logs"] if "ERROR" in l or "Exception" in l or "Error" in l][-3:]
        error = f"exit code {state['returncode']}" + (": " + " | ".join(tail) if tail else "")
    finished = utcnow()
    result_summary: dict[str, Any] = {}
    status = "cancelled" if cancelled else ("failed" if error else "succeeded")
    if status == "succeeded":
        try:
            result_summary = await ingest_results(job)
        except Exception as e:
            log.exception("result ingestion failed")
            status, error = "failed", f"Job finished but results could not be read: {e}"
    await db.jobs.update_one({"_id": oid}, {"$set": {
        "status": status, "error": error, "finished_at": finished,
        "duration_seconds": round((finished - started).total_seconds(), 2), "results": result_summary}})
    await manager.broadcast("jobs", "job_status", {"id": job_id, "status": status, "error": error})
    _running.pop(job_id, None)
    if status == "failed":
        from .alerts import raise_system_alert
        await raise_system_alert("job_failure", f"Processing job failed: {job['name']}", error or "unknown error",
                                 "high", dedupe_key=f"job:{job['job_type']}")


async def ingest_results(job: dict) -> dict[str, Any]:
    storage = get_storage()
    parts = [f for f in storage.list(job["output_path"]) if f.name.startswith("part-")]
    docs, counts = [], defaultdict(int)
    for p in parts:
        text = (await asyncio.to_thread(storage.read_bytes, p.path)).decode("utf-8")
        for line in text.splitlines():
            if not line.strip():
                continue
            record_type, key, payload = line.split("\t", 2)
            docs.append({"job_id": str(job["_id"]), "job_type": job["job_type"], "engine": job["engine"],
                         "record_type": record_type, "key": key, "values": json.loads(payload)})
            counts[record_type] += 1
    db = get_db()
    if docs:
        for i in range(0, len(docs), 5000):
            await db.analytics_results.insert_many(docs[i:i + 5000], ordered=False)
    # Keep only the latest 3 successful runs' results per job type to bound storage.
    old = await db.jobs.find({"job_type": job["job_type"], "status": "succeeded"}).sort("finished_at", -1).skip(2).to_list(100)
    if old:
        await db.analytics_results.delete_many({"job_id": {"$in": [str(o["_id"]) for o in old]}})
    return {"output_files": len(parts), "records": len(docs), "by_type": dict(counts)}


async def cancel_all() -> None:
    for job_id in list(_running):
        await cancel_job(job_id)


async def cancel_job(job_id: str) -> bool:
    entry = _running.get(job_id)
    if not entry:
        return False
    entry["cancel"] = True
    if entry.get("app_id"):
        await asyncio.to_thread(subprocess.run, hadoop_command(f"yarn application -kill {entry['app_id']}"),
                                capture_output=True, timeout=60)
    proc = entry.get("process")
    if proc and proc.poll() is None:
        proc.terminate()
    return True


async def recover_interrupted_jobs() -> int:
    """Jobs left queued/running by an instance that is no longer alive (a restart or crash) are marked failed so
    they can be retried. Jobs owned by other live instances are left alone. Orphaned YARN applications are killed."""
    alive = [i["_id"] for i in await live_instances() if i["_id"] != INSTANCE_ID]
    orphan = {"status": {"$in": ["queued", "running"]}, "instance": {"$nin": alive}}
    async for j in get_db().jobs.find({**orphan, "status": "running", "hadoop_job_id": {"$ne": None}}):
        app_id = j["hadoop_job_id"].replace("job_", "application_")
        try:
            await asyncio.to_thread(subprocess.run, hadoop_command(f"yarn application -kill {app_id}"),
                                    capture_output=True, timeout=60)
        except Exception as e:
            log.warning("could not kill orphaned YARN application %s: %s", app_id, e)
    res = await get_db().jobs.update_many(orphan, {"$set": {
        "status": "failed", "error": "Interrupted by backend restart; use Retry to run again", "finished_at": utcnow()}})
    return res.modified_count


async def latest_results(job_type: str, record_type: str, query: dict | None = None, limit: int = 20000) -> tuple[dict | None, list[dict]]:
    db = get_db()
    job = await db.jobs.find_one({"job_type": job_type, "status": "succeeded"}, sort=[("finished_at", -1)])
    if not job:
        return None, []
    q = {"job_id": str(job["_id"]), "record_type": record_type, **(query or {})}
    rows = await db.analytics_results.find(q, {"_id": 0, "key": 1, "values": 1}).to_list(limit)
    return {"id": str(job["_id"]), "engine": job["engine"], "finished_at": job.get("finished_at"),
            "name": job["name"], "output_location": job.get("output_location")}, rows


def job_public(job: dict, with_logs: bool = False) -> dict:
    j = serialize(job)
    if not with_logs:
        j.pop("logs", None)
    return j
