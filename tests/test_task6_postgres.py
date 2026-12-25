"""Independent PostgreSQL sessions, private disposable schema; no real transports."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier, Event
from time import monotonic
from uuid import uuid4

import pytest
from sqlalchemy import MetaData, event, text
from sqlalchemy.orm import Session

from application.database import Base
from application.models import AlertNotification, DeviceAssignment, ECGAlert, ECGSegment, EdgeNode, MonitoringSession, Wearer, SymptomLog, User, WearableDevice
from application.models.base import utcnow
from application.models.model_user import AuditLog
from application.controllers.api_alert import AlertAckBody, acknowledge_alert
from application.services.notification_service import create_escalations, enqueue_dispatch, flush_notifications
from tests.test_postgres_schema import postgres_engine


@pytest.fixture
def clinical_pg(postgres_engine):
    schema = "task6_"+uuid4().hex
    with postgres_engine.begin() as connection:
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
    engine = postgres_engine.execution_options(schema_translate_map={None: schema})
    metadata = MetaData()
    for table in Base.metadata.sorted_tables:
        table.to_metadata(metadata)
    metadata.create_all(engine)
    with Session(engine) as db:
        doctor = User(username="task6-doctor", full_name="Doctor", role="monitor", email="synthetic@example.test", password_hash="unused")
        user = User(username="task6-self", full_name="Self", role="wearer", password_hash="unused")
        node = EdgeNode(node_code="task6-node", name="Node")
        db.add_all([doctor, user, node]); db.flush()
        patient = Wearer(patient_code="TASK6", full_name="Self", user_id=user.id, assigned_doctor_id=doctor.id)
        db.add(patient); db.flush()
        device = WearableDevice(device_code="task6-wearable", name="Device", patient_id=patient.id, edge_node_id=node.id)
        db.add(device); db.flush()
        assignment = DeviceAssignment(device_id=device.id, patient_id=patient.id, doctor_id=doctor.id, assigned_at=utcnow()-timedelta(hours=1))
        db.add(assignment); db.flush()
        session = MonitoringSession(device_id=device.id, patient_id=patient.id, edge_node_id=node.id, assignment_id=assignment.id, started_at=utcnow()-timedelta(minutes=30))
        db.add(session); db.commit()
        ids = {"patient_id": patient.id, "user_id": user.id, "doctor_id": doctor.id, "session_id": session.id}
    try:
        yield engine, ids
    finally:
        with postgres_engine.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))




def make_old_alert(engine, ids):
    with Session(engine) as db:
        alert = ECGAlert(patient_id=ids["patient_id"], session_id=ids["session_id"], origin="rule", beat_class="TACHY", anomaly_type="Synthetic tachycardia", severity="critical")
        db.add(alert); db.flush()
        enqueue_dispatch(db, alert)
        alert.created_at = alert.received_at = alert.occurred_at = alert.sampled_at = utcnow()-timedelta(minutes=2)
        db.commit()
        return alert.id


def test_postgres_two_scanners_fanout_one_stage(clinical_pg, monkeypatch):
    from sqlalchemy.orm import sessionmaker
    from application import database
    from jobs.device_health_scanner import scan_once
    engine, ids = clinical_pg
    monkeypatch.setattr(database, "SessionLocal", sessionmaker(bind=engine))
    alert_id = make_old_alert(engine, ids)
    barrier = Barrier(2)
    def wait_candidates(_connection, cursor, statement, _parameters, _context, _many):
        if statement.lstrip().startswith("SELECT") and "LEFT OUTER JOIN" in statement and "ecg_alerts.id" in statement:
            barrier.wait(timeout=10)
    event.listen(engine, "after_cursor_execute", wait_candidates)
    def scan(_index):
        return scan_once()["escalated"]
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            assert sorted(pool.map(scan, range(2))) == [0, 1]
    finally:
        event.remove(engine, "after_cursor_execute", wait_candidates)
    with Session(engine) as db:
        flush_notifications(db)
        assert db.query(AlertNotification).count() == 7
        assert db.query(AlertNotification).filter_by(stage="escalation-1", channel="dispatch").count() == 1
        assert db.query(AuditLog).filter_by(action="alert.escalation", resource_id=alert_id).count() == 1
        assert len({row.delivery_key for row in db.query(AlertNotification)}) == 7


@pytest.mark.parametrize("work", ["escalation", "fanout"])
def test_postgres_ack_wins_after_scanner_wait_and_stale_identity(clinical_pg, work):
    engine, ids = clinical_pg
    alert_id = make_old_alert(engine, ids)
    if work == "fanout":
        with Session(engine) as db:
            assert create_escalations(db) == 1
    ready, go = Event(), Event()
    worker_pid = []
    def scan():
        with Session(engine) as db:
            cached = db.get(ECGAlert, alert_id)  # Keep strong reference across lock wait.
            assert cached.status == "new"
            worker_pid.append(db.execute(text("SELECT pg_backend_pid()")).scalar_one())
            ready.set()
            assert go.wait(timeout=10)
            return create_escalations(db) if work == "escalation" else flush_notifications(db)
    with Session(engine) as holder, ThreadPoolExecutor(max_workers=1) as pool:
        holder.query(ECGAlert).filter_by(id=alert_id).with_for_update().one()
        future = pool.submit(scan)
        assert ready.wait(timeout=10)
        go.set()
        blocked = False
        deadline = monotonic()+10
        while monotonic() < deadline:
            with engine.connect() as probe:
                blocked = bool(probe.execute(text("SELECT cardinality(pg_blocking_pids(:pid))"), {"pid": worker_pid[0]}).scalar_one())
            if blocked:
                break
        assert blocked, "Independent scanner must wait for alert lock held by ACK"
        acknowledge_alert(alert_id, AlertAckBody(), holder, holder.get(User, ids["doctor_id"]))
        result = future.result(timeout=10)
        if work == "escalation":
            assert result == 0
    with Session(engine) as db:
        assert db.get(ECGAlert, alert_id).status == "acknowledged"
        assert db.query(AlertNotification).filter(AlertNotification.stage != "initial", AlertNotification.channel != "dispatch").count() == 0
        assert db.query(AuditLog).filter_by(action="alert.escalation").count() == int(work == "fanout")


