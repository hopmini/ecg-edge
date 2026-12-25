from fastapi import APIRouter, Depends, HTTPException, Query

from application.database import get_db
from application.models import AlertNotification, ECGAlert
from application.models.base import utcnow
from application.models.model_user import AuditLog
from application.services.access_service import patient_ids
from application.services.auth_service import get_current_user
from application.services.ecg_segment_service import utc

router = APIRouter(prefix="/api/v1/notifications", tags=["notifications"])


def notification_query(db, user):
    return db.query(AlertNotification).join(ECGAlert, ECGAlert.id == AlertNotification.alert_id).filter(
        AlertNotification.deleted.is_(False), ECGAlert.deleted.is_(False), ECGAlert.origin.notin_(["symptom", "sos"]), AlertNotification.recipient_user_id == user.id,
        AlertNotification.channel == "in_app", AlertNotification.status == "available", ECGAlert.patient_id.in_(patient_ids(db, user)))


def notification_dict(row):
    data = {name: getattr(row, name) for name in ("id", "alert_id", "channel", "stage", "status")}
    for name in ("created_at", "sent_at", "read_at"):
        value = getattr(row, name)
        data[name] = utc(value).isoformat() if value else None
    return data


@router.get("")
def list_notifications(unread_only: bool = False, limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0), db=Depends(get_db), user=Depends(get_current_user)):
    q = notification_query(db, user)
    if unread_only:
        q = q.filter(AlertNotification.read_at.is_(None))
    total = q.count()
    rows = q.order_by(AlertNotification.created_at.desc(), AlertNotification.id).offset(offset).limit(limit).all()
    return {"objects": [notification_dict(row) for row in rows], "num_results": len(rows), "total": total}


@router.get("/count")
def notification_count(db=Depends(get_db), user=Depends(get_current_user)):
    return {"total": notification_query(db, user).count(), "unread": notification_query(db, user).filter(AlertNotification.read_at.is_(None)).count()}


@router.patch("/{notification_id}/read")
def mark_read(notification_id: str, db=Depends(get_db), user=Depends(get_current_user)):
    row = notification_query(db, user).filter(AlertNotification.id == notification_id).populate_existing().with_for_update(of=AlertNotification).first()
    if row is None:
        raise HTTPException(404, "Notification not found")
    if row.read_at is None:
        row.read_at = utcnow()
        db.add(AuditLog(actor_username=user.username, actor_role=user.role, action="notification.read", resource_type="notification", resource_id=row.id, metadata_json={"changed_fields": ["read_at"]}))
        db.commit()
    return notification_dict(row)
