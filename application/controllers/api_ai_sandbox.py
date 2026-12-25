"""Private research-only analysis; uploads never substitute synthetic presets."""
import csv
import io
from typing import Annotated, Literal

import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy.orm import Session

from application.config import Config
from application.database import get_db
from application.models import AIAnalysisJob, MonitoringSession, User
from application.services.access_service import get_patient, patient_ids
from application.services.auth_service import get_current_user, require_roles
from application.services.ai_analysis_service import analyze_samples, create_job, job_file, safe_job
from application.services.ecg_inference_service import get_inference_engine
from application.services.groq_ecg_service import explain_ecg, groq_status
from application.services.model_registry_service import sha256_file
from jobs.wearable_simulator import generate_synthetic_beat

router = APIRouter(prefix="/api/v1/ai", tags=["ai-sandbox"])
Sample = Annotated[float, Field(strict=True, allow_inf_nan=False, ge=-100, le=100)]


@router.get("/runtime")
def analysis_runtime(_: User = Depends(require_roles("admin", "monitor"))):
    return {**get_inference_engine().runtime_status(), "scope": "cloud_analysis",
            "decision_rules": {"bpm_low_default": Config.DEFAULT_BPM_LOW,
                "bpm_high_default": Config.DEFAULT_BPM_HIGH, "poor_signal_below": 0.4,
                "wearer_thresholds_override_defaults": True},
            "confidence_calibrated": False, "groq": groq_status()}


class ECGAnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    samples: list[Sample] | None = Field(default=None, min_length=360, max_length=10800)
    sample_rate_hz: int = Field(default=360, strict=True, ge=360, le=360)
    unit: Literal["mV"] = "mV"
    preset: Literal["normal", "pvc", "tachycardia", "lead_off"] | None = None
    seed: int = Field(default=42, strict=True, ge=0, le=2147483647)

    @model_validator(mode="after")
    def one_source(self):
        if self.samples is not None and self.preset is not None:
            raise ValueError("Choose samples or preset")
        if "samples" in self.model_fields_set and self.samples is None:
            raise ValueError("Explicit samples cannot be null")
        return self


class ECGUploadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    filename: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
    samples: list[Sample] | None = Field(default=None, min_length=360, max_length=216000)
    csv: str | None = Field(default=None, max_length=4 * 1024 * 1024)
    sample_rate_hz: int = Field(strict=True, ge=360, le=360)
    unit: Literal["mV"]
    source: Literal["uploaded"] = "uploaded"
    patient_id: str | None = Field(default=None, max_length=36)
    session_id: str | None = Field(default=None, max_length=36)

    @field_validator("filename")
    @classmethod
    def filename_only(cls, value):
        if ".." in value:
            raise ValueError("Filename cannot contain path components")
        return value

    @model_validator(mode="after")
    def parse_upload(self):
        if (self.samples is None) == (self.csv is None):
            raise ValueError("Exactly one samples or CSV input required")
        if self.csv is not None:
            values = []
            for index, row in enumerate(csv.reader(io.StringIO(self.csv))):
                if index == 0 and row == ["mV"]:
                    continue
                if len(row) != 1 or len(values) >= 216000:
                    raise ValueError("CSV requires one bounded mV column")
                try:
                    value = float(row[0])
                except (ValueError, OverflowError):
                    raise ValueError("Invalid ECG sample") from None
                if not np.isfinite(value) or abs(value) > 100:
                    raise ValueError("Invalid ECG sample")
                values.append(value)
            if len(values) < 360:
                raise ValueError("At least 360 samples required")
            self.samples = values
        return self


def _build_preset_signal(preset: str, fs: int = 360, seed: int = 42):
    if preset == "lead_off":
        return np.random.default_rng(seed).normal(0, 0.002, size=fs * 3).tolist()
    schedule = {"normal": [("N", .82)] * 4, "tachycardia": [("N", .40)] * 7,
                "pvc": [("N", .80), ("V", .62), ("N", .82), ("V", .60)]}
    return np.concatenate([generate_synthetic_beat(fs=fs, beat_type=kind, duration_s=duration)
                           for kind, duration in schedule[preset]]).tolist()


@router.post("/analyze")
def analyze_ecg_sandbox(body: ECGAnalyzeRequest):
    preset = body.preset or "pvc"
    raw = body.samples if body.samples is not None else _build_preset_signal(preset, seed=body.seed)
    result = analyze_samples(raw, get_inference_engine())
    result["input"] = {"source": "uploaded" if body.samples is not None else "synthetic_preset",
        "preset": preset if body.samples is None else None, "seed": body.seed if body.samples is None else None,
        "sample_rate_hz": 360, "unit": "mV"}
    return result


@router.post("/explain")
def explain_sandbox(body: ECGAnalyzeRequest, user: User = Depends(require_roles("admin", "monitor"))):
    return explain_ecg(analyze_ecg_sandbox(body), user.id)






def _scope_reference(db, user, patient_id, session_id):
    session = None
    if session_id:
        session = db.query(MonitoringSession).filter_by(id=session_id, deleted=False).first()
        if session is None or (patient_id and session.patient_id != patient_id):
            raise HTTPException(403, "Analysis session scope denied")
        patient_id = patient_id or session.patient_id
    if patient_id:
        get_patient(db, user, patient_id, physician=True)
    return patient_id


def _owned_jobs(db, user):
    if user.role not in ("admin", "monitor"):
        raise HTTPException(403, "Monitor role required")
    live_sessions = db.query(MonitoringSession.id).filter(MonitoringSession.deleted.is_(False), MonitoringSession.patient_id == AIAnalysisJob.patient_id)
    return db.query(AIAnalysisJob).filter(AIAnalysisJob.deleted.is_(False), AIAnalysisJob.owner_user_id == user.id,
        (AIAnalysisJob.patient_id.is_(None)) | AIAnalysisJob.patient_id.in_(patient_ids(db, user)),
        AIAnalysisJob.session_id.is_(None) | AIAnalysisJob.session_id.in_(live_sessions))


def _job(db, user, job_id):
    row = _owned_jobs(db, user).filter(AIAnalysisJob.id == job_id).first()
    if not row:
        raise HTTPException(404, "Analysis job not found")
    _scope_reference(db, user, row.patient_id, row.session_id)
    return row


@router.post("/jobs", status_code=202)
def upload_analysis(body: ECGUploadRequest, db: Session = Depends(get_db), user: User = Depends(require_roles("admin", "monitor"))):
    patient_id = _scope_reference(db, user, body.patient_id, body.session_id)
    return safe_job(create_job(db, user, body.samples, patient_id, body.session_id))


@router.get("/jobs")
def list_analysis_jobs(db: Session = Depends(get_db), user: User = Depends(get_current_user), limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0)):
    query = _owned_jobs(db, user)
    rows = query.order_by(AIAnalysisJob.created_at.desc(), AIAnalysisJob.id).offset(offset).limit(limit).all()
    return {"objects": [safe_job(row) for row in rows], "num_results": query.count(), "limit": limit, "offset": offset}


@router.get("/jobs/{job_id}")
def analysis_job(job_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return safe_job(_job(db, user, job_id), include_result=True)


@router.post("/jobs/{job_id}/explain")
def explain_job(job_id: str, db: Session = Depends(get_db), user: User = Depends(require_roles("admin", "monitor"))):
    row = _job(db, user, job_id)
    if row.state != "completed" or row.result_json is None:
        raise HTTPException(409, "Phân tích ECG chưa hoàn tất.")
    return explain_ecg({**row.result_json, "input": {"source": "uploaded"}}, user.id)


@router.get("/jobs/{job_id}/waveform")
def analysis_waveform(job_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user), offset: int = Query(0, ge=0), limit: int = Query(1080, ge=1, le=10800)):
    row = _job(db, user, job_id)
    try:
        if sha256_file(job_file(row.id, "input.npy"))[0] != row.input_json["sha256"]:
            raise ValueError("input_changed")
        samples = np.load(job_file(row.id, "input.npy"), allow_pickle=False, mmap_mode="r")
        return {"samples": samples[offset:offset + limit].tolist(), "offset": offset, "total_samples": row.input_json["sample_count"], "unit": "mV", "sample_rate_hz": 360}
    except (OSError, ValueError):
        raise HTTPException(409, "Private input unavailable") from None


@router.get("/jobs/{job_id}/download")
def download_analysis(job_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = _job(db, user, job_id)
    if row.state != "completed" or row.result_json is None:
        raise HTTPException(409, "Analysis result unavailable")
    return JSONResponse(row.result_json, headers={"Content-Disposition": 'attachment; filename="ecg-analysis.json"',
        "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


@router.post("/jobs/{job_id}/cancel")
def cancel_analysis(job_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = _job(db, user, job_id)
    if row.state not in ("queued", "running", "cancelled"):
        raise HTTPException(409, "Analysis already finished")
    from application.models.base import utcnow
    changed = db.query(AIAnalysisJob).filter(AIAnalysisJob.id == row.id, AIAnalysisJob.state.in_(("queued", "running", "cancelled"))).update(
        {AIAnalysisJob.state: "cancelled", AIAnalysisJob.completed_at: utcnow()})
    if not changed:
        raise HTTPException(409, "Analysis already finished")
    db.commit()
    return safe_job(row)
