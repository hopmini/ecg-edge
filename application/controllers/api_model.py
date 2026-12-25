"""Quản lý vòng đời mô hình Edge AI (FP32/INT8) và cấu hình đồng bộ OTA cho Edge Node."""

import hashlib
import hmac
import io
import threading
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from application.config import Config
from application.database import get_db
from application.models.model_ai_model import AIModel
from application.models.model_device import EdgeNode, WearableDevice
from application.models.model_wearer import Wearer
from application.models.model_user import AuditLog, User
from application.models.base import new_uuid, utcnow
from application.models import DeviceAssignment, MonitoringSession
from application.services.ecg_ingest_service import ingest_key
from application.services.ecg_segment_service import utc
from application.services.auth_service import require_roles
from application.services.ecg_inference_service import get_inference_engine
from application.services.model_registry_service import verified_run

router = APIRouter(prefix="/api/v1", tags=["ai-models"])
_deployment_lock = threading.RLock()


class RegisterModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,60}$")
    precision: Literal["FP32", "INT8"]


class DeployModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    node_codes: list[str] = Field(min_length=1, max_length=100)
    action: Literal["deploy", "rollback"] = "deploy"


class DeploymentReport(BaseModel):
    model_config = ConfigDict(extra="forbid")
    deployment_id: str = Field(max_length=36)
    generation: int = Field(ge=1, strict=True)
    sequence: int = Field(ge=1, strict=True)
    version: str = Field(max_length=64)
    checksum: str = Field(pattern=r"^[a-f0-9]{64}$")
    state: Literal["downloading", "validated", "applied", "failed", "rolled_back"]
    actual_version: str = Field(max_length=64)
    actual_checksum: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    backend: Literal["onnxruntime", "heuristic_fallback"]
    error_code: Literal["download_failed", "model_validation_failed", "local_commit_failed", "runtime_inference_failed"] | None = None


def safe_model(model):
    data = {key: getattr(model, key) for key in ("id", "version", "name", "architecture", "precision", "dataset_name", "is_active")}
    provenance = model.provenance_json or {"status": "legacy_unverified", "metric_provenance": "unverified"}
    data["provenance"] = provenance
    for key in ("accuracy", "macro_f1", "weighted_f1", "trained_samples", "file_size_kb", "per_class_metrics_json", "confusion_matrix_json"):
        data[key] = getattr(model, key) if provenance.get("status") == "verified" else None
    data["avg_latency_ms"] = None  # Saved research timings are not measured deployment latency.
    return data


def _model(db, model_id):
    model = db.query(AIModel).filter_by(id=model_id, deleted=False).first()
    if not model:
        raise HTTPException(404, "AI model not found")
    return model


def artifact_path(model):
    provenance = model.provenance_json or {}
    if provenance.get("status") != "verified" or provenance.get("run_id") not in Config.MODEL_APPROVED_RUNS or model.precision not in ("FP32", "INT8"):
        raise HTTPException(409, "Model provenance is unverified")
    root = Path(Config.MODEL_RESEARCH_DIR).resolve()
    path = (root / provenance["run_id"] / ("model_" + model.precision.lower() + ".onnx")).resolve()
    if path.parent.parent != root:
        raise HTTPException(409, "Model artifact unavailable")
    return path


def node_access(db, node_code, key, *, lock=False):
    query = db.query(EdgeNode).filter_by(node_code=node_code, deleted=False)
    node = (query.with_for_update() if lock else query).first()
    if node is None:
        raise HTTPException(404, "Edge node not found")
    expected = node.api_key or (Config.EDGE_API_KEY if node.node_code == Config.EDGE_NODE_ID else None)
    if not expected or not hmac.compare_digest(expected.encode(), key.encode()):
        raise HTTPException(403, "Edge node access denied")
    return node


@router.get("/models")
def list_models(db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "monitor")), limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0)):
    query = db.query(AIModel).filter(AIModel.deleted.is_(False))
    rows = query.order_by(AIModel.is_active.desc(), AIModel.created_at.desc(), AIModel.id).offset(offset).limit(limit).all()
    return {"objects": [safe_model(r) for r in rows], "num_results": query.count(), "limit": limit, "offset": offset}


@router.post("/models/register", status_code=201)
def register_model(body: RegisterModel, db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))):
    version = body.run_id + "-" + body.precision.lower()
    if db.query(AIModel).filter_by(version=version).first():
        raise HTTPException(409, "Model version already registered")
    try:
        path, provenance, metrics = verified_run(body.run_id, body.precision)
    except (ValueError, OSError, KeyError):
        raise HTTPException(422, "Research artifact verification failed") from None
    model = AIModel(version=version, name=body.run_id, precision=body.precision, file_path=str(path),
        file_size_kb=provenance["size_bytes"] / 1024, provenance_json=provenance,
        accuracy=metrics["accuracy"], macro_f1=metrics["macro_f1"], weighted_f1=metrics["weighted_f1"],
        trained_samples=provenance["train_samples"], per_class_metrics_json=metrics["per_class"],
        confusion_matrix_json=metrics["confusion_matrix"], is_active=False)
    try:
        db.add(model)
        db.flush()
        db.add(AuditLog(actor_username=user.username, actor_role=user.role, action="model.register", resource_type="ai_model", resource_id=model.id,
                        metadata_json={"run_id": body.run_id, "precision": body.precision, "research_only": True}))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Model version already registered") from None
    except Exception:
        db.rollback()
        raise HTTPException(503, "Model registration failed") from None
    return safe_model(model)


@router.get("/models/{model_id}")
def model_detail(model_id: str, db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "monitor"))):
    return safe_model(_model(db, model_id))


def _deploy(db, model, user, body=None, select_cloud=False):
    engine = get_inference_engine()
    try:
        candidate = engine.prepare_model(artifact_path(model), model.version, model.provenance_json["artifact_sha256"], model.precision)
    except (ValueError, OSError, KeyError):
        raise HTTPException(422, "Model validation failed; current selection retained") from None
    # ponytail: one application process; distributed selection needs a shared generation/lease.
    with _deployment_lock, engine._lock:
        query = db.query(EdgeNode).filter_by(deleted=False)
        if body:
            if len(set(body.node_codes)) != len(body.node_codes):
                raise HTTPException(422, "Duplicate node target")
            query = query.filter(EdgeNode.node_code.in_(body.node_codes))
        nodes = query.order_by(EdgeNode.id).with_for_update().all()
        if body and len(nodes) != len(body.node_codes):
            raise HTTPException(404, "Target node not found")
        desired = []
        for node in nodes:
            info = dict(node.hardware_info or {})
            old = info.get("model_desired") or {}
            if body and body.action == "rollback":
                previous = info.get("model_previous") or {}
                if previous.get("version") != model.version or previous.get("checksum") != candidate["checksum"]:
                    raise HTTPException(409, "No reported previous artifact for rollback")
            deployment = {"deployment_id": new_uuid(), "generation": old.get("generation", 0) + 1,
                "model_id": model.id, "version": model.version, "checksum": candidate["checksum"],
                "precision": model.precision, "size_bytes": candidate["size_bytes"], "state": "requested",
                "action": body.action if body else "deploy", "requested_at": utcnow().isoformat(),
                "research_only": True, "limitations": model.provenance_json["limitations"]}
            node.hardware_info = {**info, "model_desired": deployment}
            node.model_version = model.version
            desired.append({"node_code": node.node_code, **deployment})
        if select_cloud:
            db.query(AIModel).filter_by(deleted=False).update({AIModel.is_active: False})
            model.is_active = True
        db.add(AuditLog(actor_username=user.username, actor_role=user.role, action="model.ota_deploy", resource_type="ai_model", resource_id=model.id,
            metadata_json={"node_codes": [n.node_code for n in nodes], "cloud_selected": select_cloud, "action": body.action if body else "deploy"}))
        before, previous = engine.snapshot(), engine.previous_model
        try:
            db.flush()
            if select_cloud:
                engine.install_candidate(candidate)
            db.commit()
        except Exception:
            db.rollback()
            for key, value in before.items():
                setattr(engine, key, value)
            engine.previous_model, engine.last_error = previous, "selection_commit_failed"
            raise HTTPException(503, "Model selection failed; previous runtime retained") from None
    return {"model": safe_model(model), "desired": desired, "nodes_applied": False,
            "cloud_runtime": engine.runtime_status(), "selection_scope": "single_process"}


@router.post("/models/{model_id}/activate")
def activate_model_ota(
    model_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin")),
):
    result = _deploy(db, _model(db, model_id), current_user, select_cloud=True)
    return {**result["model"], **result, "intent": "global_desired_legacy_activation"}


@router.post("/models/{model_id}/deploy")
def deploy_model(model_id: str, body: DeployModel, db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))):
    return _deploy(db, _model(db, model_id), user, body)


@router.get("/edge-nodes/{node_code}/model-deployment")
def deployment_status(node_code: str, db: Session = Depends(get_db), _: User = Depends(require_roles("admin"))):
    node = db.query(EdgeNode).filter_by(node_code=node_code, deleted=False).first()
    if node is None:
        raise HTTPException(404, "Edge node not found")
    info = node.hardware_info or {}
    return {key: info.get(key) for key in ("model_desired", "model_reported", "model_actual", "model_previous", "model_last_observed_at")}


@router.post("/edge/models/{node_code}/report")
def report_deployment(node_code: str, body: DeploymentReport, db: Session = Depends(get_db), key: str = Depends(ingest_key)):
    with _deployment_lock:
        node = node_access(db, node_code, key, lock=True)
        info = dict(node.hardware_info or {})
        desired, previous = info.get("model_desired") or {}, info.get("model_reported") or {}
        report = body.model_dump()
        if any(report[k] != desired.get(k) for k in ("deployment_id", "generation", "version", "checksum")):
            raise HTTPException(409, "Deployment identity or generation conflict")
        if previous.get("deployment_id") == body.deployment_id:
            if report == {k: previous.get(k) for k in report}:
                return {"accepted": True, "report": previous}
            degraded = body.state == "failed" and body.error_code == "runtime_inference_failed" and body.backend == "heuristic_fallback" and body.actual_version == "heuristic_v1" and body.actual_checksum is None
            if body.sequence <= previous["sequence"] or previous["state"] in ("applied", "rolled_back") and not degraded:
                raise HTTPException(409, "Deployment report conflict")
        if body.state in ("applied", "rolled_back"):
            if body.backend != "onnxruntime" or body.actual_version != body.version or body.actual_checksum != body.checksum or body.error_code:
                raise HTTPException(422, "Applied report requires actual validated runtime")
            if (body.state == "rolled_back") != (desired.get("action") == "rollback"):
                raise HTTPException(409, "Deployment action conflict")
            actual = info.get("model_actual")
            if actual and actual.get("backend") == "onnxruntime" and actual.get("checksum") != body.checksum:
                info["model_previous"] = actual
            info["model_actual"] = {"version": body.actual_version, "checksum": body.actual_checksum,
                "backend": body.backend, "deployment_id": body.deployment_id, "generation": body.generation}
        elif body.state == "failed" and not body.error_code:
            raise HTTPException(422, "Failed report requires safe error code")
        if body.state == "failed" and body.error_code == "runtime_inference_failed":
            if body.backend != "heuristic_fallback" or body.actual_version != "heuristic_v1" or body.actual_checksum is not None:
                raise HTTPException(422, "Runtime failure requires explicit fallback status")
            info["model_actual"] = {"version": body.actual_version, "checksum": None, "backend": body.backend,
                "deployment_id": body.deployment_id, "generation": body.generation}
        report["observed_at"] = utcnow().isoformat()
        info.update(model_reported=report, model_last_observed_at=report["observed_at"])
        node.hardware_info = info
        db.commit()
        return {"accepted": True, "report": report}


@router.get("/edge/models/{node_code}/artifact/{deployment_id}")
def download_artifact(node_code: str, deployment_id: str, db: Session = Depends(get_db), key: str = Depends(ingest_key)):
    node = node_access(db, node_code, key)
    desired = (node.hardware_info or {}).get("model_desired") or {}
    if desired.get("deployment_id") != deployment_id:
        raise HTTPException(409, "Deployment identity conflict")
    model = _model(db, desired["model_id"])
    try:
        with artifact_path(model).open("rb") as source:
            blob = source.read(Config.MODEL_MAX_BYTES + 1)
        if len(blob) != desired["size_bytes"] or hashlib.sha256(blob).hexdigest() != desired["checksum"]:
            raise ValueError("artifact_changed")
    except (OSError, ValueError):
        raise HTTPException(409, "Artifact verification failed") from None
    return StreamingResponse(iter(lambda stream=io.BytesIO(blob): stream.read(65536), b""), media_type="application/octet-stream",
        headers={"Content-Length": str(len(blob)), "X-Artifact-SHA256": desired["checksum"], "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


@router.get("/edge/config/{node_code}")
def get_edge_runtime_config(
    node_code: str,
    db: Session = Depends(get_db),
    key: str = Depends(ingest_key),
):
    """Edge Node gọi định kỳ để đồng bộ: chế độ edge/cloud_only, model OTA, cờ mất mạng và ngưỡng BPM."""
    node = node_access(db, node_code, key)
    desired = (node.hardware_info or {}).get("model_desired")
    rows = db.query(MonitoringSession, DeviceAssignment, WearableDevice, Wearer).join(
        DeviceAssignment, MonitoringSession.assignment_id == DeviceAssignment.id).join(
        WearableDevice, MonitoringSession.device_id == WearableDevice.id).join(
        Wearer, MonitoringSession.patient_id == Wearer.id).filter(
        MonitoringSession.edge_node_id == node.id, MonitoringSession.deleted.is_(False),
        MonitoringSession.status == "active", MonitoringSession.ended_at.is_(None),
        DeviceAssignment.deleted.is_(False), DeviceAssignment.returned_at.is_(None),
        WearableDevice.deleted.is_(False), WearableDevice.edge_node_id == node.id,
        WearableDevice.patient_id == MonitoringSession.patient_id,
        DeviceAssignment.patient_id == MonitoringSession.patient_id,
        DeviceAssignment.device_id == WearableDevice.id, Wearer.deleted.is_(False)).all()
    bindings = [{"session_id": s.id, "device_code": d.device_code, "source": s.source,
        "sample_rate_hz": s.sample_rate_hz, "started_at": utc(s.started_at).isoformat(),
        "ended_at": None, "bpm_low": p.bpm_low_threshold, "bpm_high": p.bpm_high_threshold}
        for s, a, d, p in rows]
    thresholds = {b["device_code"]: {"bpm_low": b["bpm_low"], "bpm_high": b["bpm_high"]} for b in bindings}
    from application.services.demo_service import demo_config

    return {
        "node_code": node_code,
        "mode": node.mode if node else Config.EDGE_MODE,
        "network_simulated_down": bool(node.network_simulated_down) if node else False,
        "active_model": {"version": desired["version"], "precision": desired["precision"], "state": "desired"} if desired else None,
        "model_desired": desired,
        "mode_desired": (node.hardware_info or {}).get("mode_desired"),
        "demo_commands": demo_config(node, bindings),
        "device_thresholds": thresholds,
        "schema_version": 1,
        "session_bindings": bindings,
    }
