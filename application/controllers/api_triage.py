"""Scoped work queue; measurement availability never implies normal health."""
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import case, func

from application.database import get_db
from application.models import ECGAlert, EdgeMetric, MonitoringSession, Wearer
from application.models.base import utcnow
from application.services.access_service import get_patient, scoped_patients
from application.services.auth_service import get_current_user
from application.services.ecg_segment_service import utc
from application.services.notification_service import delayed_alert

router = APIRouter(prefix="/api/v1/triage", tags=["triage"])


@router.get("")
def get_triage(patient_id: str | None = None, priority: int | None = Query(None, ge=0, le=2),
               state: Literal["no_data", "stale", "poor_signal", "measurement_available", "no_active_session", "clock_skew"] | None = None,
               source: Literal["legacy", "ai", "rule", "device"] | None = None,
               limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0), db=Depends(get_db), user=Depends(get_current_user)):
    patients = scoped_patients(db, user)
    if patient_id:
        get_patient(db, user, patient_id)
        patients = patients.filter(Wearer.id == patient_id)
    ids = patients.with_entities(Wearer.id)
    urgency = case((ECGAlert.status == "new", case((ECGAlert.severity == "critical", 0), (ECGAlert.severity == "warning", 1), else_=2)), else_=3)
    ranked = db.query(ECGAlert.id.label("id"), func.row_number().over(partition_by=ECGAlert.patient_id, order_by=(urgency, ECGAlert.created_at.desc(), ECGAlert.id)).label("rank")).filter(ECGAlert.deleted.is_(False), ECGAlert.origin.notin_(["symptom", "sos"]), ECGAlert.patient_id.in_(ids)).subquery()
    alerts = {row.patient_id: row for row in db.query(ECGAlert).join(ranked, ranked.c.id == ECGAlert.id).filter(ranked.c.rank == 1)}
    sessions = db.query(MonitoringSession).filter(MonitoringSession.deleted.is_(False), MonitoringSession.status == "active", MonitoringSession.patient_id.in_(ids)).all()
    active = {row.patient_id: row for row in sorted(sessions, key=lambda row: (utc(row.started_at), row.id))}
    ranked_metric = db.query(EdgeMetric.id.label("id"), func.row_number().over(partition_by=EdgeMetric.patient_id, order_by=(EdgeMetric.sampled_at.desc().nullslast(), EdgeMetric.id)).label("rank")).join(MonitoringSession, MonitoringSession.id == EdgeMetric.session_id).filter(EdgeMetric.deleted.is_(False), MonitoringSession.deleted.is_(False), MonitoringSession.status == "active", EdgeMetric.patient_id == MonitoringSession.patient_id, EdgeMetric.patient_id.in_(ids)).subquery()
    metrics = {row.patient_id: row for row in db.query(EdgeMetric).join(ranked_metric, ranked_metric.c.id == EdgeMetric.id).filter(ranked_metric.c.rank == 1)}
    rows, now = [], utcnow()
    for patient in patients.order_by(Wearer.id):
        alert, metric = alerts.get(patient.id), metrics.get(patient.id)
        sampled = utc(metric.sampled_at) if metric and metric.sampled_at else None
        if patient.id not in active:
            availability = "no_active_session"
        elif sampled is None:
            availability = "no_data"
        elif sampled > now:
            availability = "clock_skew"
        elif (now-sampled).total_seconds() > 30:
            availability = "stale"
        elif metric.sqi_avg < .4:
            availability = "poor_signal"
        else:
            availability = "measurement_available"
        reason = {"no_active_session": "unknown_no_active_session", "no_data": "unknown_no_data", "clock_skew": "unknown_clock_skew", "stale": "unknown_stale_data", "poor_signal": "technical_poor_signal", "measurement_available": "monitored_no_new_event"}[availability]
        rank = 2
        delayed = bool(alert and delayed_alert(alert))
        if alert and alert.status == "new":
            if alert.severity == "critical":
                rank, reason = 0, "critical_alert"
            elif alert.severity == "warning":
                rank, reason = 1, "warning_alert"
            elif alert.beat_class == "POOR_SIGNAL":
                reason = "technical_poor_signal"
            if delayed and rank < 2:
                reason = "delayed_"+reason
        event_time = (alert.occurred_at or alert.sampled_at) if alert else None
        row = {"patient_id": patient.id, "patient_code": patient.patient_code, "full_name": patient.full_name,
            "priority": rank, "reason": reason, "state": availability, "health_status": "unknown", "delayed": delayed,
            "source": alert.origin if alert else None, "occurred_at": utc(event_time).isoformat() if event_time else None,
            "received_at": utc(alert.received_at).isoformat() if alert and alert.received_at else None,
            "active_session_id": active[patient.id].id if patient.id in active else None,
            "latest_alert": {"id": alert.id, "status": alert.status, "severity": alert.severity, "origin": alert.origin} if alert else None,
            "latest_metric": {"id": metric.id, "session_id": metric.session_id, "sampled_at": sampled.isoformat() if sampled else None, "sqi": metric.sqi_avg} if metric else None}
        if (priority is None or rank == priority) and (state is None or availability == state) and (source is None or row["source"] == source):
            rows.append(row)
    rows.sort(key=lambda row: (row["occurred_at"] or ""), reverse=True)
    rows.sort(key=lambda row: row["priority"])
    # ponytail: scoped queue sorted in memory; move final ranking into SQL for large patient panels.
    return {"objects": rows[offset:offset+limit], "total": len(rows), "num_results": len(rows[offset:offset+limit]), "offset": offset, "freshness_seconds": 30}
