"""Private persisted queue with one bounded, disposable analysis child."""
import hashlib
import io
import json
import multiprocessing
import os
import re
import threading
import time
from pathlib import Path

import numpy as np
from fastapi import HTTPException

from application.config import BASE_DIR, Config
from application.models import AIAnalysisJob
from application.models.base import new_uuid, utcnow
from application.services.alert_service import evaluate_anomaly
from application.services.ecg_inference_service import ECGInferenceEngine, get_inference_engine
from application.services.ecg_signal_service import analyze_window, compute_hrv
from application.services.model_registry_service import PREPROCESSING, sha256_file

_enqueue_lock = threading.Lock()
_run_lock = threading.Lock()


def job_file(job_id, name, root=None):
    if not re.fullmatch(r"[a-f0-9-]{36}", job_id) or name not in ("input.npy", "model.onnx", "result.json"):
        raise ValueError("private_reference_invalid")
    base = Path(root or Config.AI_JOB_STORAGE_PATH).resolve()
    if base.is_relative_to(Path(BASE_DIR, "static").resolve()):
        raise ValueError("private_storage_required")
    path = (base / job_id / name).resolve()
    if path.parent != base / job_id:
        raise ValueError("private_reference_invalid")
    return path


def analyze_samples(raw, engine):
    with engine._lock:
        return _analyze_samples(raw, engine)


def _analyze_samples(raw, engine):
    samples = np.asarray(raw, dtype=np.float32)
    if samples.ndim != 1 or not 360 <= len(samples) <= 216000 or not np.isfinite(samples).all() or np.max(np.abs(samples)) > 100:
        raise ValueError("invalid_samples")
    predictions, peaks, quality, waveform, timings, analyzed = [], [], [], [], 0.0, 0
    first = None
    for offset in range(0, len(samples), 1080):
        window = samples[offset:offset + 1080]
        if len(window) < 360:
            break
        analysis = analyze_window(window, fs=360)
        analyzed += len(window)
        if first is None:
            first = analysis
            waveform = analysis["filtered"].tolist()
        quality.append(analysis["sqi_status"])
        peaks.extend(int(p) + offset for p in analysis["r_peaks"])
        preds, elapsed = engine.predict_beats(analysis["beats"], analysis["valid_peaks"], fs=360)
        for pred in preds:
            pred["r_peak"] = analysis["valid_peaks"][pred["beat_index"]] + offset
            pred["beat_index"] = len(predictions)
            predictions.append(pred)
        timings += elapsed
    sufficient = analyzed >= 360 * 300 and all(q != "poor" for q in quality) and len(peaks) >= 3
    hrv = compute_hrv(peaks if sufficient else [], 360)
    hrv.update(status="sufficient_descriptive_only" if sufficient else "insufficient_data", afib_suspect=False)
    anomaly = evaluate_anomaly(predictions, first["bpm"], sqi_score=first["sqi_score"], sqi_status=first["sqi_status"], hrv=hrv)
    runtime = engine.runtime_status()
    return {"sample_count": len(samples), "analyzed_sample_count": analyzed,
        "sample_rate_hz": 360, "unit": "mV", "bpm": first["bpm"], "sqi_score": first["sqi_score"],
        "sqi_status": first["sqi_status"], "window_sqi_status": quality, "hrv": hrv,
        "inference_ms": round(timings, 3), **runtime, "loaded_engine": runtime,
        "backend": predictions[-1]["backend"] if predictions else "not_run",
        "model_version": predictions[-1]["model_version"] if predictions else None,
        "inference_state": "ran" if predictions else "not_run", "preprocessing": PREPROCESSING,
        "beats_predictions": predictions, "data_state": "sufficient_for_research" if predictions else "insufficient_data",
        "diagnosis": anomaly or {"beat_class": None, "anomaly_type": "No research alert; normal health is not established", "severity": "info", "confidence": None},
        "raw_waveform": samples[:len(waveform)].tolist(), "filtered_waveform": waveform,
        "r_peaks": [int(p) for p in first["r_peaks"] if p < len(waveform)], "waveform_offset": 0,
        "notice": "Research analysis, not certified diagnosis. Poor signal and absent predictions cannot establish normal health."}


def _durable_write(path, blob):
    with path.open("xb") as output:
        os.chmod(path, 0o600)
        output.write(blob)
        output.flush()
        os.fsync(output.fileno())
    fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def create_job(db, user, samples, patient_id=None, session_id=None):
    # ponytail: one application process/one analysis child; use DB leases before multiple workers.
    with _enqueue_lock:
        if db.query(AIAnalysisJob).filter(AIAnalysisJob.state.in_(("queued", "running")), AIAnalysisJob.deleted.is_(False)).count() >= Config.AI_JOB_MAX_PENDING:
            raise HTTPException(429, "Analysis queue full")
        job_id = new_uuid()
        try:
            path = job_file(job_id, "input.npy")
            path.parent.mkdir(parents=True, mode=0o700)
            os.chmod(path.parent.parent, 0o700)
        except (ValueError, OSError):
            raise HTTPException(503, "Private analysis storage unavailable") from None
        try:
            buf = io.BytesIO()
            np.save(buf, np.asarray(samples, dtype=np.float32), allow_pickle=False)
            _durable_write(path, buf.getvalue())
            for directory in (path.parent.parent, path.parent.parent.parent):
                fd = os.open(directory, os.O_RDONLY)
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
            snapshot = get_inference_engine().snapshot()
            model = {"version": snapshot["model_version"], "backend": snapshot["backend"], "checksum": snapshot["checksum"],
                     "preprocessing": PREPROCESSING, "metadata": snapshot["metadata"]}
            if snapshot["backend"] == "onnxruntime":
                with Path(snapshot["model_path"]).open("rb") as source:
                    blob = source.read(Config.MODEL_MAX_BYTES + 1)
                if len(blob) > Config.MODEL_MAX_BYTES or hashlib.sha256(blob).hexdigest() != model["checksum"]:
                    raise ValueError("model_snapshot_mismatch")
                _durable_write(job_file(job_id, "model.onnx"), blob)
                model["artifact_ref"] = "model.onnx"
            metadata = {"source": "uploaded", "unit": "mV", "sample_rate_hz": 360, "sample_count": len(samples),
                "sha256": sha256_file(path)[0], "received_at": utcnow().isoformat(), "artifact_ref": "input.npy", "model": model}
            row = AIAnalysisJob(id=job_id, owner_user_id=user.id, patient_id=patient_id, session_id=session_id, state="queued", input_json=metadata)
            db.add(row)
            db.commit()
            return row
        except Exception:
            db.rollback()
            for name in ("input.npy", "model.onnx"):
                job_file(job_id, name).unlink(missing_ok=True)
            path.parent.rmdir()
            raise HTTPException(503, "Analysis input could not be saved") from None


def safe_job(row, include_result=False):
    provenance = dict(row.input_json)
    provenance.pop("artifact_ref", None)
    provenance["model"] = {key: value for key, value in provenance["model"].items() if key != "artifact_ref"}
    result = {"id": row.id, "state": row.state, "patient_id": row.patient_id, "session_id": row.session_id,
        "input": provenance, "error_code": row.error_code, "created_at": row.created_at.isoformat(),
        "started_at": row.started_at.isoformat() if row.started_at else None,
        "completed_at": row.completed_at.isoformat() if row.completed_at else None}
    if include_result:
        result["result"] = row.result_json if row.state == "completed" else None
    return result


def _analyze_child(job_id, metadata, root):
    try:
        path = job_file(job_id, "input.npy", root)
        if sha256_file(path)[0] != metadata["sha256"]:
            raise ValueError("input_changed")
        samples = np.load(path, allow_pickle=False)
        selected = metadata["model"]
        engine = ECGInferenceEngine(model_path="")
        if selected["backend"] == "onnxruntime":
            if not engine.reload_model(str(job_file(job_id, "model.onnx", root)), selected["version"], selected["checksum"]):
                raise ValueError("model_snapshot_invalid")
        result = analyze_samples(samples, engine)
        if result["loaded_engine"]["backend"] != selected["backend"] or result["loaded_engine"]["model_version"] != selected["version"]:
            raise ValueError("pinned_model_failed")
        result["input_provenance"] = {k: v for k, v in metadata.items() if k not in ("artifact_ref", "model")}
        _durable_write(job_file(job_id, "result.json", root), json.dumps(result, allow_nan=False).encode())
    except Exception:
        raise SystemExit(1) from None


class AIJobRunner:
    def __init__(self, session_factory, root=None):
        self.sessions = session_factory
        self.root = str(root or Config.AI_JOB_STORAGE_PATH)
        self.stop_event = threading.Event()
        self.thread = None

    def recover(self):
        with self.sessions() as db:
            db.query(AIAnalysisJob).filter(AIAnalysisJob.state == "running").update({AIAnalysisJob.state: "failed", AIAnalysisJob.error_code: "interrupted", AIAnalysisJob.completed_at: utcnow()})
            db.commit()

    def run_one(self):
        if not _run_lock.acquire(blocking=False):
            return False
        try:
            return self._run_one()
        finally:
            _run_lock.release()

    def _run_one(self):
        with self.sessions() as db:
            row = db.query(AIAnalysisJob).filter_by(state="queued", deleted=False).order_by(AIAnalysisJob.created_at, AIAnalysisJob.id).first()
            if row is None:
                return False
            row.state, row.started_at = "running", utcnow()
            job_id, metadata = row.id, row.input_json
            db.commit()
        child = multiprocessing.get_context("spawn").Process(target=_analyze_child, args=(job_id, metadata, self.root), daemon=True)
        error = "analysis_failed"
        try:
            child.start()
            deadline = time.monotonic() + Config.AI_JOB_TIMEOUT_SECONDS
            while child.is_alive():
                child.join(.1)
                with self.sessions() as db:
                    row = db.get(AIAnalysisJob, job_id)
                    cancelled = row.state == "cancelled"
                if cancelled or self.stop_event.is_set() or time.monotonic() >= deadline:
                    error = "interrupted" if self.stop_event.is_set() else "analysis_timeout"
                    child.terminate()
                    child.join(2)
                    if child.is_alive():
                        child.kill()
                        child.join(2)
                    break
            with self.sessions() as db:
                row = db.get(AIAnalysisJob, job_id)
                if row.state != "running":
                    job_file(job_id, "result.json", self.root).unlink(missing_ok=True)
                    return True
                if child.exitcode == 0:
                    result = json.loads(job_file(job_id, "result.json", self.root).read_text())
                    updates = {AIAnalysisJob.state: "completed", AIAnalysisJob.result_json: result}
                else:
                    updates = {AIAnalysisJob.state: "failed", AIAnalysisJob.error_code: error}
                updates[AIAnalysisJob.completed_at] = utcnow()
                db.query(AIAnalysisJob).filter_by(id=job_id, state="running").update(updates)
                db.commit()
        except Exception:
            if child.is_alive():
                child.terminate()
                child.join(2)
            with self.sessions() as db:
                db.query(AIAnalysisJob).filter_by(id=job_id, state="running").update({AIAnalysisJob.state: "failed", AIAnalysisJob.error_code: "analysis_failed", AIAnalysisJob.completed_at: utcnow()})
                db.commit()
        return True

    def _loop(self):
        while not self.stop_event.is_set():
            try:
                if self.run_one():
                    continue
            except Exception:
                pass  # Safe retry; no clinical input or exception text in logs.
            self.stop_event.wait(.5)

    def start(self):
        self.recover()
        self.thread = threading.Thread(target=self._loop, daemon=True, name="private-ai-jobs")
        self.thread.start()

    def stop(self):
        self.stop_event.set()
        if self.thread:
            self.thread.join(5)
