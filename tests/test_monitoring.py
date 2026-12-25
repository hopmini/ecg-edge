"""Monitoring works without any clinic catalog, booking or prescription API."""
import pytest
from sqlalchemy.orm import Session
from application import database
from application.models import DeviceAssignment, MonitoringSession, Wearer, WearerAccess, User, WearableDevice
from tests.test_auth_rbac import _setup_app
from tests.test_identity_security import _headers


@pytest.fixture
def monitoring(tmp_path):
    client = _setup_app(tmp_path)
    admin, monitor, viewer = (_headers(client, name) for name in ("admin", "monitor", "viewer"))
    assert client.post("/api/v1/admin/users", headers=admin, json={"username": "wearer", "password": "wearer123", "full_name": "Synthetic wearer", "role": "wearer"}).status_code == 201
    wearer = _headers(client, "wearer")
    with database.SessionLocal() as db:
        person = db.query(Wearer).filter(Wearer.user_id.is_not(None)).one()
        patient_id = person.id
        monitor_id = db.query(User).filter_by(username="monitor").one().id
    node = client.post("/api/v1/edge-nodes", headers=admin, json={"node_code": "monitor-test", "name": "Synthetic edge"})
    assert node.status_code == 201
    device = client.post("/api/v1/devices", headers=admin, json={"device_code": "monitor-test", "name": "Synthetic wearable", "edge_node_id": node.json()["id"]})
    assert device.status_code == 201
    return client, admin, monitor, viewer, wearer, patient_id, monitor_id, device.json()["id"]


def grant_access(ctx):
    client, admin, _, _, _, person, monitor_id, _ = ctx
    response = client.post("/api/v1/admin/wearer-access", headers=admin,
        json={"user_id": monitor_id, "patient_id": person, "access_level": "monitor"})
    assert response.status_code == 201


def test_admin_operator_requires_scope_and_keeps_job_ownership(monitoring):
    client, admin, _, _, _, person, _, device = monitoring
    assignment = f"/api/v1/devices/{device}/assign"
    assert client.post(assignment, headers=admin, json={"patient_id": person, "source": "synthetic"}).status_code == 403
    with database.SessionLocal() as db:
        admin_id = db.query(User).filter_by(username="admin").one().id
    grant = client.post("/api/v1/admin/wearer-access", headers=admin,
        json={"user_id": admin_id, "patient_id": person, "access_level": "monitor"})
    assert grant.status_code == 201
    session = client.post(assignment, headers=admin, json={"patient_id": person, "source": "synthetic"})
    assert session.status_code == 201, session.text
    with database.SessionLocal() as db:
        device_code = db.get(WearableDevice, device).device_code
    demo = {"device_code": device_code, "event_type": "normal", "duration_seconds": 1}
    assert client.post("/api/v1/demo/inject", headers=admin, json=demo).status_code == 200
    assert client.patch(f"/api/v1/wearers/{person}", headers=admin,
        json={"bpm_low_threshold": 45, "bpm_high_threshold": 130}).status_code == 200
    assert client.get("/api/v1/ai/jobs", headers=admin).status_code == 200
    assert client.delete(f"/api/v1/admin/wearer-access/{grant.json()['id']}", headers=admin).status_code == 200
    assert client.get(f"/api/v1/wearers/{person}", headers=admin).status_code == 403
    assert client.post("/api/v1/demo/inject", headers=admin, json=demo).status_code == 403
    assert client.post(f"/api/v1/devices/{device}/return", headers=admin, json={}).status_code == 403


def test_session_without_booking_and_authoritative_scope(monitoring):
    client, admin, monitor, viewer, wearer, person, _, device = monitoring
    path = f"/api/v1/devices/{device}/assign"
    body = {"patient_id": person, "source": "synthetic"}
    assert client.post(path, headers=monitor, json=body).status_code == 403
    grant_access(monitoring)
    assert client.post(path, headers=viewer, json=body).status_code == 403
    assert client.post(path, headers=monitor, json={**body, "appointment_id": "obsolete"}).status_code == 422
    response = client.post(path, headers=monitor, json=body)
    assert response.status_code == 201, response.text
    assert client.post(path, headers=monitor, json=body).status_code == 409
    sessions = client.get("/api/v1/monitoring-sessions", headers=wearer).json()["objects"]
    assert len(sessions) == 1 and sessions[0]["status"] == "active"
    assert sessions[0]["patient_id"] == person
    assert client.post(f"/api/v1/devices/{device}/return", headers=monitor, json={}).status_code == 200
    assert client.get("/api/v1/monitoring-sessions", headers=wearer).json()["objects"][0]["status"] == "completed"
    assert client.post(path, headers=monitor, json=body).status_code == 201
    history = client.get("/api/v1/monitoring-sessions", headers=wearer).json()["objects"]
    assert len(history) == 2 and {s["status"] for s in history} == {"active", "completed"}
    active = next(s for s in history if s["status"] == "active")
    assert client.post(f"/api/v1/monitoring-sessions/{active['id']}/stop", headers=monitor, json={}).status_code == 200
    assert client.get(f"/api/v1/devices/{device}", headers=admin).json()["patient_id"] is None


def test_assignment_and_audit_rollback_together(monitoring, monkeypatch):
    client, _, monitor, _, _, person, _, device = monitoring
    grant_access(monitoring)
    original = Session.add
    def fail_audit(self, obj, *args, **kwargs):
        from application.models import AuditLog
        if isinstance(obj, AuditLog):
            raise RuntimeError("audit unavailable")
        return original(self, obj, *args, **kwargs)
    monkeypatch.setattr(Session, "add", fail_audit)
    with pytest.raises(RuntimeError, match="audit unavailable"):
        client.post(f"/api/v1/devices/{device}/assign", headers=monitor, json={"patient_id": person})
    with database.SessionLocal() as db:
        assert db.query(DeviceAssignment).filter_by(device_id=device).count() == 0
        assert db.query(MonitoringSession).filter_by(device_id=device).count() == 0


def test_removed_clinic_routes_and_schema(monitoring):
    client, admin, *_ = monitoring
    for path in ["/register", "/wearer", "/api/v1/symptoms", "/services", "/doctor", "/patient", "/api/v1/appointments", "/api/v1/appointments/slots", "/api/v1/medical-services", "/api/v1/doctors", "/api/v1/encounters", "/api/v1/prescriptions"]:
        assert client.get(path, headers=admin).status_code == 404, path
    assert not {"medical_services", "appointments", "clinical_encounters", "prescriptions"}.intersection(database.Base.metadata.tables)


def test_historical_manual_alerts_preserved_outside_ecg_queue(monitoring):
    from datetime import timedelta
    from application.models.base import utcnow
    from application.models import ECGAlert, AlertNotification
    from application.services.notification_service import enqueue_dispatch, flush_notifications, create_escalations
    client, _, monitor, _, _, person, *_ = monitoring
    grant_access(monitoring)
    with database.SessionLocal() as db:
        archived = ECGAlert(patient_id=person, origin="symptom", beat_class="SYMPTOM", anomaly_type="Historical report", severity="critical", received_at=utcnow()-timedelta(minutes=2))
        current = ECGAlert(patient_id=person, origin="rule", beat_class="TACHY", anomaly_type="Synthetic ECG")
        db.add_all([archived, current]); db.flush()
        enqueue_dispatch(db, archived)
        db.commit()
        archived_id, current_id = archived.id, current.id
    result = client.get("/api/v1/alerts", headers=monitor).json()
    assert result["total"] == 1 and result["objects"][0]["id"] == current_id
    with database.SessionLocal() as db:
        assert db.get(ECGAlert, archived_id) is not None
        assert create_escalations(db, escalation_seconds=1) == 0
        flush_notifications(db)
        row = db.query(AlertNotification).filter_by(alert_id=archived_id).one()
        assert row.status == "suppressed" and row.last_safe_error == "retired_alert_source"


def test_ecg_reports_keep_scope_unicode_and_escaped_content(monitoring):
    from io import BytesIO
    from pypdf import PdfReader
    from application.models import ECGAlert
    client, _, monitor, viewer, wearer, person, *_ = monitoring
    grant_access(monitoring)
    with database.SessionLocal() as db:
        db.get(Wearer, person).full_name = "Người đeo <script>test</script>"
        db.add(ECGAlert(patient_id=person, beat_class="TACHY", anomaly_type="Synthetic <script>test</script>", note="=1+1"))
        db.commit()
    prefix = f"/api/v1/wearers/{person}/report"
    for suffix in ("", ".pdf", ".csv"):
        assert client.get(prefix + suffix, headers=viewer).status_code == 403
    html = client.get(prefix, headers=monitor)
    assert html.status_code == 200 and "<script>test</script>" not in html.text
    assert "&lt;script&gt;" in html.text and "Đơn đã phát hành" not in html.text
    pdf = client.get(prefix + ".pdf", headers=wearer)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert "Người đeo" in "".join(page.extract_text() for page in PdfReader(BytesIO(pdf.content)).pages)
    csv = client.get(prefix + ".csv", headers=monitor)
    assert csv.status_code == 200 and "'=1+1" in csv.text
    assert all(response.headers["cache-control"] == "no-store" for response in (html, pdf, csv))
