"""Bounded persistent demo intent. Binding and wall-clock expiry survive restart."""
from datetime import timedelta
import threading

from fastapi import HTTPException

from application.config import Config
from application.models import AuditLog, EdgeNode, MonitoringSession, WearableDevice
from application.models.base import new_uuid, utcnow
from application.services.access_service import get_patient

demo_lock = threading.RLock()


def require_demo():
    if Config.ENVIRONMENT not in ("demo", "test", "development"):
        raise HTTPException(403, "Demo controls require local demo/test/development")


def request_command(db, user, body):
    require_demo()
    if user.role not in ("monitor", "admin"):
        raise HTTPException(403, "Monitor or admin role required")
    with demo_lock:
        device = db.query(WearableDevice).filter_by(device_code=body.device_code, deleted=False).first()
        if device is None:
            raise HTTPException(404, "Device not found")
        node = db.query(EdgeNode).filter_by(id=device.edge_node_id, deleted=False).with_for_update().populate_existing().first()
        sessions = db.query(MonitoringSession).filter_by(device_id=device.id, status="active", deleted=False)
        session = (sessions.filter_by(id=body.session_id) if body.session_id else sessions).first()
        if node is None or session is None or session.ended_at or device.patient_id != session.patient_id:
            raise HTTPException(409, "Active target session required")
        get_patient(db, user, session.patient_id, mutate=True)
        if session.source != "synthetic":
            raise HTTPException(409, "Demo scenarios require an explicit synthetic session")
        info = dict(node.hardware_info or {})
        commands = dict(info.get("demo_commands") or {})
        previous = commands.get(session.id, {})
        history = list(info.get("demo_history") or [])
        if previous:
            history.append({**previous, "status": "superseded", "superseded_at": utcnow().isoformat()})
        # Retain at most one intent per active binding plus twenty prior observations.
        active = {row.id for row in db.query(MonitoringSession).filter_by(edge_node_id=node.id, status="active", deleted=False)}
        commands = {key: value for key, value in commands.items() if key in active}
        if len(commands) >= 100 and session.id not in commands:
            raise HTTPException(409, "Demo command capacity reached")
        now = utcnow()
        command = {**body.model_dump(), "session_id": session.id, "request_id": new_uuid(), "generation": previous.get("generation", 0) + 1,
            "actor_id": user.id, "requested_at": now.isoformat(), "start_at": now.isoformat(),
            "end_at": (now + timedelta(seconds=body.duration_seconds)).isoformat(), "status": "requested",
            "applied_at": None, "failed_at": None, "expired_at": None}
        commands[session.id] = command
        node.hardware_info = {**info, "demo_commands": commands, "demo_history": history[-20:]}
        db.add(AuditLog(actor_username=user.username, actor_role=user.role, action="demo.command", resource_type="monitoring_session",
            resource_id=session.id, metadata_json={"request_id": command["request_id"], "generation": command["generation"], "event_type": body.event_type}))
        db.commit()
        return command


def visible_command(command):
    from datetime import datetime
    value = dict(command)
    if utcnow() >= datetime.fromisoformat(value["end_at"]) and value["status"] not in ("expired", "failed"):
        value.update(status="expired", expired_at=value["end_at"])
    return value


def demo_config(node, bindings):
    if Config.ENVIRONMENT not in ("demo", "test", "development"):
        return []
    active = {row["session_id"] for row in bindings}
    return [visible_command(value) for key, value in (node.hardware_info or {}).get("demo_commands", {}).items() if key in active]
