"""Opt-in checks against a dedicated, disposable PostgreSQL database."""

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from threading import Barrier, Event
from uuid import uuid4

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from application.database import Base
from application.models.model_wearer import Wearer
from application.models.model_user import WearerAccess, User
from tests.test_migrations import migration_config


@pytest.fixture
def postgres_engine():
    uri = os.getenv("ECG_TEST_DATABASE_URI")
    if not uri:
        pytest.skip("Set ECG_TEST_DATABASE_URI to a disposable ecg_test_* database")
    url = make_url(uri)
    if not url.database or not url.database.startswith("ecg_test_"):
        pytest.fail("PostgreSQL integration checks require an explicit ecg_test_* database")
    command.upgrade(migration_config(uri), "head")
    engine = create_engine(uri)
    try:
        yield engine
    finally:
        engine.dispose()


def test_postgres_schema_matches_models_and_enforces_identity(postgres_engine):
    with postgres_engine.connect() as connection:
        assert compare_metadata(MigrationContext.configure(connection), Base.metadata) == []
    with Session(postgres_engine) as db:
        user = User(username=f"identity-{uuid4()}", full_name="Test user", password_hash="test-only", role="wearer")
        db.add(user)
        db.flush()
        patient = Wearer(patient_code=f"TEST-{uuid4()}", full_name="Test patient", user_id=user.id)
        db.add(patient)
        db.flush()
        with pytest.raises(IntegrityError), db.begin_nested():
            db.add(Wearer(patient_code=f"TEST-{uuid4()}", full_name="Duplicate identity", user_id=user.id))
            db.flush()
        with pytest.raises(IntegrityError), db.begin_nested():
            patient.assigned_doctor_id = str(uuid4())
            db.flush()
        db.add(WearerAccess(user_id=user.id, patient_id=patient.id))
        db.flush()
        with pytest.raises(IntegrityError), db.begin_nested():
            db.add(WearerAccess(user_id=user.id, patient_id=patient.id))
            db.flush()
        db.rollback()


@pytest.mark.parametrize("mismatch", [None, "severity", "origin", "attempts", "partial", "unique", "index", "nullable", "type", "partial_columns", "fk_symptom_ondelete_CASCADE", "fk_notification_onupdate_SET_NULL", "fk_symptom_ondelete_NO_ACTION", "fk_notification_onupdate_NO_ACTION"])
def test_postgres_triage_adoption_validates_native_definitions(postgres_engine, mismatch, monkeypatch):
    from alembic.operations import Operations
    from sqlalchemy import inspect, text
    from tests.test_migrations import incompatible_triage_metadata, triage_revision

    revision = triage_revision()
    monkeypatch.setattr(revision.context, "is_offline_mode", lambda: False)
    with postgres_engine.connect() as connection, connection.begin() as transaction:
        schema = "triage_adoption_" + uuid4().hex
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        connection.execute(text(f'SET LOCAL search_path TO "{schema}"'))
        metadata = incompatible_triage_metadata(mismatch)
        metadata.create_all(connection)
        def state():
            inspector = inspect(connection)
            return {name: (inspector.get_columns(name), inspector.get_check_constraints(name),
                inspector.get_indexes(name), inspector.get_foreign_keys(name)) for name in metadata.tables}
        before = repr(state())
        with Operations.context(MigrationContext.configure(connection)):
            if mismatch and not mismatch.endswith("NO_ACTION"):
                with pytest.raises(RuntimeError, match="(Incompatible|Missing|Partial).*triage"):
                    revision.upgrade()
            else:
                revision.upgrade()
        assert repr(state()) == before
        transaction.rollback()


def test_postgres_triage_upgrade_preserves_legacy_notification_history(postgres_engine, monkeypatch):
    import importlib.util
    import sqlalchemy as sa
    from alembic.operations import Operations
    from tests.test_migrations import ROOT, legacy_metadata, triage_revision

    revision = triage_revision()
    monkeypatch.setattr(revision.context, "is_offline_mode", lambda: False)
    with postgres_engine.connect() as connection, connection.begin() as transaction:
        schema = "triage_history_" + uuid4().hex
        connection.execute(sa.text(f'CREATE SCHEMA "{schema}"'))
        connection.execute(sa.text(f'SET LOCAL search_path TO "{schema}"'))
        metadata = legacy_metadata()
        metadata.create_all(connection)
        with Operations.context(MigrationContext.configure(connection)):
            for filename in ("0002_identity.py", "0003_care.py", "0004_ecg_storage.py"):
                spec = importlib.util.spec_from_file_location("prior_revision", ROOT / "alembic/versions" / filename)
                prior = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(prior)
                prior.upgrade()
            before, alert_id = {}, str(uuid4())
            for name in ("ecg_alerts", "alert_notifications"):
                table, values = metadata.tables[name], {}
                for column in table.c:
                    if column.nullable:
                        continue
                    if isinstance(column.type, sa.DateTime):
                        value = datetime(2026, 1, 1, tzinfo=timezone.utc)
                    elif isinstance(column.type, sa.Boolean):
                        value = False
                    elif isinstance(column.type, (sa.Integer, sa.Float)):
                        value = 1
                    else:
                        value = "historical"
                    values[column.name] = value
                values["id"] = alert_id if name == "ecg_alerts" else str(uuid4())
                if name == "alert_notifications":
                    values["alert_id"] = alert_id
                connection.execute(table.insert().values(**values))
                before[name] = connection.execute(table.select()).mappings().one()
            revision.upgrade()
        for name, row in before.items():
            assert connection.execute(metadata.tables[name].select()).mappings().one() == row
        assert connection.execute(sa.text("SELECT origin FROM ecg_alerts")).scalar_one() == "legacy"
        assert connection.execute(sa.text("SELECT attempts,stage FROM alert_notifications")).one() == (0, "initial")
        transaction.rollback()


@pytest.mark.parametrize("mismatch", [None, "version", "status", "predicate", "full_index", "root_unique", "parent_unique", "encounter_unique", "followup_unique", "partial_columns", "partial_followup_index", "fk_followup_ondelete_CASCADE", "fk_root_onupdate_SET_NULL", "fk_followup_ondelete_NO_ACTION", "fk_root_onupdate_NO_ACTION"])
def test_postgres_clinical_adoption_validates_native_definitions(postgres_engine, mismatch, monkeypatch):
    from alembic.operations import Operations
    from sqlalchemy import inspect, text
    from tests.test_migrations import clinical_revision, incompatible_clinical_metadata

    revision = clinical_revision()
    monkeypatch.setattr(revision.context, "is_offline_mode", lambda: False)
    with postgres_engine.connect() as connection, connection.begin() as transaction:
        schema = "clinical_adoption_" + uuid4().hex
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        connection.execute(text(f'SET LOCAL search_path TO "{schema}"'))
        metadata = incompatible_clinical_metadata(mismatch)
        metadata.create_all(connection)
        def state():
            inspector = inspect(connection)
            return {name: (inspector.get_columns(name), inspector.get_check_constraints(name),
                inspector.get_indexes(name), inspector.get_foreign_keys(name)) for name in metadata.tables}
        before = repr(state())
        with Operations.context(MigrationContext.configure(connection)):
            if mismatch and not mismatch.endswith("NO_ACTION"):
                with pytest.raises(RuntimeError, match="(Incompatible|Missing|Partial).*clinical"):
                    revision.upgrade()
            else:
                revision.upgrade()
        assert repr(state()) == before
        transaction.rollback()


@pytest.mark.parametrize("mismatch", [None, "price", "predicate", "inventory"])
def test_postgres_care_adoption_checks_reflected_definitions(postgres_engine, mismatch, monkeypatch):
    """Transactional private schema leaves shared integration tables untouched."""
    import importlib.util
    from alembic.operations import Operations
    from sqlalchemy import inspect, text
    from tests.test_migrations import ROOT, incompatible_care_metadata

    spec = importlib.util.spec_from_file_location("care_revision", ROOT / "alembic/versions/0003_care.py")
    revision = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(revision)
    monkeypatch.setattr(revision.context, "is_offline_mode", lambda: False)
    with postgres_engine.connect() as connection, connection.begin() as transaction:
        schema = "care_adoption_" + uuid4().hex
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        connection.execute(text(f'SET LOCAL search_path TO "{schema}"'))
        metadata = incompatible_care_metadata(mismatch) if mismatch else Base.metadata
        metadata.create_all(connection)
        inspector = inspect(connection)
        before = {name: (inspector.get_check_constraints(name), inspector.get_indexes(name)) for name in metadata.tables}
        with Operations.context(MigrationContext.configure(connection)):
            if mismatch:
                with pytest.raises(RuntimeError, match="Incompatible.*(care|inventory)"):
                    revision.upgrade()
            else:
                revision.upgrade()
        inspector = inspect(connection)
        assert {name: (inspector.get_check_constraints(name), inspector.get_indexes(name)) for name in metadata.tables} == before
        transaction.rollback()


@pytest.mark.parametrize("kind", ["device_assignment", "patient_assignment"])
def test_postgres_concurrent_care_conflicts_have_one_winner(postgres_engine, kind):
    from application.models.model_monitoring import DeviceAssignment
    from application.models.model_device import WearableDevice

    suffix = str(uuid4())
    with Session(postgres_engine) as db:
        doctors = [User(username=f"doctor-{i}-{suffix}", full_name="Test doctor", password_hash="test-only", role="monitor") for i in range(2)]
        patients = [Wearer(patient_code=f"patient-{i}-{suffix}", full_name="Test patient") for i in range(2)]
        devices = [WearableDevice(device_code=f"device-{i}-{suffix}", name="Test device") for i in range(2)]
        db.add_all([*doctors, *patients, *devices])
        db.commit()
        doctor_ids = [row.id for row in doctors]
        patient_ids = [row.id for row in patients]
        device_ids = [row.id for row in devices]

    barrier = Barrier(2)

    def attempt(index):
        with Session(postgres_engine) as db:
            row = DeviceAssignment(doctor_id=doctor_ids[index],
                patient_id=patient_ids[0 if kind == "patient_assignment" else index],
                device_id=device_ids[0 if kind == "device_assignment" else index])
            db.add(row)
            barrier.wait(timeout=10)
            try:
                db.commit()
                return "created"
            except IntegrityError:
                db.rollback()
                return "conflict"

    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            assert sorted(pool.map(attempt, range(2))) == ["conflict", "created"]
    finally:
        with Session(postgres_engine) as db:
            db.query(DeviceAssignment).filter(DeviceAssignment.device_id.in_(device_ids)).delete(synchronize_session=False)
            db.query(WearableDevice).filter(WearableDevice.id.in_(device_ids)).delete(synchronize_session=False)
            db.query(Wearer).filter(Wearer.id.in_(patient_ids)).delete(synchronize_session=False)
            db.query(User).filter(User.id.in_(doctor_ids)).delete(synchronize_session=False)
            db.commit()


@pytest.mark.parametrize("mismatch", [None, "check", "unique", "partial", "attribution", "fk_ondelete_CASCADE", "fk_ondelete_SET_NULL", "fk_onupdate_CASCADE", "fk_onupdate_SET_NULL", "fk_ondelete_NO_ACTION", "fk_onupdate_NO_ACTION"])
def test_postgres_storage_adoption_validates_native_definitions(postgres_engine, mismatch, monkeypatch):
    import importlib.util
    from alembic.operations import Operations
    from sqlalchemy import inspect, text
    from tests.test_migrations import ROOT, incompatible_storage_metadata

    spec = importlib.util.spec_from_file_location("storage_revision", ROOT / "alembic/versions/0004_ecg_storage.py")
    revision = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(revision)
    monkeypatch.setattr(revision.context, "is_offline_mode", lambda: False)
    with postgres_engine.connect() as connection, connection.begin() as transaction:
        schema = "storage_adoption_" + uuid4().hex
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        connection.execute(text(f'SET LOCAL search_path TO "{schema}"'))
        metadata = incompatible_storage_metadata(mismatch) if mismatch else Base.metadata
        metadata.create_all(connection)
        inspector = inspect(connection)
        before = {name: (inspector.get_check_constraints(name), inspector.get_indexes(name), inspector.get_foreign_keys(name)) for name in metadata.tables}
        with Operations.context(MigrationContext.configure(connection)):
            if mismatch and not mismatch.endswith("NO_ACTION"):
                with pytest.raises(RuntimeError, match="(Incompatible|Missing).*ECG"):
                    revision.upgrade()
            else:
                revision.upgrade()
        inspector = inspect(connection)
        assert {name: (inspector.get_check_constraints(name), inspector.get_indexes(name), inspector.get_foreign_keys(name)) for name in metadata.tables} == before
        transaction.rollback()


@pytest.mark.parametrize("kind", ["node_event", "session_sequence"])
def test_postgres_concurrent_ingest_identity_has_one_winner(postgres_engine, kind):
    from application.models.base import utcnow
    from application.models.model_monitoring import DeviceAssignment, MonitoringSession
    from application.models.model_device import EdgeNode, WearableDevice
    from application.models.model_ecg_segment import ECGIngestEvent

    suffix = str(uuid4())
    now = utcnow()
    with Session(postgres_engine) as db:
        doctor = User(username=f"ingest-{suffix}", full_name="Test doctor", password_hash="test-only", role="monitor")
        patient = Wearer(patient_code=suffix, full_name="Test patient")
        edge = EdgeNode(node_code=suffix, name="Test edge")
        db.add_all([doctor, patient, edge])
        db.flush()
        device = WearableDevice(device_code=suffix, name="Test wearable", edge_node_id=edge.id, patient_id=patient.id, inventory_status="assigned")
        db.add(device)
        db.flush()
        assignment = DeviceAssignment(device_id=device.id, patient_id=patient.id, doctor_id=doctor.id)
        db.add(assignment)
        db.flush()
        monitoring = MonitoringSession(patient_id=patient.id, device_id=device.id, edge_node_id=edge.id, assignment_id=assignment.id)
        db.add(monitoring)
        db.commit()
        ids = dict(session_id=monitoring.id, patient_id=patient.id, device_id=device.id, edge_node_id=edge.id)
        doctor_id, assignment_id = doctor.id, assignment.id
    barrier = Barrier(2)

    def attempt(index):
        with Session(postgres_engine) as db:
            db.add(ECGIngestEvent(**ids, schema_version=1,
                event_id=suffix if kind == "node_event" else f"{suffix}-{index}",
                stream_kind=("window" if index == 0 else "metric") if kind == "node_event" else "window",
                sequence=index if kind == "node_event" else 0, sampled_at=now, received_at=now,
                fingerprint="a" * 64, sequence_status="first", response_json={"status": "accepted"}))
            barrier.wait(timeout=10)
            try:
                db.commit()
                return "created"
            except IntegrityError:
                db.rollback()
                return "conflict"

    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            assert sorted(pool.map(attempt, range(2))) == ["conflict", "created"]
        with Session(postgres_engine) as db:
            assert db.query(ECGIngestEvent).filter_by(session_id=ids["session_id"]).count() == 1
    finally:
        with Session(postgres_engine) as db:
            db.query(ECGIngestEvent).filter_by(session_id=ids["session_id"]).delete(synchronize_session=False)
            db.query(MonitoringSession).filter_by(id=ids["session_id"]).delete(synchronize_session=False)
            db.query(DeviceAssignment).filter_by(id=assignment_id).delete(synchronize_session=False)
            db.query(WearableDevice).filter_by(id=ids["device_id"]).delete(synchronize_session=False)
            db.query(EdgeNode).filter_by(id=ids["edge_node_id"]).delete(synchronize_session=False)
            db.query(Wearer).filter_by(id=ids["patient_id"]).delete(synchronize_session=False)
            db.query(User).filter_by(id=doctor_id).delete(synchronize_session=False)
            db.commit()


@pytest.mark.parametrize("stream_kind", ["window", "alert"])
def test_postgres_concurrent_real_ingest_retry_has_one_commit_and_side_effect(postgres_engine, tmp_path, monkeypatch, stream_kind):
    from datetime import timedelta
    from application.config import Config
    from application.controllers.api_ecg_ingest import EdgeAlertPayload, WindowPayload
    from application.models.base import utcnow
    from application.models.model_monitoring import DeviceAssignment, MonitoringSession
    from application.models.model_device import EdgeNode, WearableDevice
    from application.models.model_ecg_alert import ECGAlert
    from application.models.model_ecg_segment import ECGIngestEvent, ECGSegment
    from application.models.model_notification import AlertNotification
    from application.models.model_user import AuditLog
    import application.services.ecg_ingest_service as ingest_service

    monkeypatch.setattr(Config, "ECG_STORAGE_PATH", str(tmp_path))
    suffix, node_key = str(uuid4()), uuid4().hex
    started = utcnow() - timedelta(minutes=1)
    with Session(postgres_engine) as db:
        doctor = User(username=f"retry-{suffix}", full_name="Test doctor", password_hash="test-only", role="monitor")
        patient = Wearer(patient_code=suffix, full_name="Test patient")
        edge = EdgeNode(node_code=suffix, name="Test edge", api_key=node_key)
        db.add_all([doctor, patient, edge])
        db.flush()
        patient.assigned_doctor_id = doctor.id
        device = WearableDevice(device_code=suffix, name="Test wearable", edge_node_id=edge.id,
            patient_id=patient.id, inventory_status="assigned")
        db.add(device)
        db.flush()
        assignment = DeviceAssignment(device_id=device.id, patient_id=patient.id, doctor_id=doctor.id, assigned_at=started)
        db.add(assignment)
        db.flush()
        monitoring = MonitoringSession(patient_id=patient.id, device_id=device.id, edge_node_id=edge.id,
            assignment_id=assignment.id, started_at=started)
        db.add(monitoring)
        db.commit()
        ids = dict(session_id=monitoring.id, patient_id=patient.id, device_id=device.id, edge_node_id=edge.id)
        doctor_id, assignment_id = doctor.id, assignment.id

    body = dict(schema_version=1, event_id=suffix, session_id=ids["session_id"],
        device_code=suffix, edge_node_code=suffix, sequence=0,
        sampled_at=started + timedelta(seconds=10), sample_rate_hz=360, unit="mV", source="synthetic")
    samples = [.1, .2, -.1] * 360
    if stream_kind == "window":
        payload = WindowPayload(**body, samples=samples).model_dump()
    else:
        payload = EdgeAlertPayload(**body, waveform=samples, r_peaks=[100, 450, 800],
            beat_class="V", anomaly_type="Test-only anomaly", severity="warning", confidence=.9).model_dump()
    barrier = Barrier(2)

    original_context = ingest_service.verified_context
    def simultaneous_context(*args, **kwargs):
        barrier.wait(timeout=10)
        return original_context(*args, **kwargs)

    def attempt(_):
        with Session(postgres_engine) as db:
            return ingest_service.ingest_event(db, payload, stream_kind, key=node_key)

    monkeypatch.setattr(ingest_service, "verified_context", simultaneous_context)
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(attempt, range(2)))
        assert results[0][0] == results[1][0]
        assert sum(len(broadcasts) for _, broadcasts in results) == (1 if stream_kind == "alert" else 0)
        assert len(list(tmp_path.glob("*.f32"))) == 1
        with Session(postgres_engine) as db:
            assert db.query(ECGIngestEvent).filter_by(session_id=ids["session_id"]).count() == 1
            assert db.query(ECGSegment).filter_by(session_id=ids["session_id"]).count() == 1
            alerts = db.query(ECGAlert).filter_by(session_id=ids["session_id"]).all()
            assert len(alerts) == (1 if stream_kind == "alert" else 0)
            if alerts:
                notification = db.query(AlertNotification).filter_by(alert_id=alerts[0].id).one()
                assert notification.status == "pending"
                assert db.query(AuditLog).filter_by(resource_id=alerts[0].id).count() == 1
    finally:
        with Session(postgres_engine) as db:
            alert_ids = [row[0] for row in db.query(ECGAlert.id).filter_by(session_id=ids["session_id"])]
            db.query(AlertNotification).filter(AlertNotification.alert_id.in_(alert_ids)).delete(synchronize_session=False)
            db.query(AuditLog).filter(AuditLog.resource_id.in_(alert_ids)).delete(synchronize_session=False)
            db.query(ECGAlert).filter_by(session_id=ids["session_id"]).delete(synchronize_session=False)
            db.query(ECGSegment).filter_by(session_id=ids["session_id"]).delete(synchronize_session=False)
            db.query(ECGIngestEvent).filter_by(session_id=ids["session_id"]).delete(synchronize_session=False)
            db.query(MonitoringSession).filter_by(id=ids["session_id"]).delete(synchronize_session=False)
            db.query(DeviceAssignment).filter_by(id=assignment_id).delete(synchronize_session=False)
            db.query(WearableDevice).filter_by(id=ids["device_id"]).delete(synchronize_session=False)
            db.query(EdgeNode).filter_by(id=ids["edge_node_id"]).delete(synchronize_session=False)
            db.query(Wearer).filter_by(id=ids["patient_id"]).delete(synchronize_session=False)
            db.query(User).filter_by(id=doctor_id).delete(synchronize_session=False)
            db.commit()


def test_postgres_ingest_waits_for_return_and_refreshes_original_interval(postgres_engine, tmp_path, monkeypatch):
    import time
    from datetime import timedelta
    from fastapi import HTTPException
    from sqlalchemy import text
    from application.config import Config
    from application.controllers.api_device import close_assignment, device_row
    from application.models import DeviceAssignment, EdgeNode, ECGIngestEvent, ECGSegment, MonitoringSession, WearableDevice
    from application.models.base import utcnow
    from application.services.ecg_ingest_service import ingest_event

    monkeypatch.setattr(Config, "ECG_STORAGE_PATH", str(tmp_path))
    suffix, node_key = str(uuid4()), uuid4().hex
    started = utcnow()-timedelta(minutes=1)
    with Session(postgres_engine) as db:
        doctor = User(username=f"lifecycle-{suffix}", full_name="Test doctor", password_hash="test-only", role="monitor")
        patient = Wearer(patient_code=suffix, full_name="Test patient")
        node = EdgeNode(node_code=suffix, name="Test edge", api_key=node_key)
        db.add_all([doctor, patient, node]); db.flush()
        patient.assigned_doctor_id = doctor.id
        device = WearableDevice(device_code=suffix, name="Test wearable", edge_node_id=node.id, patient_id=patient.id, inventory_status="assigned")
        db.add(device); db.flush()
        assignment = DeviceAssignment(device_id=device.id, patient_id=patient.id, doctor_id=doctor.id, assigned_at=started)
        db.add(assignment); db.flush()
        monitoring = MonitoringSession(patient_id=patient.id, device_id=device.id, edge_node_id=node.id, assignment_id=assignment.id, started_at=started)
        db.add(monitoring); db.commit()
        doctor_id, patient_id, node_id, device_id, assignment_id, session_id = doctor.id, patient.id, node.id, device.id, assignment.id, monitoring.id
    preloaded, start_ingest = Event(), Event()
    worker_pid = []
    body = dict(schema_version=1, event_id=suffix, session_id=session_id, device_code=suffix,
        edge_node_code=suffix, sequence=0, sampled_at=utcnow()+timedelta(seconds=30),
        sample_rate_hz=360, unit="mV", source="synthetic", samples=[.1] * 360)

    def attempt():
        with Session(postgres_engine) as db:
            # Hold strong references: identity-map rows must refresh after lifecycle lock waits.
            stale = [db.get(WearableDevice, device_id), db.get(DeviceAssignment, assignment_id), db.get(MonitoringSession, session_id)]
            worker_pid.append(db.execute(text("SELECT pg_backend_pid()")).scalar_one())
            preloaded.set()
            assert start_ingest.wait(5)
            try:
                ingest_event(db, body, "window", key=node_key)
                return 201
            except HTTPException as exc:
                assert stale
                return exc.status_code

    try:
        with Session(postgres_engine) as lifecycle, ThreadPoolExecutor(max_workers=1) as pool:
            locked_device = device_row(lifecycle, device_id)
            future = pool.submit(attempt)
            try:
                assert preloaded.wait(5)
                start_ingest.set()
                deadline = time.monotonic()+5
                while time.monotonic() < deadline:
                    if lifecycle.execute(text("SELECT cardinality(pg_blocking_pids(:pid))"), {"pid": worker_pid[0]}).scalar_one():
                        break
                    time.sleep(.01)
                else:
                    pytest.fail("Ingest never waited for legitimate lifecycle transaction")
                close_assignment(lifecycle, lifecycle.get(User, doctor_id), locked_device)
            finally:
                start_ingest.set()
                lifecycle.rollback()  # Release wearable lock even when assertion fails.
            assert future.result(timeout=5) == 422
        with Session(postgres_engine) as db:
            assert db.get(MonitoringSession, session_id).status == "completed"
            assert db.get(DeviceAssignment, assignment_id).returned_at is not None
            assert db.query(ECGIngestEvent).filter_by(session_id=session_id).count() == 0
            assert db.query(ECGSegment).filter_by(session_id=session_id).count() == 0
        assert not list(tmp_path.glob("*.f32"))
    finally:
        with Session(postgres_engine) as db:
            db.query(ECGSegment).filter_by(session_id=session_id).delete(synchronize_session=False)
            db.query(ECGIngestEvent).filter_by(session_id=session_id).delete(synchronize_session=False)
            db.query(MonitoringSession).filter_by(id=session_id).delete(synchronize_session=False)
            db.query(DeviceAssignment).filter_by(id=assignment_id).delete(synchronize_session=False)
            db.query(WearableDevice).filter_by(id=device_id).delete(synchronize_session=False)
            db.query(EdgeNode).filter_by(id=node_id).delete(synchronize_session=False)
            db.query(WearerAccess).filter_by(patient_id=patient_id).delete(synchronize_session=False)
            db.query(Wearer).filter_by(id=patient_id).delete(synchronize_session=False)
            # close_assignment's required audit is test-owned too.
            from application.models import AuditLog
            db.query(AuditLog).filter_by(resource_id=assignment_id).delete(synchronize_session=False)
            db.query(User).filter_by(id=doctor_id).delete(synchronize_session=False)
            db.commit()
