import csv
import io
from datetime import datetime
from typing import Annotated, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from application.controllers.api_ecg_ingest import BeatClass
from application.database import get_db
from application.models import ECGAlert, ECGSegment, AlertNotification
from application.models.base import utcnow
from application.models.model_user import AuditLog
from application.services.auth_service import get_current_user, require_roles
from application.services.groq_ecg_service import explain_ecg
from application.services.access_service import get_patient, patient_ids
from application.services.ecg_segment_service import segment_metadata, utc

router = APIRouter(prefix="/api/v1/alerts", tags=["alerts"])
Origin = Literal["legacy", "ai", "rule", "device"]
Feedback = Literal["true_positive", "false_positive", "unreviewed"]


def alert_dict(alert):
    data = alert.to_dict()
    data["waveform_length"] = len(data.pop("waveform_json", None) or [])
    data["r_peaks_json"] = (data.get("r_peaks_json") or [])[:10800]
    data["delayed"] = bool(alert.synced_from_offline or (alert.occurred_at or alert.sampled_at) and alert.received_at and (utc(alert.received_at)-utc(alert.occurred_at or alert.sampled_at)).total_seconds() > 30)
    return data


def alert_query(db=Depends(get_db), user=Depends(get_current_user),
                severity: Literal["info", "warning", "critical"] | None = None,
                status: Literal["new", "acknowledged", "resolved"] | None = None,
                device_code: Annotated[str | None, Query(max_length=64)] = None,
                patient_id: Annotated[str | None, Query(max_length=36)] = None,
                offline_only: bool = False, source: Origin | None = None,
                since: datetime | None = None, until: datetime | None = None,
                beat_class: BeatClass | None = None):
    q = db.query(ECGAlert).filter(ECGAlert.deleted.is_(False), ECGAlert.origin.notin_(["symptom", "sos"]), ECGAlert.patient_id.in_(patient_ids(db, user)))
    for column, value in ((ECGAlert.severity, severity), (ECGAlert.status, status), (ECGAlert.device_code, device_code), (ECGAlert.origin, source), (ECGAlert.beat_class, beat_class)):
        if value is not None:
            q = q.filter(column == value)
    if patient_id:
        get_patient(db, user, patient_id)
        q = q.filter(ECGAlert.patient_id == patient_id)
    if offline_only:
        q = q.filter(ECGAlert.synced_from_offline.is_(True))
    for value in (since, until):
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise HTTPException(422, "Timezone-aware filter required")
    if since and until and utc(since) > utc(until):
        raise HTTPException(422, "Invalid time interval")
    from sqlalchemy import func
    occurrence = func.coalesce(ECGAlert.occurred_at, ECGAlert.sampled_at)
    if since:
        q = q.filter(occurrence >= utc(since))
    if until:
        q = q.filter(occurrence <= utc(until))
    return q


@router.get("")
def list_alerts(limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0), q=Depends(alert_query)):
    total = q.count()
    rows = q.order_by(ECGAlert.created_at.desc(), ECGAlert.id).offset(offset).limit(limit).all()
    return {"objects": [alert_dict(row) for row in rows], "num_results": len(rows), "total": total, "offset": offset}


@router.get("/count")
def count_alerts(q=Depends(alert_query)):
    return {"total": q.count(), "new": q.filter(ECGAlert.status == "new").count()}


def csv_cell(value):
    # CSV quoting does not prevent spreadsheet formula execution.
    return "'" + value if isinstance(value, str) and value.lstrip(" \t\r\n\ufeff").startswith(("=", "+", "-", "@")) else value


@router.get("/export/csv")
def export_alerts_csv(q=Depends(alert_query), db=Depends(get_db), user=Depends(get_current_user)):
    rows = q.order_by(ECGAlert.created_at.desc(), ECGAlert.id).limit(500).all()
    buf = io.StringIO()
    buf.write("\ufeff")
    writer = csv.writer(buf)
    columns = ["created_at", "device_code", "edge_node_code", "processing_mode", "beat_class", "anomaly_type", "severity", "bpm", "sqi_score", "hrv_rmssd_ms", "edge_inference_ms", "end_to_end_latency_ms", "status", "clinical_feedback", "synced_from_offline", "note", "origin", "occurred_at", "resolution_reason"]
    writer.writerow(["Time", "Device", "EdgeNode", "Mode", "BeatClass", "AnomalyType", "Severity", "BPM", "SQI", "HRV_RMSSD_ms", "Inference_ms", "E2E_ms", "Status", "Feedback", "OfflineSynced", "Note", "Source", "OccurredAt", "ResolutionReason"])
    for row in rows:
        data = row.to_dict()
        writer.writerow([csv_cell(data.get(column) if data.get(column) is not None else "") for column in columns])
    db.add(AuditLog(actor_username=user.username, actor_role=user.role, action="alert.export", resource_type="ecg_alert", metadata_json={"changed_fields": []}))
    db.commit()
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": "attachment; filename=ecg_alerts_report.csv", "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


@router.get("/{alert_id}")
def get_alert_detail(alert_id: str, db=Depends(get_db), user=Depends(get_current_user)):
    alert = db.query(ECGAlert).filter_by(id=alert_id, deleted=False).first()
    if alert is None:
        raise HTTPException(404, "Alert not found")
    get_patient(db, user, alert.patient_id)
    data = alert_dict(alert)
    data["waveform_json"] = (alert.waveform_json or [])[:10800]
    data["r_peaks_json"] = (alert.r_peaks_json or [])[:10800]
    segment = db.query(ECGSegment).filter_by(id=alert.segment_id, patient_id=alert.patient_id, session_id=alert.session_id, deleted=False).first() if alert.segment_id else None
    data["segment"] = segment_metadata(segment) if segment else None
    notifs = db.query(AlertNotification).filter_by(alert_id=alert.id, deleted=False)
    if user.role in ("wearer", "viewer"):
        notifs = notifs.filter_by(recipient_user_id=user.id, channel="in_app")
    data["notifications"] = [{key: getattr(row, key) for key in ("id", "channel", "status", "stage", "attempts", "last_safe_error")} for row in notifs.order_by(AlertNotification.created_at, AlertNotification.id).limit(200)]
    return data


@router.post("/{alert_id}/explain")
def explain_alert(alert_id: str, db=Depends(get_db), user=Depends(require_roles("admin", "monitor"))):
    data = get_alert_detail(alert_id, db, user)
    meta = (data.get("segment") or {}).get("analysis_json") or {}
    return explain_ecg({"bpm": data.get("bpm"), "sqi_score": data.get("sqi_score"),
        "hrv": {"sdnn_ms": data.get("hrv_sdnn_ms"), "rmssd_ms": data.get("hrv_rmssd_ms")},
        "diagnosis": {"beat_class": data.get("beat_class"), "severity": data.get("severity")},
        "input": {"source": (data.get("segment") or {}).get("source")},
        "backend": meta.get("model_backend")}, user.id)


class AlertAckBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["acknowledged", "resolved"] = "acknowledged"
    acknowledged_by: str | None = Field(None, max_length=128)  # Legacy input ignored; authenticated actor always wins.
    clinical_feedback: Optional[Feedback] = None
    note: str | None = Field(None, max_length=4000)
    resolution_reason: str | None = Field(None, max_length=4000)


def locked_alert(db, user, alert_id):
    alert = db.query(ECGAlert).filter_by(id=alert_id, deleted=False).populate_existing().with_for_update().first()
    if alert is None:
        raise HTTPException(404, "Alert not found")
    get_patient(db, user, alert.patient_id, mutate=True)
    return alert


def audit_change(db, user, alert, action, fields):
    db.add(AuditLog(actor_username=user.username, actor_role=user.role, action=action, resource_type="ecg_alert", resource_id=alert.id, metadata_json={"changed_fields": fields}))


@router.patch("/{alert_id}/ack")
def acknowledge_alert(alert_id: str, body: AlertAckBody, db=Depends(get_db), current_user=Depends(get_current_user)):
    alert = locked_alert(db, current_user, alert_id)
    if alert.status == "resolved" and body.status != "resolved":
        raise HTTPException(409, "Resolved alerts cannot be acknowledged again")
    fields = []
    if body.status == "resolved":
        reason = (body.resolution_reason or body.note or "").strip()
        if not reason:
            raise HTTPException(422, "Resolution reason required")
        if alert.status == "resolved" and reason != alert.resolution_reason:
            raise HTTPException(409, "Resolution is immutable")
        if alert.status != "resolved":
            alert.resolved_at, alert.resolved_by, alert.resolution_reason = utcnow(), current_user.username, reason
            fields += ["resolved_at", "resolved_by", "resolution_reason"]
    if alert.status != body.status:
        alert.status = body.status
        fields.append("status")
        if body.status == "acknowledged" and alert.acknowledged_at is None:
            alert.acknowledged_at, alert.acknowledged_by = utcnow(), current_user.username
            fields += ["acknowledged_at", "acknowledged_by"]
    if body.note is not None and body.note != alert.note:
        alert.note = body.note
        fields.append("note")
    if fields:
        audit_change(db, current_user, alert, f"alert.{body.status}", fields)
    if body.clinical_feedback is not None and body.clinical_feedback != alert.clinical_feedback:
        alert.clinical_feedback = body.clinical_feedback
        audit_change(db, current_user, alert, "alert.evaluation", ["clinical_feedback"])
    db.query(AlertNotification).filter(AlertNotification.alert_id == alert.id, AlertNotification.stage != "initial", AlertNotification.status.in_(["pending", "retry"])).update({"status": "suppressed", "last_safe_error": "acknowledged"}, synchronize_session=False)
    db.commit()
    return alert.to_dict()


class EvaluationBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    clinical_feedback: Feedback


@router.patch("/{alert_id}/evaluation")
def evaluate_alert(alert_id: str, body: EvaluationBody, db=Depends(get_db), user=Depends(get_current_user)):
    alert = locked_alert(db, user, alert_id)
    if body.clinical_feedback != alert.clinical_feedback:
        alert.clinical_feedback = body.clinical_feedback
        audit_change(db, user, alert, "alert.evaluation", ["clinical_feedback"])
    db.commit()
    return alert.to_dict()
