"""AI governance upgrades preserve legacy evidence and reject weakened adoption."""
import importlib.util
from datetime import datetime, timezone
from uuid import uuid4

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.migration import MigrationContext
from alembic.operations import Operations

from tests.test_migrations import ROOT, legacy_metadata, migration_config
from tests.test_postgres_schema import postgres_engine  # noqa: F401


def revision():
    spec = importlib.util.spec_from_file_location("ai_revision", ROOT / "alembic/versions/0007_ai_governance.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def adoption_metadata(mismatch=None):
    from application.database import Base
    import application.models  # noqa: F401
    metadata = sa.MetaData()
    for table in Base.metadata.sorted_tables:
        table.to_metadata(metadata)
    jobs, models = metadata.tables["ai_analysis_jobs"], metadata.tables["ai_models"]
    if mismatch == "state":
        next(c for c in jobs.constraints if c.name == "ck_ai_analysis_job_state").sqltext = sa.text("state != 'invalid'")
    elif mismatch == "owner_nullable":
        jobs.c.owner_user_id.nullable = True
    elif mismatch == "fk":
        next(c for c in jobs.foreign_key_constraints if c.column_keys == ["owner_user_id"]).ondelete = "CASCADE"
    elif mismatch == "fk_target":
        jobs.constraints.remove(next(c for c in jobs.foreign_key_constraints if c.column_keys == ["owner_user_id"]))
        jobs.append_constraint(sa.ForeignKeyConstraint(["owner_user_id"], ["patients.id"]))
    elif mismatch == "partial_index":
        index = next(i for i in jobs.indexes if i.name == "ix_ai_analysis_jobs_owner_user_id")
        for dialect in ("sqlite", "postgresql"):
            index.dialect_options[dialect]["where"] = sa.text("state = 'completed'")
    elif mismatch == "missing_index":
        jobs.indexes.remove(next(i for i in jobs.indexes if i.name == "ix_ai_analysis_jobs_owner_user_id"))
    elif mismatch == "extra_unique":
        jobs.append_constraint(sa.UniqueConstraint("patient_id", name="unexpected_patient_unique"))
    elif mismatch == "provenance_type":
        models.c.provenance_json.type = sa.Text()
    elif mismatch == "provenance_nullable":
        models.c.provenance_json.nullable = False
    elif mismatch == "provenance_default":
        models.c.provenance_json.server_default = sa.DefaultClause(sa.text("'{}'"))
    return metadata


def sqlite_schema(connection):
    return connection.execute(sa.text("SELECT type,name,sql FROM sqlite_master WHERE tbl_name != 'alembic_version' ORDER BY type,name")).all()


def test_ai_upgrade_keeps_legacy_model_values_unverified(tmp_path):
    uri = f"sqlite:///{tmp_path / 'legacy-model.db'}"
    command.upgrade(migration_config(uri), "0006_clinical")
    engine = sa.create_engine(uri)
    legacy = legacy_metadata().tables["ai_models"]
    values = dict(id=str(uuid4()), version="legacy-test", name="Legacy", architecture="legacy", precision="INT8", dataset_name="legacy", file_path="legacy/unverified.onnx", file_size_kb=99, accuracy=.99, macro_f1=.8, weighted_f1=.9, avg_latency_ms=1, trained_samples=100, per_class_metrics_json={"N": {"recall": .9}}, confusion_matrix_json=[[1]], notes="giữ nguyên", is_active=False, created_at=datetime(2026, 1, 1), updated_at=datetime(2026, 1, 1), deleted=False)
    with engine.begin() as connection:
        connection.execute(legacy.insert().values(**values))
        before = connection.execute(legacy.select()).mappings().one()
    command.upgrade(migration_config(uri), "head")
    with engine.connect() as connection:
        assert connection.execute(legacy.select()).mappings().one() == before
        assert connection.execute(sa.text("SELECT provenance_json FROM ai_models")).scalar_one() is None
        assert connection.execute(sa.text("SELECT COUNT(*) FROM ai_analysis_jobs")).scalar_one() == 0
        assert connection.execute(sa.text("PRAGMA foreign_key_check")).all() == []
    engine.dispose()


MISMATCHES = ["state", "owner_nullable", "fk", "fk_target", "partial_index", "missing_index", "extra_unique", "provenance_type", "provenance_nullable", "provenance_default"]


@pytest.mark.parametrize("mismatch", [None, *MISMATCHES])
def test_ai_adoption_validates_schema_before_writes(tmp_path, mismatch, monkeypatch):
    engine = sa.create_engine(f"sqlite:///{tmp_path / 'adoption.db'}")
    adoption_metadata(mismatch).create_all(engine)
    module = revision()
    monkeypatch.setattr(module.context, "is_offline_mode", lambda: False)
    with engine.begin() as connection:
        before = sqlite_schema(connection)
        with Operations.context(MigrationContext.configure(connection)):
            if mismatch:
                with pytest.raises(RuntimeError, match="Incompatible AI governance"):
                    module.upgrade()
            else:
                module.upgrade()
        assert sqlite_schema(connection) == before
    engine.dispose()


@pytest.mark.parametrize("mismatch", ["state", "provenance_type", "provenance_nullable"])
def test_ai_unversioned_preflight_refuses_before_legacy_schema_writes(tmp_path, mismatch):
    uri = f"sqlite:///{tmp_path / 'unversioned.db'}"
    engine = sa.create_engine(uri)
    metadata = adoption_metadata(mismatch)
    metadata.create_all(engine)
    # The new-column-only case must trigger preflight even without a job table.
    if mismatch.startswith("provenance"):
        metadata.tables["ai_analysis_jobs"].drop(engine)
    metadata.tables["audit_logs"].drop(engine)
    with engine.connect() as connection:
        before = sqlite_schema(connection)
    with pytest.raises(RuntimeError, match="Incompatible AI governance"):
        command.upgrade(migration_config(uri), "head")
    with engine.connect() as connection:
        assert sqlite_schema(connection) == before
    engine.dispose()


def test_ai_adoption_preserves_populated_private_job(tmp_path):
    from application.models import AIAnalysisJob
    from application.models.model_user import User
    from sqlalchemy.orm import Session
    uri = f"sqlite:///{tmp_path / 'populated.db'}"
    engine = sa.create_engine(uri)
    adoption_metadata().create_all(engine)
    with Session(engine) as db:
        user = User(username="job-owner", full_name="Synthetic owner", password_hash="test-only", role="monitor")
        db.add(user); db.flush()
        job = AIAnalysisJob(owner_user_id=user.id, state="completed", input_json={"path": "private/input.json", "sha256": "test-only", "source": "synthetic"}, result_json={"backend": "heuristic_fallback"}, started_at=datetime(2026, 1, 1, tzinfo=timezone.utc), completed_at=datetime(2026, 1, 1, tzinfo=timezone.utc))
        db.add(job); db.commit()
        before = db.get(AIAnalysisJob, job.id).to_dict()
    command.upgrade(migration_config(uri), "head")
    with Session(engine) as db:
        assert db.get(AIAnalysisJob, before["id"]).to_dict() == before
    engine.dispose()


@pytest.mark.parametrize("extension", ["provenance", "jobs"])
def test_ai_compatible_partial_rollout_completes_without_replacing_existing_data(tmp_path, extension):
    from application.models import AIAnalysisJob, AIModel
    from application.models.model_user import User
    from sqlalchemy.orm import Session
    uri = f"sqlite:///{tmp_path / 'partial.db'}"
    engine = sa.create_engine(uri)
    metadata = adoption_metadata()
    if extension == "provenance":
        metadata.remove(metadata.tables["ai_analysis_jobs"])
    else:
        metadata.tables["ai_models"]._columns.remove(metadata.tables["ai_models"].c.provenance_json)
    metadata.create_all(engine)
    command.stamp(migration_config(uri), "0006_clinical")
    with Session(engine) as db:
        if extension == "provenance":
            row = AIModel(version="partial-test", name="Synthetic legacy", provenance_json={"status": "legacy_unverified"})
        else:
            user = User(username="partial-owner", full_name="Synthetic owner", password_hash="test-only", role="monitor")
            db.add(user); db.flush()
            row = AIAnalysisJob(owner_user_id=user.id, state="queued", input_json={"source": "synthetic", "sha256": "test-only"})
        db.add(row); db.commit()
        model, before = type(row), row.to_dict()
    command.upgrade(migration_config(uri), "head")
    with Session(engine) as db:
        assert db.get(model, before["id"]).to_dict() == before
        assert {"ai_models", "ai_analysis_jobs"} <= set(sa.inspect(engine).get_table_names())
        assert "provenance_json" in {c["name"] for c in sa.inspect(engine).get_columns("ai_models")}
    engine.dispose()


@pytest.mark.parametrize("mismatch", [None, *MISMATCHES])
def test_postgres_ai_adoption_validates_native_schema(postgres_engine, mismatch, monkeypatch):
    module = revision()
    monkeypatch.setattr(module.context, "is_offline_mode", lambda: False)
    with postgres_engine.connect() as connection, connection.begin() as transaction:
        schema = "ai_adoption_" + uuid4().hex
        connection.execute(sa.text(f'CREATE SCHEMA "{schema}"'))
        connection.execute(sa.text(f'SET LOCAL search_path TO "{schema}"'))
        metadata = adoption_metadata(mismatch)
        metadata.create_all(connection)
        def schema_state():
            inspector = sa.inspect(connection)
            return repr({name: (inspector.get_columns(name), inspector.get_check_constraints(name), inspector.get_indexes(name), inspector.get_foreign_keys(name)) for name in metadata.tables})
        before = schema_state()
        with Operations.context(MigrationContext.configure(connection)):
            if mismatch:
                with pytest.raises(RuntimeError, match="Incompatible AI governance"):
                    module.upgrade()
            else:
                module.upgrade()
        assert schema_state() == before
        transaction.rollback()
