"""Scope removal refuses implicit data loss and preserves ECG ownership/history."""
from datetime import datetime, timezone
from contextlib import nullcontext
from importlib.util import module_from_spec, spec_from_file_location
from types import SimpleNamespace
from uuid import uuid4

from alembic import command
from alembic.migration import MigrationContext
from alembic.operations import Operations
import pytest
import sqlalchemy as sa
from sqlalchemy.orm import Session

from application.models import User, Wearer, WearerAccess, EdgeNode, WearableDevice, DeviceAssignment, MonitoringSession, ECGAlert
from tests.test_migrations import ROOT, migration_config
from tests.test_postgres_schema import postgres_engine  # noqa: F401


def populate(engine):
    with Session(engine) as db:
        users = [User(username=role, full_name="Synthetic", role=role, password_hash="test-only", token_version=7)
                 for role in ("doctor", "patient", "relative", "admin")]
        db.add_all(users)
        db.flush()
        wearer = Wearer(patient_code="MIGRATION", full_name="Synthetic", user_id=users[1].id)
        node = EdgeNode(node_code="migration", name="Synthetic edge")
        db.add_all([wearer, node])
        db.flush()
        device = WearableDevice(device_code="migration", name="Synthetic", edge_node_id=node.id, patient_id=wearer.id, inventory_status="assigned")
        db.add(device)
        db.flush()
        assignment = DeviceAssignment(device_id=device.id, patient_id=wearer.id, doctor_id=users[0].id)
        db.add(assignment)
        db.flush()
        session = MonitoringSession(patient_id=wearer.id, device_id=device.id, edge_node_id=node.id, assignment_id=assignment.id)
        db.add(session)
        db.flush()
        db.add_all([WearerAccess(user_id=users[0].id, patient_id=wearer.id, access_level="physician"),
                    ECGAlert(patient_id=wearer.id, session_id=session.id, beat_class="TACHY", anomaly_type="Synthetic migration evidence")])
        db.commit()
    metadata = sa.MetaData()
    metadata.reflect(engine)
    now = datetime.now(timezone.utc)
    ids = {}
    with (nullcontext(engine) if isinstance(engine, sa.Connection) else engine.begin()) as connection:
        for name in ("users", "patients"):
            ids[name] = connection.execute(sa.select(metadata.tables[name].c.id)).scalars().first()
        for name in ("medical_services", "appointments", "clinical_encounters", "prescriptions"):
            table = metadata.tables[name]
            values = {"id": str(uuid4())}
            for column in table.c:
                if column.name == "id" or column.nullable or column.server_default is not None:
                    continue
                if column.foreign_keys:
                    target = next(iter(column.foreign_keys)).column.table.name
                    values[column.name] = values["id"] if target == name else ids[target]
                elif isinstance(column.type, sa.DateTime):
                    values[column.name] = now
                elif isinstance(column.type, sa.Boolean):
                    values[column.name] = False
                elif isinstance(column.type, (sa.Integer, sa.Float)):
                    values[column.name] = 1
                elif isinstance(column.type, sa.JSON):
                    values[column.name] = {}
                else:
                    values[column.name] = "synthetic"
            for key, value in {"category": "examination", "duration_minutes": 30, "status": "completed" if name != "prescriptions" else "issued"}.items():
                if key in table.c:
                    values[key] = value
            connection.execute(table.insert().values(**values))
            ids[name] = values["id"]
        connection.execute(metadata.tables["appointments"].update().values(origin_encounter_id=ids["clinical_encounters"], follow_up_operation_id="migration-cycle"))


def evidence(connection):
    names = ("users", "patients", "device_assignments", "monitoring_sessions", "ecg_alerts")
    return {name: connection.execute(sa.text(f'SELECT * FROM "{name}" ORDER BY id')).mappings().all() for name in names}


def verify(connection, before):
    assert not {"medical_services", "appointments", "clinical_encounters", "prescriptions"}.intersection(sa.inspect(connection).get_table_names())
    after = evidence(connection)
    assert {k: v for k, v in after.items() if k != "users"} == {k: v for k, v in before.items() if k != "users"}
    mapping = {"doctor": "monitor", "patient": "wearer", "relative": "viewer", "admin": "admin"}
    for old, new in zip(before["users"], after["users"]):
        assert new == {**old, "role": mapping[old["role"]], "token_version": 7 + (old["role"] != "admin")}
    assert connection.execute(sa.text("SELECT access_level FROM patient_access")).scalar_one() == "monitor"


def test_sqlite_populated_scope_removal_requires_opt_in_and_preserves_ecg(tmp_path):
    uri = f"sqlite:///{tmp_path}/scope.db"
    config = migration_config(uri)
    command.upgrade(config, "0007_ai_governance")
    engine = sa.create_engine(uri)
    sa.event.listen(engine, "connect", lambda conn, _: conn.execute("PRAGMA foreign_keys=ON"))
    populate(engine)
    raw = tmp_path / "retained-ecg.f32"
    raw.write_bytes(b"immutable ECG test bytes")
    with engine.connect() as connection:
        before = evidence(connection)
    with pytest.raises(RuntimeError, match="Back up first"):
        command.upgrade(config, "head")
    with engine.connect() as connection:
        assert evidence(connection) == before
        assert connection.execute(sa.text("SELECT COUNT(*) FROM prescriptions")).scalar_one() == 1
        assert connection.execute(sa.text("SELECT version_num FROM alembic_version")).scalar_one() == "0007_ai_governance"
    config.cmd_opts = SimpleNamespace(x=["remove_clinic_data=true"])
    command.upgrade(config, "head")
    with engine.connect() as connection:
        verify(connection, before)
        assert connection.execute(sa.text("PRAGMA foreign_key_check")).all() == []
    assert raw.read_bytes() == b"immutable ECG test bytes"
    engine.dispose()


def test_postgres_populated_cycle_scope_removal(postgres_engine, monkeypatch):
    spec = spec_from_file_location("scope_revision", ROOT / "alembic/versions/0008_monitoring_scope.py")
    revision = module_from_spec(spec)
    spec.loader.exec_module(revision)
    from tests.test_migrations import historical_metadata
    schema = "scope_" + uuid4().hex
    with postgres_engine.connect() as connection, connection.begin() as transaction:
        connection.execute(sa.text(f'CREATE SCHEMA "{schema}"'))
        connection.execute(sa.text(f'SET LOCAL search_path TO "{schema}"'))
        historical_metadata().create_all(connection)
        # Session joins this external transaction; rollback removes all test data.
        populate(connection)
        before = evidence(connection)
        with Operations.context(MigrationContext.configure(connection)):
            monkeypatch.setattr(revision.context, "get_x_argument", lambda **_: {})
            with pytest.raises(RuntimeError, match="Back up first"):
                revision.upgrade()
            assert evidence(connection) == before
            monkeypatch.setattr(revision.context, "get_x_argument", lambda **_: {"remove_clinic_data": "true"})
            revision.upgrade()
        verify(connection, before)
        transaction.rollback()
