"""Infrastructure details are admin-only; no patient enumeration or secrets."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from typing import Literal
from application.config import Config
from application.database import get_db
from application.models import EdgeNode, MonitoringSession
from application.models.base import utcnow
from application.services.auth_service import require_roles
from application.services.ecg_inference_service import get_inference_engine
from application.services.ecg_segment_service import utc
from application.services.ops_service import readiness, broker_status, disk_status, worker_status
from application.services.demo_service import demo_lock, require_demo, visible_command
from application.services.ecg_ingest_service import ingest_key
from application.services.access_service import get_patient

router = APIRouter(prefix="/api/v1/ops", tags=["operations"])


@router.get("/health")
def health(db=Depends(get_db), user=Depends(require_roles("admin"))):
    checks = readiness()
    runtime = get_inference_engine().runtime_status()
    workers = {name: worker_status(name) for name in ("edge", "scanner", "simulator")}
    nodes = []
    for node in db.query(EdgeNode).filter_by(deleted=False).limit(100):
        age = (utcnow() - utc(node.last_heartbeat_at)).total_seconds() if node.last_heartbeat_at else None
        info = node.hardware_info if isinstance(node.hardware_info, dict) else {}
        nodes.append({"node_code": node.node_code, "last_data_age_seconds": age,
            "data_state": "fresh" if age is not None and age < 30 else "stale_or_unobserved",
            "desired_mode": node.mode, "reported_mode": info.get("last_ingest_mode"),
            "model_actual": info.get("model_actual"), "offline_queue_size": node.offline_queue_size})
    broker = broker_status()
    capable = all(checks.values()) and runtime["backend"] == "onnxruntime" and all(v["state"] == "fresh" for v in workers.values()) and broker["persistence"] == "aof_enabled" and bool(nodes) and all(n["data_state"] == "fresh" for n in nodes)
    return {"core_api": "ready" if all(checks.values()) else "degraded", "checks": checks,
        "ecg_capability": "research_ready" if capable else "degraded", "model": runtime,
        "workers": workers, "nodes": nodes, "broker": broker, "disk": disk_status(),
        "providers": {"mode": Config.NOTIFICATION_MODE, "external_allowed": Config.NOTIFICATION_ALLOW_EXTERNAL,
            "telegram_configured": bool(Config.TELEGRAM_BOT_TOKEN and Config.TELEGRAM_CHAT_ID),
            "smtp_configured": bool(Config.SMTP_HOST), "availability": "not_probed", "delivery": "not_asserted"}}


@router.get("/demo/{session_id}")
def command_status(session_id: str, db=Depends(get_db), user=Depends(require_roles("admin", "monitor"))):
    require_demo()
    session = db.query(MonitoringSession).filter_by(id=session_id, deleted=False).first()
    if not session:
        raise HTTPException(404, "Session not found")
    get_patient(db, user, session.patient_id, mutate=True)
    node = db.get(EdgeNode, session.edge_node_id)
    info = node.hardware_info or {}
    command = info.get("demo_commands", {}).get(session_id)
    return {"desired": visible_command(command) if command else None,
        "history": [row for row in info.get("demo_history", []) if row["session_id"] == session_id],
        "expiry_policy": "wall_clock; cached intent expires offline; only current matching session may apply"}


class DemoReport(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: str = Field(min_length=1, max_length=36)
    session_id: str = Field(min_length=1, max_length=36)
    generation: int = Field(strict=True, ge=1)
    status: Literal["applied", "failed", "expired"]
    source: Literal["synthetic"]
    event_type: Literal["normal", "pvc", "tachycardia", "bradycardia", "lead_off", "noise", "battery", "disconnect"]
    sample_sequence: int = Field(strict=True, ge=0)
    error_code: Literal["source_unavailable", "session_ended"] | None = None


@router.post("/edge/{node_code}/demo-report")
def report_demo(node_code: str, body: DemoReport, db=Depends(get_db), key=Depends(ingest_key)):
    from application.controllers.api_model import node_access
    require_demo()
    with demo_lock:
        node = node_access(db, node_code, key, lock=True)
        db.refresh(node)
        info = dict(node.hardware_info or {})
        commands = dict(info.get("demo_commands") or {})
        command = commands.get(body.session_id)
        if not command or any(command[k] != getattr(body, k) for k in ("request_id", "generation", "event_type")):
            raise HTTPException(409, "Demo generation conflict")
        session = db.query(MonitoringSession).filter_by(id=body.session_id, edge_node_id=node.id, status="active", source="synthetic", deleted=False).first()
        if not session:
            raise HTTPException(409, "Target session no longer active")
        effective = visible_command(command)
        if effective["status"] == "expired" and body.status != "expired":
            raise HTTPException(409, "Demo command expired")
        if command["status"] in ("expired", "failed") and command["status"] != body.status:
            raise HTTPException(409, "Terminal demo command")
        if body.status == "expired" and effective["status"] != "expired":
            raise HTTPException(409, "Demo has not expired")
        updated = {**effective, "status": body.status, body.status + "_at": command.get(body.status + "_at") or utcnow().isoformat(),
            "processed_source": body.source, "sample_sequence": body.sample_sequence, "error_code": body.error_code}
        commands[body.session_id] = updated
        node.hardware_info = {**info, "demo_commands": commands}
        db.commit()
        return {"accepted": True, "report": updated}


class ModeReport(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: str = Field(min_length=1, max_length=36)
    generation: int = Field(strict=True, ge=1)
    mode: Literal["edge", "cloud_only"]
    network_simulated_down: bool


@router.post("/edge/{node_code}/mode-report")
def report_mode(node_code: str, body: ModeReport, db=Depends(get_db), key=Depends(ingest_key)):
    from application.controllers.api_model import node_access
    with demo_lock:
        node = node_access(db, node_code, key, lock=True)
        db.refresh(node)
        info = dict(node.hardware_info or {})
        desired = info.get("mode_desired") or {}
        if any(desired.get(k) != v for k, v in body.model_dump().items()):
            raise HTTPException(409, "Mode generation conflict")
        node.hardware_info = {**info, "mode_reported": {**body.model_dump(), "status": "applied", "applied_at": utcnow().isoformat()}}
        db.commit()
        return {"accepted": True}
