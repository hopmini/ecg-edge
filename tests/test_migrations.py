"""Migrations must support fresh installs and existing, unversioned thesis databases."""

from datetime import datetime
from pathlib import Path
from uuid import uuid4
import importlib.util
from io import StringIO
import pytest

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
import sqlalchemy as sa
from functools import lru_cache
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]


@lru_cache(maxsize=1)
def historical_metadata():
    """Build pre-removal schema from immutable migrations, independent of current models."""
    with TemporaryDirectory(prefix="ecg-schema-") as folder:
        uri = f"sqlite:///{folder}/history.db"
        command.upgrade(migration_config(uri), "0007_ai_governance")
        engine = create_engine(uri)
        reflected = sa.MetaData()
        reflected.reflect(engine)
        from application.database import Base
        from application.models.base import JSONVariant
        metadata = sa.MetaData()
        for table in Base.metadata.tables.values():
            table.to_metadata(metadata)
        for name in ("medical_services", "appointments", "clinical_encounters", "prescriptions"):
            table = reflected.tables[name].to_metadata(metadata)
            for column in table.c:
                column.type = (JSONVariant if isinstance(column.type, sa.JSON) else
                               sa.DateTime(timezone=True) if isinstance(column.type, sa.DateTime) else
                               column.type.as_generic())
            for index in table.indexes:
                predicate = index.dialect_options["sqlite"].get("where")
                if predicate is not None:
                    index.dialect_options["postgresql"]["where"] = predicate
        next(fk for fk in metadata.tables["appointments"].foreign_key_constraints
             if fk.column_keys == ["origin_encounter_id"]).use_alter = True
        engine.dispose()
        return metadata


def legacy_metadata():
    spec = importlib.util.spec_from_file_location("legacy", ROOT / "alembic/versions/0001_legacy.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.legacy_metadata()


@pytest.mark.parametrize("mismatch", ["type", "length", "unbounded", "nullable", "unique", "pk", "fk", "fk_target"])
def test_adoption_rejects_semantic_mismatch_before_creating_tables(tmp_path, mismatch):
    uri = f"sqlite:///{tmp_path / 'mismatch.db'}"
    engine = create_engine(uri)
    metadata = legacy_metadata()
    users = metadata.tables["users"]
    if mismatch == "type":
        users.c.full_name.type = sa.Integer()
    elif mismatch == "length":
        users.c.full_name.type = sa.String(12)
    elif mismatch == "unbounded":
        users.c.full_name.type = sa.String()
    elif mismatch == "nullable":
        users.c.full_name.nullable = True
    elif mismatch == "unique":
        users.indexes.remove(next(index for index in users.indexes if index.unique))
    elif mismatch == "pk":
        users.constraints.remove(users.primary_key)
        users.c.id.primary_key = False
        users.append_constraint(sa.PrimaryKeyConstraint())
    else:
        grants = metadata.tables["patient_access"]
        fk = next(item for item in grants.foreign_key_constraints if item.column_keys == ["patient_id"])
        grants.constraints.remove(fk)
        if mismatch == "fk_target":
            grants.append_constraint(sa.ForeignKeyConstraint(["patient_id"], ["users.id"]))
    # Deliberately partial DB: rejection must precede creation of missing tables.
    users.create(engine)
    if mismatch.startswith("fk"):
        metadata.tables["patients"].create(engine)
        metadata.tables["patient_access"].create(engine)
    before = set(inspect(engine).get_table_names())
    with pytest.raises(RuntimeError, match="incompatible legacy table"):
        command.upgrade(migration_config(uri), "0001_legacy")
    assert set(inspect(engine).get_table_names()) - {"alembic_version"} == before
    engine.dispose()


def migration_config(uri):
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "alembic"))
    config.set_main_option("sqlalchemy.url", uri)
    return config


def test_legacy_baseline_fresh_and_unversioned_adoption(tmp_path):
    uri = f"sqlite:///{tmp_path / 'legacy.db'}"
    config = migration_config(uri)
    command.upgrade(config, "0001_legacy")
    engine = create_engine(uri)
    assert len(set(inspect(engine).get_table_names()) - {"alembic_version"}) == 10

    user_id = str(uuid4())
    with engine.begin() as connection:
        connection.execute(text("PRAGMA foreign_keys=ON"))
        connection.execute(text("""
            INSERT INTO users
                (id, username, full_name, password_hash, role, is_active, created_at, updated_at, deleted)
            VALUES (:id, 'legacy-user', 'Legacy user', 'not-a-real-password', 'wearer', 1,
                    CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, 0)
        """), {"id": user_id})
        connection.execute(text("DROP TABLE alembic_version"))

    command.upgrade(config, "0001_legacy")
    with engine.connect() as connection:
        assert connection.execute(text("SELECT username FROM users WHERE id=:id"), {"id": user_id}).scalar_one() == "legacy-user"
        assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0001_legacy"
    engine.dispose()


def test_migration_refuses_incompatible_unversioned_table(tmp_path):
    uri = f"sqlite:///{tmp_path / 'incompatible.db'}"
    engine = create_engine(uri)
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE users (id VARCHAR(36) PRIMARY KEY)"))
    with pytest.raises(RuntimeError, match="incompatible legacy table"):
        command.upgrade(migration_config(uri), "0001_legacy")
    assert inspect(engine).get_columns("users")[0]["name"] == "id"
    engine.dispose()


def test_identity_upgrade_preserves_existing_rows(tmp_path):
    uri = f"sqlite:///{tmp_path / 'identity.db'}"
    config = migration_config(uri)
    command.upgrade(config, "0001_legacy")
    engine = create_engine(uri)
    user_id = str(uuid4())
    with engine.begin() as connection:
        connection.execute(text("PRAGMA foreign_keys=ON"))
        connection.execute(text("""
            INSERT INTO users
                (id, username, full_name, password_hash, role, is_active, created_at, updated_at, deleted)
            VALUES (:id, 'existing', 'Existing user', 'test-only-hash', 'monitor', 1,
                    CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, 0)
        """), {"id": user_id})
        metadata = legacy_metadata()
        ids = {}
        for name in ("patients", "patient_access", "wearable_devices", "ecg_alerts"):
            table = metadata.tables[name]
            values = {}
            for column in table.columns:
                if column.nullable:
                    continue
                if isinstance(column.type, sa.DateTime):
                    values[column.name] = datetime(2026, 1, 1)
                elif isinstance(column.type, (sa.Integer, sa.Float)):
                    values[column.name] = 1
                elif isinstance(column.type, sa.Boolean):
                    values[column.name] = False
                else:
                    values[column.name] = "preserved"
            ids[name] = str(uuid4())
            values["id"] = ids[name]
            if "patient_id" in table.c:
                values["patient_id"] = ids["patients"]
            if "user_id" in table.c:
                values["user_id"] = user_id
            connection.execute(table.insert().values(**values))
    command.upgrade(config, "0002_identity")
    with engine.connect() as connection:
        connection.execute(text("PRAGMA foreign_keys=ON"))
        assert connection.execute(text("SELECT token_version FROM users WHERE id=:id"), {"id": user_id}).scalar_one() == 0
        for name, row_id in ids.items():
            row = connection.execute(text(f"SELECT * FROM {name} WHERE id=:id"), {"id": row_id}).mappings().one()
            assert row["created_at"].startswith("2026-01-01")
            if name == "patients":
                assert row["full_name"] == "preserved"
            else:
                assert row["patient_id"] == ids["patients"]
            if name == "patient_access":
                assert row["user_id"] == user_id and row["access_level"] == "preserved"
        assert connection.execute(text("PRAGMA foreign_key_check")).all() == []
    patient_columns = {column["name"] for column in inspect(engine).get_columns("patients")}
    assert {"user_id", "assigned_doctor_id"} <= patient_columns
    foreign_keys = inspect(engine).get_foreign_keys("patients")
    assert {tuple(fk["constrained_columns"]) for fk in foreign_keys} >= {("user_id",), ("assigned_doctor_id",)}
    constraints = inspect(engine).get_unique_constraints("patient_access")
    assert any(set(item["column_names"]) == {"user_id", "patient_id"} for item in constraints)
    engine.dispose()


def test_head_schema_matches_models(tmp_path):
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext
    from application.database import Base
    import application.models  # noqa: F401

    uri = f"sqlite:///{tmp_path / 'head.db'}"
    command.upgrade(migration_config(uri), "head")
    engine = create_engine(uri)
    with engine.connect() as connection:
        assert compare_metadata(MigrationContext.configure(connection), Base.metadata) == []
    engine.dispose()


def test_care_upgrade_keeps_legacy_device_ownership_without_inventing_history(tmp_path):
    uri = f"sqlite:///{tmp_path / 'care-upgrade.db'}"
    command.upgrade(migration_config(uri), "0002_identity")
    engine = create_engine(uri)
    metadata = legacy_metadata()
    now = datetime(2026, 1, 1)
    shared = dict(created_at=now, updated_at=now, deleted=False)
    patient_id, assigned_id, free_id = [str(uuid4()) for _ in range(3)]
    with engine.begin() as connection:
        connection.execute(metadata.tables["patients"].insert().values(
            id=patient_id, patient_code="LEGACY", full_name="Legacy patient",
            bpm_low_threshold=50, bpm_high_threshold=120, **shared))
        for device_id, owner in ((assigned_id, patient_id), (free_id, None)):
            connection.execute(metadata.tables["wearable_devices"].insert().values(
                id=device_id, device_code=device_id, name="Legacy device", sensor_type="ECG",
                sample_rate_hz=360, patient_id=owner, battery_level=90, sqi_score=1,
                status="offline", **shared))
    command.upgrade(migration_config(uri), "0007_ai_governance")
    with engine.connect() as connection:
        rows = {row.id: row for row in connection.execute(text("SELECT * FROM wearable_devices"))}
        assert rows[assigned_id].patient_id == patient_id
        assert rows[assigned_id].inventory_status == "assigned"
        assert rows[free_id].inventory_status == "available"
        assert rows[assigned_id].status == "offline"
        assert rows[assigned_id].created_at.startswith("2026-01-01")
        assert connection.execute(text("SELECT COUNT(*) FROM device_assignments")).scalar_one() == 0
        assert connection.execute(text("SELECT COUNT(*) FROM monitoring_sessions")).scalar_one() == 0
        assert connection.execute(text("PRAGMA foreign_key_check")).all() == []
    with pytest.raises(sa.exc.IntegrityError), engine.begin() as connection:
        connection.execute(text("UPDATE wearable_devices SET inventory_status='invalid'"))
    engine.dispose()


def test_storage_upgrade_preserves_legacy_alert_metric_and_notification(tmp_path):
    uri = f"sqlite:///{tmp_path / 'storage-upgrade.db'}"
    command.upgrade(migration_config(uri), "0003_care")
    engine = create_engine(uri)
    metadata = legacy_metadata()
    row_ids = {}
    with engine.begin() as connection:
        connection.execute(text("PRAGMA foreign_keys=ON"))
        for name in ("ecg_alerts", "edge_metrics", "alert_notifications"):
            table = metadata.tables[name]
            values = {}
            for column in table.columns:
                if column.nullable:
                    continue
                if isinstance(column.type, sa.DateTime):
                    value = datetime(2026, 1, 1)
                elif isinstance(column.type, sa.Boolean):
                    value = False
                elif isinstance(column.type, (sa.Integer, sa.Float)):
                    value = 1
                else:
                    value = "preserved"
                values[column.name] = value
            row_ids[name] = str(uuid4())
            values["id"] = row_ids[name]
            if "alert_id" in table.c:
                values["alert_id"] = row_ids["ecg_alerts"]
            if name == "ecg_alerts":
                values["waveform_json"] = [0.1, -0.2, 0.3]
            connection.execute(table.insert().values(**values))
    command.upgrade(migration_config(uri), "0007_ai_governance")
    with engine.connect() as connection:
        connection.execute(text("PRAGMA foreign_keys=ON"))
        for name, row_id in row_ids.items():
            row = connection.execute(text(f"SELECT * FROM {name} WHERE id=:id"), {"id": row_id}).mappings().one()
            assert row["created_at"].startswith("2026-01-01")
            if name != "alert_notifications":
                assert row["session_id"] is None and row["ingest_event_id"] is None
                assert row["sampled_at"] is None and row["received_at"] is None
            else:
                assert row["alert_id"] == row_ids["ecg_alerts"]
                assert row["attempts"] == 0 and row["stage"] == "initial"
                assert row["sent_at"].startswith("2026-01-01")
            if name == "ecg_alerts":
                assert row["origin"] == "legacy" and row["occurred_at"] is None
        assert connection.execute(text("SELECT waveform_json FROM ecg_alerts")).scalar_one() == "[0.1, -0.2, 0.3]"
        assert connection.execute(text("SELECT COUNT(*) FROM ecg_ingest_events")).scalar_one() == 0
        assert connection.execute(text("SELECT COUNT(*) FROM ecg_segments")).scalar_one() == 0
        assert connection.execute(text("PRAGMA foreign_key_check")).all() == []
    engine.dispose()


def incompatible_storage_metadata(mismatch):
    from application.database import Base
    import application.models  # noqa: F401
    metadata = sa.MetaData()
    for table in historical_metadata().sorted_tables:
        table.to_metadata(metadata)
    if mismatch == "check":
        constraint = next(c for c in metadata.tables["ecg_segments"].constraints if c.name == "ck_segment_count")
        constraint.sqltext = text("sample_count >= -1 AND sample_count <= 10800")
    elif mismatch in ("unique", "partial"):
        table = metadata.tables["ecg_ingest_events"]
        constraint = next(c for c in table.constraints if c.name == "uq_ingest_node_event")
        table.constraints.remove(constraint)
        if mismatch == "partial":
            sa.Index("uq_ingest_node_event", table.c.edge_node_id, table.c.event_id, unique=True,
                sqlite_where=text("sequence > 0"), postgresql_where=text("sequence > 0"))
    elif mismatch == "attribution":
        table = metadata.tables["ecg_alerts"]
        constraint = next(c for c in table.constraints if isinstance(c, sa.UniqueConstraint) and list(c.columns.keys()) == ["ingest_event_id"])
        table.constraints.remove(constraint)
        sa.Index("uq_ecg_alerts_ingest_partial", table.c.ingest_event_id, unique=True,
            sqlite_where=text("session_id IS NULL"), postgresql_where=text("session_id IS NULL"))
    elif mismatch.startswith("fk_"):
        _, option, action = mismatch.split("_", 2)
        constraint = next(c for c in metadata.tables["ecg_alerts"].foreign_key_constraints if list(c.columns.keys()) == ["session_id"])
        setattr(constraint, option, action.replace("_", " "))
    return metadata


@pytest.mark.parametrize("mismatch", ["check", "unique", "partial", "attribution", "fk_ondelete_CASCADE", "fk_ondelete_SET_NULL", "fk_onupdate_CASCADE", "fk_onupdate_SET_NULL"])
def test_storage_adoption_rejects_weakened_invariants_before_writes(tmp_path, mismatch):
    uri = f"sqlite:///{tmp_path / 'storage-mismatch.db'}"
    engine = create_engine(uri)
    incompatible_storage_metadata(mismatch).create_all(engine)
    command.upgrade(migration_config(uri), "0003_care")
    with engine.connect() as connection:
        before = connection.execute(text("SELECT type,name,sql FROM sqlite_master ORDER BY type,name")).all()
    with pytest.raises(RuntimeError, match="(Incompatible|Missing).*ECG"):
        command.upgrade(migration_config(uri), "0007_ai_governance")
    with engine.connect() as connection:
        assert connection.execute(text("SELECT type,name,sql FROM sqlite_master ORDER BY type,name")).all() == before
        assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0003_care"
    engine.dispose()


@pytest.mark.parametrize("option", ["ondelete", "onupdate"])
def test_storage_adoption_accepts_explicit_no_action_fk(tmp_path, option):
    uri = f"sqlite:///{tmp_path / 'storage-no-action.db'}"
    engine = create_engine(uri)
    incompatible_storage_metadata(f"fk_{option}_NO_ACTION").create_all(engine)
    command.upgrade(migration_config(uri), "0007_ai_governance")
    with engine.connect() as connection:
        assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0007_ai_governance"
    engine.dispose()


def test_adopts_existing_orm_schema_with_identity_columns(tmp_path):
    from application.database import Base
    import application.models  # noqa: F401

    uri = f"sqlite:///{tmp_path / 'orm.db'}"
    engine = create_engine(uri)
    Base.metadata.create_all(engine)
    command.upgrade(migration_config(uri), "head")
    with engine.connect() as connection:
        assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0008_monitoring_scope"
    engine.dispose()


def incompatible_care_metadata(mismatch):
    """Clone current create_all schema, then retain names while weakening one invariant."""
    from application.database import Base
    import application.models  # noqa: F401
    metadata = sa.MetaData()
    for table in historical_metadata().sorted_tables:
        table.to_metadata(metadata)
    if mismatch == "predicate":
        table = metadata.tables["appointments"]
        for index in table.indexes:
            if index.name.startswith("uq_appointment_"):
                for dialect in ("sqlite", "postgresql"):
                    index.dialect_options[dialect]["where"] = text("status = 'confirmed'")
    else:
        table = metadata.tables["medical_services" if mismatch == "price" else "wearable_devices"]
        name = "ck_service_price" if mismatch == "price" else "ck_device_inventory_status"
        constraint = next(c for c in table.constraints if isinstance(c, sa.CheckConstraint) and c.name == name)
        constraint.sqltext = text("price_vnd >= -100" if mismatch == "price" else "inventory_status IN ('available','assigned','maintenance','retired','invalid')")
    return metadata


@pytest.mark.parametrize("mismatch", ["price", "predicate", "inventory"])
def test_care_adoption_rejects_weakened_named_invariants_without_changes(tmp_path, mismatch):
    uri = f"sqlite:///{tmp_path / 'care-mismatch.db'}"
    engine = create_engine(uri)
    incompatible_care_metadata(mismatch).create_all(engine)
    command.upgrade(migration_config(uri), "0002_identity")
    with engine.connect() as connection:
        before = connection.execute(text("SELECT type,name,sql FROM sqlite_master ORDER BY type,name")).all()
    with pytest.raises(RuntimeError, match="Incompatible.*(care|inventory)"):
        command.upgrade(migration_config(uri), "0007_ai_governance")
    with engine.connect() as connection:
        assert connection.execute(text("SELECT type,name,sql FROM sqlite_master ORDER BY type,name")).all() == before
        assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0002_identity"
    engine.dispose()


def test_adopts_unique_constraints_equivalent_to_unique_indexes(tmp_path):
    uri = f"sqlite:///{tmp_path / 'constraints.db'}"
    engine = create_engine(uri)
    metadata = legacy_metadata()
    for table in metadata.tables.values():
        for index in list(table.indexes):
            if index.unique:
                table.indexes.remove(index)
                table.append_constraint(sa.UniqueConstraint(*index.columns.keys()))
    metadata.create_all(engine)
    command.upgrade(migration_config(uri), "0001_legacy")
    engine.dispose()


def triage_revision():
    spec = importlib.util.spec_from_file_location("triage_revision", ROOT / "alembic/versions/0005_triage.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_triage_upgrade_preserves_populated_ingest_graph_and_notification(tmp_path):
    uri = f"sqlite:///{tmp_path / 'triage-history.db'}"
    command.upgrade(migration_config(uri), "0004_ecg_storage")
    engine = create_engine(uri)
    metadata = sa.MetaData()
    metadata.reflect(engine)
    names = {"users", "patients", "edge_nodes", "wearable_devices", "device_assignments",
        "monitoring_sessions", "ecg_ingest_events", "ecg_segments", "ecg_alerts", "alert_notifications"}
    ids, before = {}, {}
    with engine.begin() as connection:
        connection.execute(text("PRAGMA foreign_keys=ON"))
        for table in metadata.sorted_tables:
            if table.name not in names:
                continue
            values = {}
            for column in table.c:
                target = next(iter(column.foreign_keys)).column.table.name if column.foreign_keys else None
                if target in ids:
                    values[column.name] = ids[target]
                elif not column.nullable:
                    if isinstance(column.type, sa.DateTime):
                        value = datetime(2026, 1, 1)
                    elif isinstance(column.type, sa.Boolean):
                        value = False
                    elif isinstance(column.type, (sa.Integer, sa.Float)):
                        value = 1
                    elif isinstance(column.type, sa.JSON):
                        value = {}
                    else:
                        value = "preserved"
                    values[column.name] = value
            ids[table.name] = values["id"] = str(uuid4())
            special = {"role": "monitor", "source": "synthetic", "inventory_status": "assigned",
                "sample_rate_hz": 360, "unit": "mV", "stream_kind": "alert", "kind": "window", "state": "ready"}
            values.update({key: value for key, value in special.items() if key in table.c})
            if "status" in table.c:
                values["status"] = {"monitoring_sessions": "active", "ecg_alerts": "new", "alert_notifications": "sent"}.get(table.name, "offline")
            connection.execute(table.insert().values(**values))
            before[table.name] = connection.execute(table.select()).mappings().one()
    command.upgrade(migration_config(uri), "0007_ai_governance")
    with engine.connect() as connection:
        connection.execute(text("PRAGMA foreign_keys=ON"))
        for name, original in before.items():
            # Original frozen columns keep every value, including all historical FKs.
            assert connection.execute(metadata.tables[name].select()).mappings().one() == original
        assert connection.execute(text("PRAGMA foreign_key_check")).all() == []
        assert connection.execute(text("SELECT ingest_event_id,segment_id FROM ecg_alerts")).one() == (ids["ecg_ingest_events"], ids["ecg_segments"])
        with pytest.raises(sa.exc.IntegrityError):
            connection.execute(text("DELETE FROM ecg_alerts"))
    engine.dispose()


def incompatible_triage_metadata(mismatch):
    from application.database import Base
    import application.models  # noqa: F401
    metadata = sa.MetaData()
    for table in historical_metadata().sorted_tables:
        table.to_metadata(metadata)
    symptoms = metadata.tables["symptom_logs"]
    alerts = metadata.tables["ecg_alerts"]
    notifications = metadata.tables["alert_notifications"]
    if mismatch == "severity":
        next(c for c in symptoms.constraints if c.name == "ck_symptom_severity").sqltext = text("severity BETWEEN 0 AND 10")
    elif mismatch == "origin":
        next(c for c in alerts.constraints if c.name == "ck_alert_origin").sqltext = text("origin IN ('legacy','ai','rule','symptom','sos','device','invalid')")
    elif mismatch == "attempts":
        next(c for c in notifications.constraints if c.name == "ck_notification_attempts").sqltext = text("attempts >= -1")
    elif mismatch in ("partial", "unique"):
        constraint = next(c for c in notifications.constraints if isinstance(c, sa.UniqueConstraint) and list(c.columns.keys()) == ["delivery_key"])
        notifications.constraints.remove(constraint)
        if mismatch == "partial":
            sa.Index("uq_delivery_partial", notifications.c.delivery_key, unique=True,
                sqlite_where=text("attempts > 0"), postgresql_where=text("attempts > 0"))
    elif mismatch == "index":
        index = next(i for i in notifications.indexes if i.name == "ix_alert_notifications_next_retry_at")
        for dialect in ("sqlite", "postgresql"):
            index.dialect_options[dialect]["where"] = text("attempts > 0")
    elif mismatch == "nullable":
        notifications.c.sent_at.nullable = False
    elif mismatch == "type":
        alerts.c.origin.type = sa.String(8)
    elif mismatch == "partial_columns":
        alerts._columns.remove(alerts.c.resolution_reason)
    elif mismatch and mismatch.startswith("fk_"):
        _, table_name, option, action = mismatch.split("_", 3)
        table, field = (symptoms, "alert_id") if table_name == "symptom" else (notifications, "recipient_user_id")
        constraint = next(c for c in table.foreign_key_constraints if list(c.columns.keys()) == [field])
        setattr(constraint, option, action.replace("_", " "))
    return metadata


@pytest.mark.parametrize("mismatch", ["severity", "origin", "attempts", "partial", "unique", "index", "nullable", "type", "partial_columns", "fk_symptom_ondelete_CASCADE", "fk_notification_onupdate_SET_NULL"])
def test_triage_adoption_rejects_weakened_invariants_before_writes(tmp_path, mismatch):
    uri = f"sqlite:///{tmp_path / 'triage-mismatch.db'}"
    engine = create_engine(uri)
    incompatible_triage_metadata(mismatch).create_all(engine)
    command.stamp(migration_config(uri), "0004_ecg_storage")
    with engine.connect() as connection:
        before = connection.execute(text("SELECT type,name,sql FROM sqlite_master ORDER BY type,name")).all()
    with pytest.raises(RuntimeError, match="(Incompatible|Missing|Partial).*triage"):
        command.upgrade(migration_config(uri), "0007_ai_governance")
    with engine.connect() as connection:
        assert connection.execute(text("SELECT type,name,sql FROM sqlite_master ORDER BY type,name")).all() == before
        assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0004_ecg_storage"
    engine.dispose()


@pytest.mark.parametrize("mismatch", [None, "fk_symptom_ondelete_NO_ACTION", "fk_notification_onupdate_NO_ACTION"])
def test_triage_adoption_preserves_compatible_schema(tmp_path, mismatch):
    uri = f"sqlite:///{tmp_path / 'triage-adopt.db'}"
    engine = create_engine(uri)
    incompatible_triage_metadata(mismatch).create_all(engine)
    command.stamp(migration_config(uri), "0004_ecg_storage")
    with engine.connect() as connection:
        before = connection.execute(text("SELECT type,name,sql FROM sqlite_master ORDER BY type,name")).all()
    command.upgrade(migration_config(uri), "0007_ai_governance")
    with engine.connect() as connection:
        assert connection.execute(text("SELECT type,name,sql FROM sqlite_master ORDER BY type,name")).all() == before
    engine.dispose()


@pytest.mark.parametrize("mismatch", ["severity", "origin", "partial_columns"])
def test_unversioned_triage_adoption_preflight_refuses_invalid_schema(tmp_path, mismatch):
    uri = f"sqlite:///{tmp_path / 'triage-unversioned.db'}"
    engine = create_engine(uri)
    metadata = incompatible_triage_metadata(mismatch)
    metadata.create_all(engine)
    # A missing unrelated legacy table must not be silently created before rejection.
    metadata.tables["ai_models"].drop(engine)
    with engine.connect() as connection:
        before = connection.execute(text("SELECT type,name,sql FROM sqlite_master WHERE tbl_name != 'alembic_version' ORDER BY type,name")).all()
    with pytest.raises(RuntimeError, match="(Incompatible|Partial).*triage"):
        command.upgrade(migration_config(uri), "0007_ai_governance")
    with engine.connect() as connection:
        assert connection.execute(text("SELECT type,name,sql FROM sqlite_master WHERE tbl_name != 'alembic_version' ORDER BY type,name")).all() == before
    engine.dispose()


def clinical_revision():
    spec = importlib.util.spec_from_file_location("clinical_revision", ROOT / "alembic/versions/0006_clinical.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def incompatible_clinical_metadata(mismatch):
    from application.database import Base
    import application.models  # noqa: F401
    metadata = sa.MetaData()
    for table in historical_metadata().sorted_tables:
        table.to_metadata(metadata)
    encounters, prescriptions, appointments = (metadata.tables[name] for name in ("clinical_encounters", "prescriptions", "appointments"))
    if mismatch == "version":
        next(c for c in encounters.constraints if c.name == "ck_encounter_version").sqltext = text("version >= 0")
    elif mismatch == "status":
        next(c for c in prescriptions.constraints if c.name == "ck_prescription_status").sqltext = text("status IN ('draft','issued','cancelled','invalid')")
    elif mismatch in ("predicate", "full_index"):
        index = next(i for i in prescriptions.indexes if i.name == "uq_prescription_current")
        for dialect in ("sqlite", "postgresql"):
            index.dialect_options[dialect]["where"] = text("status = 'issued' AND deleted = false") if mismatch == "predicate" else None
    elif mismatch in ("root_unique", "parent_unique", "encounter_unique", "followup_unique", "partial_columns"):
        table, name = {
            "root_unique": (prescriptions, "uq_prescription_root_revision"),
            "parent_unique": (prescriptions, "uq_prescription_parent"),
            "encounter_unique": (encounters, "uq_encounter_appointment"),
            "followup_unique": (appointments, "uq_appointment_followup"),
            "partial_columns": (appointments, "uq_appointment_followup"),
        }[mismatch]
        table.constraints.remove(next(c for c in table.constraints if c.name == name))
        if mismatch == "partial_columns":
            appointments._columns.remove(appointments.c.follow_up_operation_id)
    elif mismatch == "partial_followup_index":
        index = next(i for i in appointments.indexes if i.name == "ix_appointments_origin_encounter_id")
        for dialect in ("sqlite", "postgresql"):
            index.dialect_options[dialect]["where"] = text("status = 'pending'")
    elif mismatch and mismatch.startswith("fk_"):
        _, owner, option, action = mismatch.split("_", 3)
        table, field = (appointments, "origin_encounter_id") if owner == "followup" else (prescriptions, "root_id")
        constraint = next(c for c in table.foreign_key_constraints if list(c.columns.keys()) == [field])
        setattr(constraint, option, action.replace("_", " "))
    return metadata


@pytest.mark.parametrize("mismatch", ["version", "status", "predicate", "full_index", "root_unique", "parent_unique", "encounter_unique", "followup_unique", "partial_columns", "partial_followup_index", "fk_followup_ondelete_CASCADE", "fk_root_onupdate_SET_NULL"])
def test_clinical_adoption_rejects_weakened_invariants_before_writes(tmp_path, mismatch):
    uri = f"sqlite:///{tmp_path / 'clinical-mismatch.db'}"
    engine = create_engine(uri)
    incompatible_clinical_metadata(mismatch).create_all(engine)
    command.stamp(migration_config(uri), "0005_triage")
    with engine.connect() as connection:
        before = connection.execute(text("SELECT type,name,sql FROM sqlite_master ORDER BY type,name")).all()
    with pytest.raises(RuntimeError, match="(Incompatible|Missing|Partial).*clinical"):
        command.upgrade(migration_config(uri), "0007_ai_governance")
    with engine.connect() as connection:
        assert connection.execute(text("SELECT type,name,sql FROM sqlite_master ORDER BY type,name")).all() == before
        assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0005_triage"
    engine.dispose()


@pytest.mark.parametrize("mismatch", [None, "fk_followup_ondelete_NO_ACTION", "fk_root_onupdate_NO_ACTION"])
def test_clinical_adoption_preserves_compatible_schema(tmp_path, mismatch):
    uri = f"sqlite:///{tmp_path / 'clinical-adopt.db'}"
    engine = create_engine(uri)
    incompatible_clinical_metadata(mismatch).create_all(engine)
    command.stamp(migration_config(uri), "0005_triage")
    with engine.connect() as connection:
        before = connection.execute(text("SELECT type,name,sql FROM sqlite_master ORDER BY type,name")).all()
    command.upgrade(migration_config(uri), "0007_ai_governance")
    with engine.connect() as connection:
        assert connection.execute(text("SELECT type,name,sql FROM sqlite_master ORDER BY type,name")).all() == before
    engine.dispose()


@pytest.mark.parametrize("mismatch", ["predicate", "version", "followup_unique"])
def test_unversioned_clinical_preflight_refuses_before_creating_missing_legacy_tables(tmp_path, mismatch):
    uri = f"sqlite:///{tmp_path / 'clinical-unversioned.db'}"
    engine = create_engine(uri)
    metadata = incompatible_clinical_metadata(mismatch)
    metadata.create_all(engine)
    metadata.tables["ai_models"].drop(engine)
    with engine.connect() as connection:
        before = connection.execute(text("SELECT type,name,sql FROM sqlite_master WHERE tbl_name != 'alembic_version' ORDER BY type,name")).all()
    with pytest.raises(RuntimeError, match="(Incompatible|Missing|Partial).*clinical"):
        command.upgrade(migration_config(uri), "0007_ai_governance")
    with engine.connect() as connection:
        assert connection.execute(text("SELECT type,name,sql FROM sqlite_master WHERE tbl_name != 'alembic_version' ORDER BY type,name")).all() == before
    engine.dispose()


@pytest.mark.parametrize("followup_column", ["origin_encounter_id", "follow_up_operation_id"])
def test_unversioned_followup_only_preflight_refuses_before_schema_writes(tmp_path, followup_column):
    uri = f"sqlite:///{tmp_path / 'followup-only-unversioned.db'}"
    command.upgrade(migration_config(uri), "0005_triage")
    engine = create_engine(uri)
    with engine.begin() as connection:
        connection.execute(text("DROP TABLE alembic_version"))
        connection.execute(text("DROP TABLE ai_models"))
        length = 36 if followup_column == "origin_encounter_id" else 64
        connection.execute(text(f"ALTER TABLE appointments ADD COLUMN {followup_column} VARCHAR({length})"))
        assert not {"clinical_encounters", "prescriptions"}.intersection(inspect(connection).get_table_names())
        before = connection.execute(text("SELECT type,name,sql FROM sqlite_master WHERE tbl_name != 'alembic_version' ORDER BY type,name")).all()
    with pytest.raises(RuntimeError, match="Partial clinical follow-up columns"):
        command.upgrade(migration_config(uri), "0007_ai_governance")
    with engine.connect() as connection:
        assert connection.execute(text("SELECT type,name,sql FROM sqlite_master WHERE tbl_name != 'alembic_version' ORDER BY type,name")).all() == before
    engine.dispose()


@pytest.mark.parametrize("has_clinical_history", [False, True])
def test_clinical_upgrade_preserves_populated_appointment_and_slot_constraints(tmp_path, has_clinical_history):
    uri = f"sqlite:///{tmp_path / 'clinical-history.db'}"
    command.upgrade(migration_config(uri), "0005_triage")
    engine = create_engine(uri)
    metadata = sa.MetaData()
    metadata.reflect(engine)
    ids, before = {}, {}
    with engine.begin() as connection:
        connection.execute(text("PRAGMA foreign_keys=ON"))
        for name in ("users", "patients", "medical_services", "appointments"):
            table, values = metadata.tables[name], {}
            for column in table.c:
                target = next(iter(column.foreign_keys)).column.table.name if column.foreign_keys else None
                if target in ids:
                    values[column.name] = ids[target]
                elif not column.nullable:
                    if isinstance(column.type, sa.DateTime):
                        value = datetime(2026, 1, 1)
                    elif isinstance(column.type, sa.Boolean):
                        value = False
                    elif isinstance(column.type, (sa.Integer, sa.Float)):
                        value = 1
                    elif isinstance(column.type, sa.JSON):
                        value = {"legacy": "giữ nguyên"}
                    else:
                        value = "preserved"
                    values[column.name] = value
            ids[name] = values["id"] = str(uuid4())
            for field, value in {"role": "monitor", "category": "examination", "duration_minutes": 30, "status": "completed"}.items():
                if field in table.c:
                    values[field] = value
            connection.execute(table.insert().values(**values))
            before[name] = connection.execute(table.select()).mappings().one()
    if has_clinical_history:
        # A compatible partial rollout may already have clinical children of the
        # appointment being rebuilt. Keep their content and self-revision FK.
        revision = clinical_revision()
        clinical = revision.clinical_metadata()
        with engine.begin() as connection:
            connection.execute(text("PRAGMA foreign_keys=ON"))
            clinical.create_all(connection, tables=[clinical.tables[name] for name in revision.NEW_TABLES])
            now = datetime(2026, 1, 1)
            common = dict(created_at=now, updated_at=now, deleted=False)
            encounter_id, prescription_id = str(uuid4()), str(uuid4())
            encounter = clinical.tables["clinical_encounters"]
            connection.execute(encounter.insert().values(id=encounter_id, patient_id=ids["patients"], doctor_id=ids["users"],
                appointment_id=ids["appointments"], status="completed", conclusion="Kết luận gốc", version=1, amendments=[], **common))
            prescription = clinical.tables["prescriptions"]
            connection.execute(prescription.insert().values(id=prescription_id, encounter_id=encounter_id, patient_id=ids["patients"],
                doctor_id=ids["users"], appointment_id=ids["appointments"], root_id=prescription_id, revision=1, status="issued",
                diagnosis="Dữ liệu kiểm thử", medications=[], identity_snapshot={"source": "synthetic test"}, **common))
            for name in revision.NEW_TABLES:
                clinical.tables[name].to_metadata(metadata)
                before[name] = connection.execute(clinical.tables[name].select()).mappings().one()
    command.upgrade(migration_config(uri), "0007_ai_governance")
    with engine.begin() as connection:
        connection.execute(text("PRAGMA foreign_keys=ON"))
        for name, row in before.items():
            assert connection.execute(metadata.tables[name].select()).mappings().one() == row
        assert connection.execute(text("SELECT origin_encounter_id,follow_up_operation_id FROM appointments")).one() == (None, None)
        assert connection.execute(text("SELECT COUNT(*) FROM clinical_encounters")).scalar_one() == int(has_clinical_history)
        assert connection.execute(text("SELECT COUNT(*) FROM prescriptions")).scalar_one() == int(has_clinical_history)
        assert connection.execute(text("PRAGMA foreign_key_check")).all() == []
        duplicate = dict(before["appointments"], id=str(uuid4()))
        with pytest.raises(sa.exc.IntegrityError):
            connection.execute(metadata.tables["appointments"].insert().values(**duplicate))
    engine.dispose()


def test_offline_baseline_emits_sql_without_inspection():
    output = StringIO()
    config = migration_config("sqlite://")
    config.output_buffer = output
    command.upgrade(config, "0001_legacy", sql=True)
    assert "CREATE TABLE patients" in output.getvalue()
