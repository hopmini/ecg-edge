"""DB outbox fanout; safe local sink by default, bounded at-least-once transport."""
import smtplib
from datetime import timedelta
from email.message import EmailMessage

from sqlalchemy import case, func, or_

from application.config import Config
from application.models import AlertNotification, ECGAlert, Wearer, User
from application.models.base import utcnow
from application.models.model_user import AuditLog
from application.services.access_service import scoped_patients
from application.services.ecg_segment_service import utc


def delayed_alert(alert):
    occurred = alert.occurred_at or alert.sampled_at
    return bool(alert.synced_from_offline or occurred and alert.received_at and (utc(alert.received_at)-utc(occurred)).total_seconds() > 30)


def authorized_recipient(db, user, alert, stage):
    if user is None or user.deleted or not user.is_active or not alert.patient_id:
        return False
    if stage != "initial" and user.role not in ("monitor", "admin"):
        return False
    return scoped_patients(db, user).filter(Wearer.id == alert.patient_id).first() is not None


def enqueue_dispatch(db, alert, stage="initial"):
    """Caller holds alert row lock and owns commit; unique key is final DB guard."""
    key = f"dispatch:{alert.id}:{stage}"
    prior = db.query(AlertNotification).filter_by(alert_id=alert.id, channel="dispatch", stage=stage, deleted=False).first()
    if prior:
        return prior
    row = AlertNotification(alert_id=alert.id, channel="dispatch", recipient="assigned-clinicians", status="pending", stage=stage, delivery_key=key)
    db.add(row)
    return row


def dispatch_alert_notifications(db, alert, patient=None, is_escalation=False):
    """Compatibility entrypoint: durable enqueue only, never synchronous delivery."""
    locked = db.query(ECGAlert).filter_by(id=alert.id, deleted=False).populate_existing().with_for_update().first()
    if locked:
        if is_escalation and (locked.status != "new" or utc(locked.received_at or locked.created_at) > utcnow()-timedelta(seconds=max(1, Config.ESCALATION_TIMEOUT_SECONDS))):
            db.commit()
            return
        prior = db.query(AlertNotification.id).filter_by(alert_id=locked.id, channel="dispatch", stage="escalation-1").first() if is_escalation else None
        enqueue_dispatch(db, locked, "escalation-1" if is_escalation else "initial")
        if is_escalation and prior is None:
            locked.escalated = True
            db.add(AuditLog(actor_username="notification-scanner", actor_role="system", action="alert.escalation", resource_type="ecg_alert", resource_id=locked.id, metadata_json={"changed_fields": ["escalated"]}))
        db.commit()


def create_escalations(db, escalation_seconds=None, limit=100):
    timeout = max(1, escalation_seconds if escalation_seconds is not None else Config.ESCALATION_TIMEOUT_SECONDS)
    now = utcnow()
    stages_query = db.query(AlertNotification.alert_id.label("alert_id"), func.count(AlertNotification.id).label("count"), func.max(AlertNotification.created_at).label("last_at")).filter(AlertNotification.channel == "dispatch", AlertNotification.stage != "initial").group_by(AlertNotification.alert_id).subquery()
    occurrence = func.coalesce(ECGAlert.occurred_at, ECGAlert.sampled_at)
    age = (func.julianday(ECGAlert.received_at)-func.julianday(occurrence))*86400 if db.get_bind().dialect.name == "sqlite" else func.extract("epoch", ECGAlert.received_at)-func.extract("epoch", occurrence)
    old_report = or_(ECGAlert.synced_from_offline.is_(True), age > 30)
    maximum = case((old_report, 1), else_=min(3, max(1, Config.ESCALATION_MAX_STAGES)))
    ids = [row[0] for row in db.query(ECGAlert.id).outerjoin(stages_query, stages_query.c.alert_id == ECGAlert.id).filter(ECGAlert.deleted.is_(False), ECGAlert.origin.notin_(["symptom", "sos"]), ECGAlert.status == "new", ECGAlert.severity == "critical", func.coalesce(stages_query.c.count, 0) < maximum, func.coalesce(stages_query.c.last_at, ECGAlert.received_at, ECGAlert.created_at) <= now-timedelta(seconds=timeout)).order_by(ECGAlert.created_at, ECGAlert.id).limit(limit)]
    count = 0
    for alert_id in ids:
        alert = db.query(ECGAlert).filter_by(id=alert_id, deleted=False).populate_existing().with_for_update().first()
        if alert is None or alert.status != "new":
            db.commit()
            continue
        stages = db.query(AlertNotification).filter(AlertNotification.alert_id == alert_id, AlertNotification.channel == "dispatch", AlertNotification.stage != "initial").order_by(AlertNotification.created_at.desc()).all()
        maximum = 1 if delayed_alert(alert) else min(3, max(1, Config.ESCALATION_MAX_STAGES))
        anchor = stages[0].created_at if stages else (alert.received_at or alert.created_at)
        if len(stages) >= maximum or utc(anchor) > now-timedelta(seconds=timeout):
            db.commit()
            continue
        stage = f"escalation-{len(stages)+1}"
        enqueue_dispatch(db, alert, stage)
        alert.escalated = True
        db.add(AuditLog(actor_username="notification-scanner", actor_role="system", action="alert.escalation", resource_type="ecg_alert", resource_id=alert.id, metadata_json={"changed_fields": ["escalated"]}))
        db.commit()
        count += 1
    return count


def _send_external(address, alert_id, severity, delayed):
    """SMTP acceptance is not recipient delivery. Never use shared on-call addresses."""
    if not all((Config.SMTP_HOST, Config.SMTP_USER, Config.SMTP_PASSWORD, address)):
        return "degraded", "missing_configuration"
    message = EmailMessage()
    message["Subject"] = f"ECG review requested [{severity}]"
    message["From"] = Config.SMTP_FROM or Config.SMTP_USER
    message["To"] = address
    message.set_content(f"Review alert {alert_id} in authenticated clinical portal. Delayed report: {delayed}.")
    with smtplib.SMTP(Config.SMTP_HOST, Config.SMTP_PORT, timeout=5) as server:
        server.starttls()
        server.login(Config.SMTP_USER, Config.SMTP_PASSWORD)
        rejected = server.send_message(message)
    return ("retry", "provider_rejected") if rejected else ("provider_accepted", None)


def _process_one(db, notification_id):
    ref = db.query(AlertNotification.alert_id).filter_by(id=notification_id, deleted=False).first()
    if ref is None:
        return
    # Same lock order as ACK. Refresh identity-map objects after PostgreSQL waits.
    alert = db.query(ECGAlert).filter_by(id=ref[0], deleted=False).populate_existing().with_for_update().first()
    row = db.query(AlertNotification).filter_by(id=notification_id, deleted=False).populate_existing().with_for_update().first()
    now = utcnow()
    if row is None or row.status not in ("pending", "retry", "sending") or row.next_retry_at and utc(row.next_retry_at) > now:
        db.commit()
        return
    if alert is not None and alert.origin in ("symptom", "sos"):
        row.status, row.last_safe_error = "suppressed", "retired_alert_source"
        db.commit()
        return
    if alert is None or row.stage != "initial" and alert.status != "new":
        row.status, row.last_safe_error = "suppressed", "acknowledged_or_unavailable"
        db.commit()
        return
    if row.channel == "dispatch":
        recipients = [user for user in db.query(User).filter_by(deleted=False, is_active=True).order_by(User.id) if authorized_recipient(db, user, alert, row.stage)]
        for user in recipients:
            channels = ["in_app"]
            if user.role in ("monitor", "admin") and user.email and alert.severity in ("warning", "critical"):
                channels.append("email")
            for channel in channels:
                key = f"{alert.id}:{row.stage}:{channel}:{user.id}"
                if not db.query(AlertNotification.id).filter_by(delivery_key=key).first():
                    db.add(AlertNotification(alert_id=alert.id, recipient=user.id, recipient_user_id=user.id, channel=channel,
                        stage=row.stage, delivery_key=key, status="pending"))
        row.status = "expanded" if recipients else "no_recipients"
        row.last_safe_error = None if recipients else "no_authorized_recipient"
        db.commit()
        return
    user = db.query(User).filter_by(id=row.recipient_user_id).first() if row.recipient_user_id else None
    if not authorized_recipient(db, user, alert, row.stage):
        row.status, row.last_safe_error = "suppressed", "access_revoked"
        db.commit()
        return
    if row.channel == "in_app":
        row.status, row.sent_at = "available", now
        db.commit()
        return
    if row.channel != "email":
        row.status, row.last_safe_error = "failed_terminal", "unsupported_channel"
        db.commit()
        return
    if Config.NOTIFICATION_MODE != "external" or not Config.NOTIFICATION_ALLOW_EXTERNAL:
        row.status, row.last_safe_error = "sink_not_sent_external", None
        db.commit()
        return
    if row.attempts >= Config.NOTIFICATION_MAX_ATTEMPTS:
        row.status, row.last_safe_error = "failed_terminal", "max_attempts"
        db.commit()
        return
    row.attempts += 1
    attempt = row.attempts
    row.status, row.next_retry_at = "sending", now+timedelta(seconds=30)
    args = (user.email, alert.id, alert.severity, delayed_alert(alert))
    db.commit()  # No provider call under alert, patient or session locks.
    try:
        status, error = _send_external(*args)
    except TimeoutError:
        status, error = "retry", "provider_timeout"
    except (OSError, smtplib.SMTPException):
        status, error = "retry", "provider_unavailable"
    except Exception:
        status, error = "retry", "provider_error"
    row = db.query(AlertNotification).filter_by(id=notification_id).populate_existing().with_for_update().one()
    # Lease owner only; a later recovery attempt must not be overwritten.
    if row.status == "sending" and row.attempts == attempt:
        row.status, row.last_safe_error = status, error
        if status in ("retry", "degraded"):
            row.status = "failed_terminal" if attempt >= Config.NOTIFICATION_MAX_ATTEMPTS else "retry"
            row.next_retry_at = utcnow()+timedelta(seconds=min(300, 5*2**min(attempt-1, 6)))
        else:
            row.next_retry_at = None
            row.sent_at = utcnow() if status == "provider_accepted" else None
        db.commit()


def flush_notifications(db, limit=100):
    """Bounded queue pass; new children get second pass even when scanner sees no alerts."""
    processed = 0
    for _ in range(2):
        ids = [row[0] for row in db.query(AlertNotification.id).filter(AlertNotification.deleted.is_(False), AlertNotification.status.in_(["pending", "retry", "sending"]), or_(AlertNotification.next_retry_at.is_(None), AlertNotification.next_retry_at <= utcnow())).order_by(AlertNotification.created_at, AlertNotification.id).limit(limit)]
        for notification_id in ids:
            try:
                _process_one(db, notification_id)
                processed += 1
            except Exception:
                db.rollback()
                # A poison row cannot stall the queue or persist exception strings/secrets.
                row = db.query(AlertNotification).filter_by(id=notification_id).with_for_update().first()
                if row and row.status in ("pending", "retry", "sending"):
                    row.attempts += 1
                    row.last_safe_error = "dispatch_error"
                    row.status = "failed_terminal" if row.attempts >= Config.NOTIFICATION_MAX_ATTEMPTS else "retry"
                    row.next_retry_at = utcnow()+timedelta(seconds=30)
                db.commit()
    return processed
