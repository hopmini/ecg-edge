from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session

from application.config import Config
from application.database import get_db
from application.models.base import new_uuid, utcnow
from application.models.model_monitoring import DeviceAssignment, MonitoringSession
from application.models.model_device import EdgeNode, WearableDevice
from application.models.model_ecg_alert import ECGAlert
from application.models.model_edge_metric import EdgeMetric
from application.models.model_user import User
from application.services.access_service import get_patient, patient_ids
from application.services.auth_service import get_current_user, require_roles
from application.services.mutation_service import finish

router = APIRouter(prefix="/api/v1", tags=["devices"])
Mode = Literal["edge", "cloud_only"]
Inventory = Literal["available", "maintenance", "retired"]


def _safe_node(node):
    value = {key: value for key, value in node.to_dict().items() if key != "api_key"}
    if isinstance(value.get("hardware_info"), dict):
        value["hardware_info"] = {key: item for key, item in value["hardware_info"].items() if key not in ("demo_commands", "demo_history", "mode_desired", "mode_reported")}
    return value


Text255 = Annotated[str, Field(min_length=1, max_length=255)]
Code = Annotated[str, Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")]


class Mutation(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def updates(body, nullable=()):
    data = body.model_dump(exclude_unset=True)
    if any(value is None and key not in nullable for key, value in data.items()):
        raise HTTPException(422, "Null not allowed for this field")
    return data


class EdgeNodeCreate(Mutation):
    node_code: Code
    name: Text255
    location: Annotated[str, Field(max_length=255)] | None = None
    mode: Mode = "edge"
    model_version: Annotated[str, Field(min_length=1, max_length=64)] = "ecg_cnn_int8_v1"


class EdgeNodePatch(Mutation):
    node_code: Code | None = None
    name: Text255 | None = None
    location: Annotated[str, Field(max_length=255)] | None = None
    mode: Mode | None = None
    model_version: Annotated[str, Field(min_length=1, max_length=64)] | None = None


class EdgeNodeModeUpdate(Mutation):
    mode: Mode | None = None
    network_simulated_down: bool | None = None


class WearableCreate(Mutation):
    device_code: Code
    name: Text255
    sensor_type: Annotated[str, Field(min_length=1, max_length=64)] = "AD8232-ECG"
    sample_rate_hz: Literal[360] = 360
    edge_node_id: Annotated[str, Field(min_length=1, max_length=36)] | None = None
    inventory_status: Inventory = "available"


class WearablePatch(Mutation):
    device_code: Code | None = None
    name: Text255 | None = None
    sensor_type: Annotated[str, Field(min_length=1, max_length=64)] | None = None
    sample_rate_hz: Literal[360] | None = None
    edge_node_id: Annotated[str, Field(min_length=1, max_length=36)] | None = None
    inventory_status: Inventory | None = None


class Assign(Mutation):
    patient_id: str = Field(min_length=1, max_length=36)
    notes: Annotated[str, Field(max_length=10000)] | None = None
    source: Literal["synthetic", "mitbih"] = "synthetic"


class Empty(Mutation):
    pass


def node_row(db, nid):
    node = db.query(EdgeNode).filter(EdgeNode.id == nid, EdgeNode.deleted.is_(False)).with_for_update().first()
    if node is None:
        raise HTTPException(404, "Edge node not found")
    return node


def active_node(db, nid):
    node = node_row(db, nid)
    if node.status != "online":
        raise HTTPException(409, "Edge node must be active and online")
    return node


def device_row(db, did):
    device = db.query(WearableDevice).filter(WearableDevice.id == did, WearableDevice.deleted.is_(False)).with_for_update().first()
    if device is None:
        raise HTTPException(404, "Device not found")
    return device


def busy_device(db, device):
    return device.patient_id is not None or db.query(DeviceAssignment.id).filter_by(device_id=device.id, returned_at=None).first() is not None or db.query(MonitoringSession.id).filter_by(device_id=device.id, status="active").first() is not None


def node_busy(db, node):
    return db.query(WearableDevice.id).filter(WearableDevice.edge_node_id == node.id, WearableDevice.deleted.is_(False), or_(WearableDevice.patient_id.is_not(None), WearableDevice.inventory_status == "assigned")).first() is not None or db.query(DeviceAssignment.id).join(WearableDevice, WearableDevice.id == DeviceAssignment.device_id).filter(WearableDevice.edge_node_id == node.id, DeviceAssignment.returned_at.is_(None)).first() is not None or db.query(MonitoringSession.id).filter_by(edge_node_id=node.id, status="active").first() is not None


def node_query(db, user):
    q = db.query(EdgeNode).filter(EdgeNode.deleted.is_(False))
    if user.role != "admin":
        nodes = db.query(WearableDevice.edge_node_id).filter(WearableDevice.deleted.is_(False), WearableDevice.patient_id.in_(patient_ids(db, user)))
        q = q.filter(EdgeNode.id.in_(nodes))
    return q


@router.get("/edge-nodes")
def list_edge_nodes(limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    q = node_query(db, user)
    return {"objects": [_safe_node(row) for row in q.order_by(EdgeNode.created_at.desc(), EdgeNode.id).offset(offset).limit(limit)], "num_results": q.count()}


@router.get("/edge-nodes/{nid}")
def get_edge_node(nid: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    node = node_row(db, nid)
    if not node_query(db, user).filter(EdgeNode.id == nid).first():
        raise HTTPException(403, "Edge node access denied")
    return _safe_node(node)


@router.post("/edge-nodes", status_code=201)
def create_edge_node(body: EdgeNodeCreate, db: Session = Depends(get_db), current_user: User = Depends(require_roles("admin"))):
    node = EdgeNode(**body.model_dump())
    db.add(node)
    finish(db, current_user, "edge_node.create", node)
    return _safe_node(node)


@router.patch("/edge-nodes/{nid}")
def patch_edge_node(nid: str, body: EdgeNodePatch, db: Session = Depends(get_db), user=Depends(require_roles("admin"))):
    data = updates(body, ("location",))
    node = node_row(db, nid)
    if "node_code" in data and data["node_code"] != node.node_code:
        history = db.query(MonitoringSession.id).filter_by(edge_node_id=nid).first()
        recorded = db.query(ECGAlert.id).filter_by(edge_node_code=node.node_code).first() or db.query(EdgeMetric.id).filter_by(edge_node_code=node.node_code).first()
        mapped = db.query(WearableDevice.id).filter_by(edge_node_id=nid).first()
        if history or recorded or mapped or node.last_heartbeat_at is not None:
            raise HTTPException(409, "Node code is immutable after use")
    for key, value in data.items():
        setattr(node, key, value)
    finish(db, user, "edge_node.update", node, metadata={"changed_fields": sorted(data)})
    return _safe_node(node)


@router.delete("/edge-nodes/{nid}")
def delete_edge_node(nid: str, db: Session = Depends(get_db), user=Depends(require_roles("admin"))):
    node = node_row(db, nid)
    if node_busy(db, node):
        raise HTTPException(409, "Node has active devices or sessions")
    node.deleted = True
    finish(db, user, "edge_node.delete", node)
    return {"message": "Edge node deleted", "id": node.id}


@router.post("/edge-nodes/{node_code}/mode")
def update_edge_node_mode(node_code: str, body: EdgeNodeModeUpdate, db: Session = Depends(get_db), current_user: User = Depends(require_roles("admin"))):
    data = updates(body)
    if "network_simulated_down" in data and Config.ENVIRONMENT not in ("development", "test", "demo"):
        raise HTTPException(403, "Network simulation requires development, test or demo environment")
    node = db.query(EdgeNode).filter_by(node_code=node_code, deleted=False).with_for_update().first()
    if node is None:
        raise HTTPException(404, "Edge node not found")
    for key, value in data.items():
        setattr(node, key, value)
    info = dict(node.hardware_info or {})
    node.hardware_info = {**info, "mode_desired": {"request_id": new_uuid(),
        "generation": (info.get("mode_desired") or {}).get("generation", 0) + 1,
        "mode": node.mode, "network_simulated_down": node.network_simulated_down,
        "actor_id": current_user.id, "requested_at": utcnow().isoformat(), "status": "requested"}}
    finish(db, current_user, "edge_node.mode_change", node, metadata={"changed_fields": sorted(data)})
    # ponytail: configuration is desired state; Edge acknowledgement arrives in later worker task.
    return {**_safe_node(node), "configuration_status": "requested"}


def device_query(db, user):
    q = db.query(WearableDevice).filter(WearableDevice.deleted.is_(False))
    if user.role != "admin":
        q = q.filter(WearableDevice.patient_id.in_(patient_ids(db, user)))
    return q


def available_query(db):
    assignments = db.query(DeviceAssignment.device_id).filter(DeviceAssignment.returned_at.is_(None))
    sessions = db.query(MonitoringSession.device_id).filter(MonitoringSession.status == "active")
    return db.query(WearableDevice).join(EdgeNode, EdgeNode.id == WearableDevice.edge_node_id).filter(WearableDevice.deleted.is_(False), WearableDevice.inventory_status == "available", WearableDevice.patient_id.is_(None), WearableDevice.id.not_in(assignments), WearableDevice.id.not_in(sessions), EdgeNode.deleted.is_(False), EdgeNode.status == "online")


@router.get("/devices")
def list_devices(available: bool = False, limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if available and user.role not in ("monitor", "admin"):
        raise HTTPException(403, "Monitor or admin role required")
    q = available_query(db) if available else device_query(db, user)
    rows = [row.to_dict() for row in q.order_by(WearableDevice.created_at.desc(), WearableDevice.id).offset(offset).limit(limit)]
    if available:
        safe = {"id", "device_code", "name", "sensor_type", "sample_rate_hz", "edge_node_id", "inventory_status", "status", "battery_level"}
        rows = [{key: value for key, value in row.items() if key in safe} for row in rows]
    return {"objects": rows, "num_results": q.count()}


@router.get("/devices/{did}")
def get_device(did: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    row = device_row(db, did)
    if not device_query(db, user).filter(WearableDevice.id == did).first():
        raise HTTPException(403, "Device access denied")
    return row.to_dict()


@router.post("/devices", status_code=201)
def create_device(body: WearableCreate, db: Session = Depends(get_db), user=Depends(require_roles("admin"))):
    if body.edge_node_id:
        active_node(db, body.edge_node_id)
    row = WearableDevice(**body.model_dump())
    db.add(row)
    return finish(db, user, "device.create", row)


@router.patch("/devices/{did}")
def patch_device(did: str, body: WearablePatch, db: Session = Depends(get_db), user=Depends(require_roles("admin"))):
    data = updates(body, ("edge_node_id",))
    row = device_row(db, did)
    busy = busy_device(db, row)
    if busy and (("edge_node_id" in data and data["edge_node_id"] != row.edge_node_id) or ("inventory_status" in data and data["inventory_status"] != row.inventory_status)):
        raise HTTPException(409, "Cannot reassign or change inventory of an assigned device")
    if "edge_node_id" in data and data["edge_node_id"]:
        active_node(db, data["edge_node_id"])
    if "device_code" in data and data["device_code"] != row.device_code:
        history = db.query(DeviceAssignment.id).filter_by(device_id=did).first() or db.query(MonitoringSession.id).filter_by(device_id=did).first() or db.query(ECGAlert.id).filter_by(device_code=row.device_code).first() or db.query(EdgeMetric.id).filter_by(device_code=row.device_code).first()
        if history or busy or row.last_seen_at is not None:
            raise HTTPException(409, "Device code is immutable after use")
    for key, value in data.items():
        setattr(row, key, value)
    return finish(db, user, "device.update", row, metadata={"changed_fields": sorted(data)})


@router.delete("/devices/{did}")
def delete_device(did: str, db: Session = Depends(get_db), user=Depends(require_roles("admin"))):
    row = device_row(db, did)
    if busy_device(db, row):
        raise HTTPException(409, "Device has an active assignment or session")
    row.deleted = True
    finish(db, user, "device.delete", row)
    return {"message": "Device deleted", "id": row.id}


@router.post("/devices/{did}/assign", status_code=201)
def assign_device(did: str, body: Assign, db: Session = Depends(get_db), user=Depends(require_roles("admin", "monitor"))):
    device = device_row(db, did)
    if device.inventory_status != "available" or busy_device(db, device):
        raise HTTPException(409, "Device unavailable")
    if device.edge_node_id is None:
        raise HTTPException(409, "Device requires an active Edge node")
    node = active_node(db, device.edge_node_id)
    get_patient(db, user, body.patient_id, mutate=True)
    other = db.query(DeviceAssignment.id).filter_by(patient_id=body.patient_id, returned_at=None).first()
    legacy = db.query(WearableDevice.id).filter(WearableDevice.deleted.is_(False), WearableDevice.patient_id == body.patient_id).first()
    if other or legacy:
        raise HTTPException(409, "Wearer already has an active wearable")
    assignment = DeviceAssignment(id=new_uuid(), device_id=did, patient_id=body.patient_id, doctor_id=user.id, notes=body.notes)
    db.add(assignment)
    session = MonitoringSession(patient_id=body.patient_id, device_id=did, edge_node_id=device.edge_node_id, assignment_id=assignment.id, sample_rate_hz=device.sample_rate_hz, source=body.source, config_json={"edge_mode": node.mode})
    device.patient_id, device.inventory_status = body.patient_id, "assigned"
    db.add(session)
    result = finish(db, user, "device.assigned", assignment)
    result["session_id"] = session.id
    return result


def close_assignment(db, user, device, *, session_id=None):
    assignment = db.query(DeviceAssignment).filter_by(device_id=device.id, returned_at=None).with_for_update().first()
    if assignment is None:
        raise HTTPException(409, "No active assignment; legacy ownership requires reconciliation")
    get_patient(db, user, assignment.patient_id, mutate=True)
    session = db.query(MonitoringSession).filter_by(assignment_id=assignment.id, status="active").with_for_update().first()
    if session_id is not None and (session is None or session.id != session_id):
        raise HTTPException(409, "Monitoring session is not active")
    now = utcnow()
    assignment.returned_at = now
    if session is not None:
        session.status, session.ended_at = "completed", now
    device.patient_id, device.inventory_status = None, "available"
    return finish(db, user, "device.returned", assignment)


@router.post("/devices/{did}/return")
def return_device(did: str, body: Empty, db: Session = Depends(get_db), user=Depends(require_roles("admin", "monitor"))):
    return close_assignment(db, user, device_row(db, did))


def history_query(db, user, model):
    q = db.query(model)
    if user.role != "admin":
        q = q.filter(model.patient_id.in_(patient_ids(db, user)))
    return q


def history_dict(db, user, row):
    data = row.to_dict()
    if user.role == "admin" and not patient_ids(db, user).filter_by(id=row.patient_id).first():
        data.pop("notes", None)
        data.pop("config_json", None)
    return data


@router.get("/device-assignments")
def list_assignments(limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0), db: Session = Depends(get_db), user=Depends(get_current_user)):
    q = history_query(db, user, DeviceAssignment)
    return {"objects": [history_dict(db, user, row) for row in q.order_by(DeviceAssignment.assigned_at.desc(), DeviceAssignment.id).offset(offset).limit(limit)], "num_results": q.count()}


@router.get("/monitoring-sessions")
def list_sessions(limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0), db: Session = Depends(get_db), user=Depends(get_current_user)):
    q = history_query(db, user, MonitoringSession)
    return {"objects": [history_dict(db, user, row) for row in q.order_by(MonitoringSession.started_at.desc(), MonitoringSession.id).offset(offset).limit(limit)], "num_results": q.count()}


@router.post("/monitoring-sessions/{sid}/stop")
def stop_session(sid: str, body: Empty, db: Session = Depends(get_db), user=Depends(require_roles("admin", "monitor"))):
    session = db.get(MonitoringSession, sid)
    if session is None:
        raise HTTPException(404, "Monitoring session not found")
    get_patient(db, user, session.patient_id, mutate=True)
    return close_assignment(db, user, device_row(db, session.device_id), session_id=sid)
