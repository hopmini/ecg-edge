"""Task6 contracts, disposable DBs and fake/sink transports only."""
from datetime import timedelta

import pytest
from sqlalchemy import event

from application import database
from application.config import Config
from application.models import AlertNotification, ECGAlert, ECGSegment, EdgeMetric, MonitoringSession, Wearer, WearerAccess, SymptomLog, User
from application.models.base import utcnow
from application.models.model_user import AuditLog
from application.services.auth_service import create_access_token
from application.services.notification_service import create_escalations, flush_notifications
from tests.test_ecg_ingest_storage import ingest


@pytest.fixture
def triage(ingest):
    with database.SessionLocal() as db:
        user = User(username="symptom-self", full_name="Self", role="wearer", password_hash="unused")
        db.add(user); db.flush()
        db.get(Wearer, ingest["patient_id"]).user_id = user.id
        ingest["patient_user_id"] = user.id
        ingest["wearer"] = {"Authorization": "Bearer " + create_access_token(user)}
        db.query(User).filter_by(role="monitor").one().email = "synthetic@example.test"
        db.commit()
    return ingest


def ecg_alert(context, **updates):
    from datetime import datetime
    from types import SimpleNamespace
    from application.services.notification_service import enqueue_dispatch
    with database.SessionLocal() as db:
        row = ECGAlert(patient_id=context["patient_id"], session_id=context["session_id"],
            origin="rule", beat_class="TACHY", anomaly_type="Synthetic tachycardia", severity="critical",
            occurred_at=datetime.fromisoformat(updates["occurred_at"]) if "occurred_at" in updates else utcnow(), sampled_at=utcnow(), received_at=utcnow())
        db.add(row); db.flush()
        enqueue_dispatch(db, row)
        db.commit()
        result = {"alert_id": row.id}
    return SimpleNamespace(json=lambda: result)


def test_ack_state_evaluation_and_atomic_audit(triage):
    c = triage["client"]
    alert_id = ecg_alert(triage).json()["alert_id"]
    path = f"/api/v1/alerts/{alert_id}/ack"
    for role in ("wearer", "viewer", "admin"):
        assert c.patch(path, headers=triage[role], json={}).status_code == 403
    first = c.patch(path, headers=triage["monitor"], json={"acknowledged_by": "forged"}).json()
    second = c.patch(path, headers=triage["monitor"], json={}).json()
    assert first["acknowledged_at"] == second["acknowledged_at"]
    assert first["acknowledged_by"] == "ingest-doctor"
    assert c.patch(path, headers=triage["monitor"], json={"status": "resolved"}).status_code == 422
    resolved = c.patch(path, headers=triage["monitor"], json={"status": "resolved", "resolution_reason": "Reviewed"}).json()
    assert resolved["acknowledged_at"] == first["acknowledged_at"]
    assert resolved["resolved_by"] == "ingest-doctor"
    assert c.patch(path, headers=triage["monitor"], json={}).status_code == 409
    evaluation = c.patch(f"/api/v1/alerts/{alert_id}/evaluation", headers=triage["monitor"], json={"clinical_feedback": "false_positive"}).json()
    assert evaluation["status"] == "resolved" and evaluation["clinical_feedback"] == "false_positive"
    other = ecg_alert(triage, client_event_id="rollback").json()["alert_id"]
    def fail(_mapper, _connection, target):
        if target.action == "alert.acknowledged":
            raise RuntimeError("audit rollback")
    event.listen(AuditLog, "before_insert", fail)
    try:
        with pytest.raises(RuntimeError, match="audit rollback"):
            c.patch(f"/api/v1/alerts/{other}/ack", headers=triage["monitor"], json={})
    finally:
        event.remove(AuditLog, "before_insert", fail)
    with database.SessionLocal() as db:
        assert db.get(ECGAlert, other).status == "new"


def test_triage_unknown_stale_poor_signal_and_delayed(triage):
    c = triage["client"]
    response = c.get("/api/v1/triage", headers=triage["monitor"])
    assert response.status_code == 200, response.text
    row = response.json()["objects"][0]
    assert row["state"] == "no_data" and row["reason"] == "unknown_no_data"
    with database.SessionLocal() as db:
        metric = EdgeMetric(patient_id=triage["patient_id"], session_id=triage["session_id"], device_code="INGEST-WEAR", edge_node_code=Config.EDGE_NODE_ID, sampled_at=utcnow()-timedelta(minutes=3), received_at=utcnow(), sqi_avg=.8)
        db.add(metric); db.commit()
        metric_id = metric.id
    assert c.get("/api/v1/triage", headers=triage["monitor"]).json()["objects"][0]["state"] == "stale"
    with database.SessionLocal() as db:
        db.get(EdgeMetric, metric_id).sampled_at = utcnow()
        db.get(EdgeMetric, metric_id).sqi_avg = .1
        db.commit()
    assert c.get("/api/v1/triage", headers=triage["monitor"]).json()["objects"][0]["state"] == "poor_signal"
    ecg_alert(triage, occurred_at=(utcnow()-timedelta(hours=1)).isoformat())
    response = c.get("/api/v1/triage", headers=triage["monitor"]).json()
    assert response["objects"][0]["reason"] == "delayed_critical_alert" and response["objects"][0]["priority"] == 0
    assert c.get("/api/v1/triage", headers=triage["admin"]).json()["total"] == 0


def test_fanout_sink_and_current_scope(triage, monkeypatch):
    c = triage["client"]
    row = ecg_alert(triage).json()
    monkeypatch.setattr(Config, "SMTP_HOST", "configured.example.test")
    monkeypatch.setattr(Config, "SMTP_USER", "synthetic-sender")
    monkeypatch.setattr(Config, "SMTP_PASSWORD", "synthetic-token")
    def forbidden(*_args, **_kwargs):
        raise AssertionError("Real transport contacted")
    monkeypatch.setattr("application.services.notification_service._send_external", forbidden)
    with database.SessionLocal() as db:
        flush_notifications(db)
        flush_notifications(db)
        rows = db.query(AlertNotification).filter_by(alert_id=row["alert_id"]).all()
        assert len(rows) == 5  # dispatch, doctor/self/relative in-app, doctor sink email
        assert len({r.delivery_key for r in rows}) == 5
        assert {r.status for r in rows} == {"expanded", "available", "sink_not_sent_external"}
        assert all(r.sent_at is None for r in rows if r.channel != "in_app")
    for role in ("wearer", "viewer", "monitor"):
        response = c.get("/api/v1/notifications", headers=triage[role])
        assert response.json()["total"] == 1
        assert all(value not in response.text for value in ("recipient", "provider", "synthetic-token", "synthetic@example.test"))
    item = c.get("/api/v1/notifications", headers=triage["viewer"]).json()["objects"][0]
    assert c.patch(f"/api/v1/notifications/{item['id']}/read", headers=triage["wearer"]).status_code == 404
    assert c.patch(f"/api/v1/notifications/{item['id']}/read", headers=triage["viewer"]).status_code == 200
    assert c.get("/api/v1/notifications/count", headers=triage["viewer"]).json()["unread"] == 0
    with database.SessionLocal() as db:
        db.query(WearerAccess).filter_by(patient_id=triage["patient_id"], access_level="viewer").update({"deleted": True})
        db.commit()
    assert c.get("/api/v1/notifications", headers=triage["viewer"]).json()["total"] == 0
    assert c.patch(f"/api/v1/notifications/{item['id']}/read", headers=triage["viewer"]).status_code == 404


def test_escalation_bounded_ack_stops_and_idle_flush(triage):
    c = triage["client"]
    alert_id = ecg_alert(triage).json()["alert_id"]
    with database.SessionLocal() as db:
        alert = db.get(ECGAlert, alert_id)
        alert.created_at = alert.received_at = utcnow()-timedelta(minutes=2)
        db.commit()
        assert create_escalations(db) == 1
        assert create_escalations(db) == 0
    assert c.patch(f"/api/v1/alerts/{alert_id}/ack", headers=triage["monitor"], json={}).status_code == 200
    with database.SessionLocal() as db:
        assert create_escalations(db) == 0
        flush_notifications(db)
        escalation = db.query(AlertNotification).filter_by(alert_id=alert_id, stage="escalation-1").one()
        assert escalation.status == "suppressed"


def test_retry_poison_and_safe_errors(triage, monkeypatch):
    ecg_alert(triage)
    monkeypatch.setattr(Config, "NOTIFICATION_MODE", "external")
    monkeypatch.setattr(Config, "NOTIFICATION_ALLOW_EXTERNAL", True)
    monkeypatch.setattr(Config, "NOTIFICATION_MAX_ATTEMPTS", 2)
    monkeypatch.setattr("application.services.notification_service._send_external", lambda *_: (_ for _ in ()).throw(RuntimeError("password=never-persist")))
    with database.SessionLocal() as db:
        flush_notifications(db)
        email = db.query(AlertNotification).filter_by(channel="email").one()
        assert email.status == "retry" and email.attempts == 1 and email.last_safe_error == "provider_error"
        email.next_retry_at = utcnow()-timedelta(seconds=1); db.commit()
        flush_notifications(db)
        db.refresh(email)
        assert email.status == "failed_terminal" and email.attempts == 2
        assert "never-persist" not in str(email.to_dict())
        assert db.query(AlertNotification).filter_by(channel="in_app", status="available").count() == 3


def test_alert_filters_and_csv_formula_cells(triage):
    c = triage["client"]
    alert_id = ecg_alert(triage).json()["alert_id"]
    with database.SessionLocal() as db:
        alert = db.get(ECGAlert, alert_id)
        alert.anomaly_type, alert.note, alert.resolution_reason = "=IMPORT(1)", "\t+EXEC", " @SUM(1)"
        alert.device_code, alert.edge_node_code = "-unsafe", "\r=unsafe"
        db.commit()
    for query in ("severity=garbage", "status=garbage", "source=synthetic", "since=2026-01-01T00:00:00"):
        assert c.get("/api/v1/alerts?"+query, headers=triage["monitor"]).status_code == 422
    listed = c.get("/api/v1/alerts?source=rule&limit=1&offset=0", headers=triage["monitor"]).json()
    assert listed["total"] == 1 and listed["objects"][0]["origin"] == "rule"
    response = c.get("/api/v1/alerts/export/csv", headers=triage["monitor"])
    for value in ("'=IMPORT(1)", "'\t+EXEC", "' @SUM(1)", "'-unsafe", "'\r=unsafe"):
        assert value in response.text
    with database.SessionLocal() as db:
        assert db.query(AuditLog).filter_by(action="alert.export").count() == 1




def test_scanner_flushes_idle_and_ignores_deleted_devices(triage):
    from jobs.device_health_scanner import scan_once
    from application.models import EdgeNode, WearableDevice
    ecg_alert(triage)
    with database.SessionLocal() as db:
        for model in (EdgeNode, WearableDevice):
            row = db.query(model).first()
            row.status, row.deleted = "online", True
            if model is EdgeNode:
                row.last_heartbeat_at = utcnow()-timedelta(minutes=2)
            else:
                row.last_seen_at = utcnow()-timedelta(minutes=2)
        db.commit()
    first = scan_once()
    assert first["marked_offline"] == 0 and first["escalated"] == 0
    assert triage["client"].get("/api/v1/notifications/count", headers=triage["wearer"]).json()["unread"] == 1
    assert scan_once()["notification_rows_processed"] == 0


def test_bounded_three_stages_and_one_delayed_stage(triage):
    fresh = ecg_alert(triage).json()["alert_id"]
    delayed = ecg_alert(triage, client_event_id="delayed", occurred_at=(utcnow()-timedelta(hours=1)).isoformat()).json()["alert_id"]
    with database.SessionLocal() as db:
        for alert_id in (fresh, delayed):
            alert = db.get(ECGAlert, alert_id)
            alert.created_at = alert.received_at = utcnow()-timedelta(minutes=2)
        db.commit()
        assert create_escalations(db) == 2
        for _ in range(2):
            db.query(AlertNotification).filter(AlertNotification.stage != "initial").update({"created_at": utcnow()-timedelta(minutes=1)}, synchronize_session=False)
            db.commit()
            assert create_escalations(db) == 1
        db.query(AlertNotification).filter(AlertNotification.stage != "initial").update({"created_at": utcnow()-timedelta(minutes=1)}, synchronize_session=False)
        db.commit()
        assert create_escalations(db) == 0
        assert db.query(AlertNotification).filter(AlertNotification.alert_id == fresh, AlertNotification.stage != "initial").count() == 3
        assert db.query(AlertNotification).filter(AlertNotification.alert_id == delayed, AlertNotification.stage != "initial").count() == 1


def test_retry_timeout_missing_config_and_poison_do_not_block(triage, monkeypatch):
    import application.services.notification_service as service
    first = ecg_alert(triage).json()["alert_id"]
    second = ecg_alert(triage, client_event_id="later").json()["alert_id"]
    original = service._process_one
    def poison(db, notification_id):
        row = db.get(AlertNotification, notification_id)
        if row.alert_id == first:
            raise RuntimeError("secret poison")
        return original(db, notification_id)
    monkeypatch.setattr(service, "_process_one", poison)
    with database.SessionLocal() as db:
        service.flush_notifications(db)
        assert db.query(AlertNotification).filter_by(alert_id=second, channel="in_app", status="available").count() == 3
        poison_row = db.query(AlertNotification).filter_by(alert_id=first).one()
        assert poison_row.status == "retry" and poison_row.last_safe_error == "dispatch_error"
        assert "secret poison" not in str(poison_row.to_dict())
    monkeypatch.setattr(service, "_process_one", original)
    monkeypatch.setattr(Config, "NOTIFICATION_MODE", "external")
    monkeypatch.setattr(Config, "NOTIFICATION_ALLOW_EXTERNAL", True)
    with database.SessionLocal() as db:
        email = db.query(AlertNotification).filter_by(alert_id=second, channel="email").one()
        email.status = "pending"; db.commit()
        service.flush_notifications(db)
        db.refresh(email)
        assert email.status == "retry" and email.last_safe_error == "missing_configuration"
        email.next_retry_at = utcnow()-timedelta(seconds=1); db.commit()
        monkeypatch.setattr(service, "_send_external", lambda *_: (_ for _ in ()).throw(TimeoutError("token=secret")))
        service.flush_notifications(db)
        db.refresh(email)
        assert email.last_safe_error == "provider_timeout"


def test_overlapping_windows_preserved_and_origins_not_waveform_source(triage):
    c, payload = triage["client"], triage["payload"]
    body = {**payload, "beat_class": "V", "anomaly_type": "PVC", "severity": "warning", "waveform": [.2]*1080}
    first = c.post("/api/v1/edge/alerts", json=body)
    assert first.status_code == 201, first.text
    assert c.post("/api/v1/edge/alerts", json=body).json() == first.json()
    second = c.post("/api/v1/edge/alerts", json={**body, "event_id": "overlap-2", "sequence": 1, "severity": "critical", "sampled_at": (utcnow()-timedelta(minutes=5, seconds=-1)).isoformat()})
    assert second.status_code == 201, second.text
    rule = c.post("/api/v1/edge/alerts", json={**body, "event_id": "rule-3", "sequence": 2, "beat_class": "BRADY"})
    assert rule.status_code == 201, rule.text
    with database.SessionLocal() as db:
        assert db.query(ECGAlert).count() == db.query(ECGSegment).count() == 3
        assert {row.origin for row in db.query(ECGAlert)} == {"ai", "rule"}
        assert {row.analysis_json["source"] for row in db.query(ECGSegment)} == {"synthetic"}


def test_escalation_audit_failure_rolls_back_intent(triage):
    alert_id = ecg_alert(triage).json()["alert_id"]
    with database.SessionLocal() as db:
        alert = db.get(ECGAlert, alert_id)
        alert.created_at = alert.received_at = utcnow()-timedelta(minutes=2)
        db.commit()
    def fail(_mapper, _connection, target):
        if target.action == "alert.escalation":
            raise RuntimeError("stage audit failure")
    event.listen(AuditLog, "before_insert", fail)
    try:
        with database.SessionLocal() as db, pytest.raises(RuntimeError, match="stage audit"):
            create_escalations(db)
    finally:
        event.remove(AuditLog, "before_insert", fail)
    with database.SessionLocal() as db:
        assert not db.get(ECGAlert, alert_id).escalated
        assert db.query(AlertNotification).filter(AlertNotification.stage != "initial").count() == 0
