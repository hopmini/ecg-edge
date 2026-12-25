"""Admin-owned private research jobs; runtime telemetry is not experiment evidence."""
import csv
import hashlib
import io
import json
import os
import re
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func

from application.config import BASE_DIR
from application.database import get_db
from application.models import EdgeMetric
from application.services.auth_service import require_roles

router = APIRouter(prefix="/api/v1/benchmark", tags=["benchmark"], dependencies=[Depends(require_roles("admin"))])
_LOCK = threading.RLock()
# ponytail: one application process; use cross-process leases before multiple workers.
_RUNNER = ThreadPoolExecutor(max_workers=1, thread_name_prefix="private-benchmark")
_STARTED = False
_ROOT = Path(os.getenv("BENCHMARK_RUN_ROOT", Path(BASE_DIR) / "data/research/benchmark_runs"))


class BenchmarkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    windows: int = Field(default=5, ge=1, le=120, strict=True)
    repetitions: int = Field(default=5, ge=1, le=10, strict=True)
    devices: int = Field(default=1, ge=1, le=10, strict=True)
    source: str = Field(default="synthetic", pattern="^(synthetic|mitbih)$")
    record: str = Field(default="101", pattern="^[0-9]{3}$")
    scenario: str = Field(default="clean", pattern="^(clean|noise|lead_off|tachycardia)$")
    precision: str = Field(default="INT8", pattern="^(FP32|INT8)$")
    simulated_wan_rtt_ms: float = Field(default=0, ge=0, le=500)
    outage_seconds: float = Field(default=0, ge=0, le=120)
    outage_after_seconds: float = Field(default=3, ge=0, le=30)
    protocol: str = Field(default="offline_replay_compute_only", pattern="^(offline_replay_compute_only|realtime_acquisition)$")
    preview: bool = True
    sqi_gate: bool = True
    smoke: bool = False
    warmup_windows: int = Field(default=1, ge=1, le=3, strict=True)
    seed: int = Field(default=42, ge=0, le=2**32-1, strict=True)
    start_sample: int = Field(default=0, ge=0, le=600000, strict=True)


def _root():
    path = _ROOT.resolve()
    if path.is_relative_to(Path(BASE_DIR, "static").resolve()):
        raise HTTPException(503, "Private benchmark storage required")
    path.mkdir(parents=True, mode=0o700, exist_ok=True)
    os.chmod(path, 0o700)
    return path


def _job_path(run_id):
    if not re.fullmatch(r"job-[a-f0-9]{32}", run_id):
        raise HTTPException(404, "Research run not found")
    return _root() / (run_id + ".json")


def _read_job(run_id, user):
    try:
        job = json.loads(_job_path(run_id).read_text())
    except (OSError, ValueError):
        raise HTTPException(404, "Research run not found") from None
    if job["owner_user_id"] != user.id:
        raise HTTPException(404, "Research run not found")
    return job


def _work(path):
    from jobs.run_benchmark import _write, run_benchmark
    with _LOCK:
        job = json.loads(path.read_text())
        job["status"] = "running"
        _write(path, job)
    try:
        result = run_benchmark(**job["config"], run_id=job["run_id"], output_dir=path.parent)
        job["status"] = result["status"]
    except Exception as exc:
        from jobs.run_benchmark import _failure_code
        job["status"], job["error_code"] = "failed", _failure_code(exc)
    with _LOCK:
        _write(path, job)


def _recover():
    global _STARTED
    from jobs.run_benchmark import _write
    with _LOCK:
        if _STARTED:
            return
        _STARTED = True
        for path in _root().glob("job-*.json"):
            job = json.loads(path.read_text())
            if job["status"] == "running":
                job.update(status="failed", error_code="interrupted")
                _write(path, job)
            elif job["status"] == "queued":
                _RUNNER.submit(_work, path)


def _public(job):
    return {key: job[key] for key in ("run_id", "status", "config", "error_code") if key in job}


@router.post("/run", status_code=202)
def trigger_benchmark_run(body: BenchmarkRequest | None = None, user=Depends(require_roles("admin"))):
    from jobs.run_benchmark import _write, validate_options
    options = (body or BenchmarkRequest()).model_dump()
    try:
        validate_options(options)
    except ValueError:
        raise HTTPException(422, "Experiment bounds or acquisition protocol invalid") from None
    with _LOCK:
        _recover()
        pending = sum(json.loads(path.read_text())["status"] in ("queued", "running") for path in _root().glob("job-*.json"))
        if pending >= 8:
            raise HTTPException(429, "Research queue full")
        run_id = "job-" + uuid.uuid4().hex
        job = {"run_id": run_id, "status": "queued", "owner_user_id": user.id, "config": options}
        path = _job_path(run_id)
        _write(path, job)
        _RUNNER.submit(_work, path)
    return _public(job)


@router.get("/runs")
def list_benchmark_runs(limit: int = 20, offset: int = 0, user=Depends(require_roles("admin"))):
    if not 1 <= limit <= 100 or offset < 0:
        raise HTTPException(422, "Pagination invalid")
    _recover()
    rows = [json.loads(path.read_text()) for path in _root().glob("job-*.json")]
    rows = sorted((row for row in rows if row["owner_user_id"] == user.id), key=lambda row: row["run_id"], reverse=True)
    return {"objects": [_public(row) for row in rows[offset:offset+limit]], "total": len(rows)}


@router.get("/runs/{run_id}")
def benchmark_run_status(run_id: str, user=Depends(require_roles("admin"))):
    _recover()
    job = _read_job(run_id, user)
    result = _public(job)
    summary_path = _root() / run_id / "summary.json"
    if summary_path.is_file():
        summary = json.loads(summary_path.read_text())
        result["result"] = {key: summary[key] for key in ("run_id", "status", "evidence_class", "modes", "savings_pct", "measured_savings_pct", "measurement_boundary", "limits") if key in summary}
    return result


@router.get("/runs/{run_id}/export")
def export_benchmark_run(run_id: str, user=Depends(require_roles("admin")), db=Depends(get_db)):
    from application.models import AuditLog
    job = _read_job(run_id, user)
    root = _root() / run_id
    try:
        manifest = json.loads((root / "manifest.json").read_text())
        path = root / "observations.csv"
        blob = path.read_bytes()
        if job["status"] not in ("completed", "failed") or manifest["files"]["observations.csv"] != hashlib.sha256(blob).hexdigest():
            raise ValueError("artifact_unverified")
    except (OSError, ValueError, KeyError):
        raise HTTPException(409, "Research export unavailable") from None
    # Existing audit schema stores identifiers only, never paths or raw inputs.
    db.add(AuditLog(actor_username=user.username, actor_role=user.role, action="benchmark.export", resource_type="benchmark", resource_id=run_id))
    db.commit()
    return Response(blob, media_type="text/csv", headers={"Content-Disposition": "attachment; filename=benchmark.csv", "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


@router.get("/summary")
def get_benchmark_summary(db=Depends(get_db)):
    rows = db.query(EdgeMetric.processing_mode, func.count(EdgeMetric.id), func.sum(EdgeMetric.total_beats),
        func.sum(EdgeMetric.abnormal_beats), func.sum(EdgeMetric.raw_bytes_received), func.sum(EdgeMetric.cloud_bytes_sent)).filter(
        EdgeMetric.deleted.is_(False)).group_by(EdgeMetric.processing_mode).all()
    modes = {mode: {"windows": count, "total_beats": beats or 0, "abnormal_beats": abnormal or 0,
        "raw_bytes": raw or 0, "cloud_bytes": sent or 0, "bandwidth_saved_pct": None,
        "avg_inference_ms": None, "avg_end_to_end_ms": None, "p95_end_to_end_ms": None} for mode, count, beats, abnormal, raw, sent in rows}
    return {"modes": modes, "evidence_class": "runtime_telemetry_not_controlled_experiment",
            "experiment_runs_url": "/api/v1/benchmark/runs"}


@router.get("/export")
def export_benchmark_csv(db=Depends(get_db)):
    summary = get_benchmark_summary(db)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["mode", "windows", "raw_bytes", "cloud_bytes", "evidence_class"])
    for mode, row in summary["modes"].items():
        safe_mode = "'" + mode if mode and mode[0] in "=+-@\t\r" else mode
        writer.writerow([safe_mode, row["windows"], row["raw_bytes"], row["cloud_bytes"], summary["evidence_class"]])
    return Response(output.getvalue(), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=runtime_telemetry.csv", "Cache-Control": "no-store"})
