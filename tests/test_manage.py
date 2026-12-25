from click.testing import CliRunner
import pytest

import manage
from application.config import Config


@pytest.fixture(autouse=True)
def private_seed_files(tmp_path, monkeypatch):
    monkeypatch.setattr(Config, "ECG_STORAGE_PATH", str(tmp_path / "ecg"))


def test_demo_seed_refuses_non_demo_environment_before_database(monkeypatch):
    monkeypatch.setattr(Config, "ENVIRONMENT", "production")
    touched_database = []
    monkeypatch.setattr(manage, "init_database", lambda: touched_database.append(True))
    result = CliRunner().invoke(manage.cli, ["init_db", "--reset"])
    assert result.exit_code != 0
    assert not touched_database
    assert "demo" in result.output.lower()


def test_reset_requires_confirmation_before_database(monkeypatch):
    monkeypatch.setattr(Config, "ENVIRONMENT", "test")
    touched_database = []
    monkeypatch.setattr(manage, "init_database", lambda: touched_database.append(True))
    result = CliRunner().invoke(manage.cli, ["init_db", "--reset"], input="n\n")
    assert result.exit_code != 0
    assert not touched_database


def test_demo_seed_never_invents_evaluation_metrics(tmp_path, monkeypatch):
    from application import database
    from application.models.model_ai_model import AIModel

    monkeypatch.setattr(Config, "ENVIRONMENT", "test")
    monkeypatch.setattr(Config, "SQLALCHEMY_DATABASE_URI", f"sqlite:///{tmp_path / 'seed.db'}")
    result = CliRunner().invoke(manage.cli, ["init_db"])
    assert result.exit_code == 0, result.output
    with database.SessionLocal() as db:
        assert db.query(AIModel).filter(AIModel.trained_samples == 0, AIModel.accuracy > 0).count() == 0


def test_migrate_cli_uses_configured_database(tmp_path, monkeypatch):
    from sqlalchemy import create_engine, inspect, text

    uri = f"sqlite:///{tmp_path / 'migrate-command.db'}"
    monkeypatch.setattr(Config, "SQLALCHEMY_DATABASE_URI", uri)
    result = CliRunner().invoke(manage.cli, ["migrate"])
    assert result.exit_code == 0, result.output
    engine = create_engine(uri)
    assert "token_version" in {column["name"] for column in inspect(engine).get_columns("users")}
    with engine.connect() as connection:
        assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    engine.dispose()


def test_care_seed_is_linked_idempotent_and_keeps_existing_password(tmp_path, monkeypatch):
    from application import database
    from application.models.model_monitoring import DeviceAssignment, MonitoringSession
    from application.models.model_device import WearableDevice
    from application.models.model_wearer import Wearer
    from application.models.model_user import User

    monkeypatch.setattr(Config, "ENVIRONMENT", "test")
    monkeypatch.setattr(Config, "SQLALCHEMY_DATABASE_URI", f"sqlite:///{tmp_path / 'care-seed.db'}")
    runner = CliRunner()
    result = runner.invoke(manage.cli, ["init_db"])
    assert result.exit_code == 0, result.output
    with database.SessionLocal() as db:
        user = db.query(User).filter_by(username="wearer1").one()
        user.password_hash = "edited-test-hash"
        db.commit()
    result = runner.invoke(manage.cli, ["init_db"])
    assert result.exit_code == 0, result.output
    with database.SessionLocal() as db:
        assert db.query(User).count() == 6
        assert db.query(DeviceAssignment).count() == db.query(MonitoringSession).count() == 3
        for index in range(1, 4):
            user = db.query(User).filter_by(username=f"wearer{index}").one()
            patient = db.query(Wearer).filter_by(patient_code=f"BN-00{index}").one()
            assert patient.user_id == user.id
            assert patient.assigned_doctor_id == db.query(User).filter_by(username="monitor").one().id
            device = db.query(WearableDevice).filter_by(patient_id=patient.id).one()
            assignment = db.query(DeviceAssignment).filter_by(device_id=device.id, returned_at=None).one()
            session = db.query(MonitoringSession).filter_by(assignment_id=assignment.id).one()
            assert device.inventory_status == "assigned" and session.patient_id == patient.id
            assert session.started_at == assignment.assigned_at
        free = db.query(WearableDevice).filter_by(device_code="WEAR-ECG-04").one()
        assert free.patient_id is None and free.inventory_status == "available"
        assert db.query(User).filter_by(username="wearer1").one().password_hash == "edited-test-hash"
