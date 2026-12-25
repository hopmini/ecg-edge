"""Owned local operation and demo boundaries; no existing runtime resources."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

from application.config import Config
from test_ecg_ingest_storage import ingest


def test_readiness_uses_current_dependencies(monkeypatch):
    from application import database
    from application.services.ops_service import readiness
    from sqlalchemy import create_engine
    monkeypatch.setattr(database, "engine", create_engine("sqlite://"))
    class Broker:
        def ping(self):
            return True
    monkeypatch.setattr(database, "redisdb", Broker())
    assert readiness() == {"database": True, "redis": True}
    monkeypatch.setattr(database, "engine", None)
    monkeypatch.setattr(database, "redisdb", None)
    assert readiness() == {"database": False, "redis": False}


@pytest.mark.parametrize("uri", [
    "postgresql://localhost/demo?host=remote.example",
    "postgresql:///demo?host=localhost&host=remote.example",
    "postgresql://localhost/demo?hostaddr=192.0.2.1",
    "postgresql://localhost/demo?service=remote",
    "postgresql:///demo?host=localhost,remote.example",
    "postgresql:///demo?host=/tmp/socket,remote.example",
    "postgresql://localhost:5432/demo?port=55439",
    "postgresql://localhost/demo?dbname=remote",
])
def test_local_database_guard_rejects_ambiguous_driver_options(uri):
    from scripts.local_runtime import local_database_url
    from scripts.backup_restore import local_url
    for validate in (local_database_url, local_url):
        with pytest.raises(RuntimeError, match="local PostgreSQL"):
            validate(uri)


def test_local_database_guard_canonical_unix_socket(monkeypatch):
    from scripts.local_runtime import local_database_url
    from scripts.backup_restore import pg_environment
    from sqlalchemy import create_engine
    url = local_database_url("postgresql+psycopg2://local_user@/ecg_test?host=/tmp/private-socket&port=55439")
    from sqlalchemy.engine import make_url
    url = make_url(url.render_as_string(hide_password=False))
    engine = create_engine(url)
    _, params = engine.dialect.create_connect_args(url)
    monkeypatch.setenv("PGHOSTADDR", "192.0.2.1")
    monkeypatch.setenv("PGSERVICE", "remote")
    env = pg_environment(url)
    assert params["host"] == env["PGHOST"] == "/tmp/private-socket"
    assert str(params["port"]) == env["PGPORT"] == "55439"
    assert params["dbname"] == env["PGDATABASE"] == "ecg_test"
    assert params["user"] == env["PGUSER"] == "local_user"
    assert "PGHOSTADDR" not in env and "PGSERVICE" not in env
    engine.dispose()


def test_identity_rejects_reused_pid(tmp_path):
    from scripts.local_runtime import identify, stop_process
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        record = identify(child.pid)
        record["start_ticks"] += 1
        with pytest.raises(RuntimeError, match="identity"):
            stop_process(record, .1)
        assert child.poll() is None
        stop_process(identify(child.pid), .1)
        child.wait(timeout=2)
    finally:
        if child.poll() is None:
            child.terminate()
        child.wait(timeout=2)


def test_bad_manifest_preserves_process_and_file(tmp_path):
    import json
    from scripts.local_runtime import read_manifest, stop
    path = tmp_path / "processes.json"
    path.write_text('{"processes":[{"pid":1}]}')
    with pytest.raises(RuntimeError, match="Malformed"):
        stop(tmp_path)
    assert path.exists()


def test_partial_start_cleanup(tmp_path, monkeypatch):
    from scripts import local_runtime as runtime
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("SQLALCHEMY_DATABASE_URI", "postgresql+psycopg2:///ecg_demo_missing?host=/tmp")
    monkeypatch.setenv("LOCAL_DATABASE_NAME", "ecg_demo_missing")
    monkeypatch.delenv("REDIS_URI", raising=False)
    monkeypatch.setenv("APP_PORT", "0")
    monkeypatch.setenv("EDGE_STATUS_PORT", "0")
    owned = []
    original = subprocess.Popen
    def launch(*args, **kwargs):
        child = original(*args, **kwargs)
        owned.append(child)
        return child
    monkeypatch.setattr(subprocess, "Popen", launch)
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: subprocess.CompletedProcess([], 1))
    with pytest.raises(RuntimeError, match="Migration/seed"):
        runtime.start(tmp_path)
    assert owned and all(child.poll() is not None for child in owned)
    assert not (tmp_path / "processes.json").exists()


@pytest.mark.parametrize("fault", ["identity", "manifest"])
def test_launch_manifest_failure_stops_unrecorded_child(tmp_path, monkeypatch, fault):
    from scripts import local_runtime as runtime
    sleeper = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("SQLALCHEMY_DATABASE_URI", "postgresql+psycopg2:///ecg_launch_failure?host=/tmp")
    monkeypatch.setenv("LOCAL_DATABASE_NAME", "ecg_launch_failure")
    monkeypatch.setenv("APP_PORT", "0")
    monkeypatch.setenv("EDGE_STATUS_PORT", "0")
    monkeypatch.delenv("REDIS_URI", raising=False)
    owned = []
    original_popen = subprocess.Popen
    def launch(*args, **kwargs):
        child = original_popen([sys.executable, "-c", "import time; time.sleep(30)"], **kwargs)
        owned.append(child)
        return child
    monkeypatch.setattr(subprocess, "Popen", launch)
    original_atomic_json = runtime.atomic_json
    def fail_manifest(path, value):
        if fault == "manifest" and path.name == "processes.json":
            raise OSError("manifest write fault")
        return original_atomic_json(path, value)
    monkeypatch.setattr(runtime, "atomic_json", fail_manifest)
    if fault == "identity":
        def fail_identity(pid):
            raise OSError("identity read fault")
        monkeypatch.setattr(runtime, "identify", fail_identity)
    try:
        with pytest.raises(OSError, match="fault"):
            runtime.start(tmp_path)
        assert owned and all(child.poll() is not None for child in owned)
        assert sleeper.poll() is None
        assert not (tmp_path / "processes.json").exists()
    finally:
        sleeper.terminate()
        sleeper.wait(timeout=2)


@pytest.mark.parametrize("change", [{"version": None}, {"version": True}, {"attempt": None}, {"attempt": "../../bad"}])
def test_malformed_manifest_keeps_unrelated_process_and_logs(tmp_path, change):
    import json
    from scripts.local_runtime import identify, stop, ROOT
    sleeper = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        manifest = {"version": 1, "workspace": str(ROOT), "attempt": "a" * 24,
            "processes": [{"name": "server", **identify(sleeper.pid)}], **change}
        original = json.dumps(manifest)
        (tmp_path / "processes.json").write_text(original)
        (tmp_path / "existing.log").write_text("preserved")
        with pytest.raises(RuntimeError, match="Malformed"):
            stop(tmp_path)
        assert sleeper.poll() is None
        assert (tmp_path / "processes.json").read_text() == original
        assert (tmp_path / "existing.log").read_text() == "preserved"
    finally:
        sleeper.terminate()
        sleeper.wait(timeout=2)


def test_redis_fixture_start_failure_always_cleans(monkeypatch):
    import redis
    import test_durable_edge
    children = []
    class Child:
        def __init__(self, *args, **kwargs):
            self.alive = True
            children.append(self)
        def poll(self):
            return None if self.alive else 0
        def terminate(self):
            self.alive = False
        def wait(self, **kwargs):
            assert not self.alive
    monkeypatch.setattr(test_durable_edge.subprocess, "Popen", Child)
    monkeypatch.setattr(test_durable_edge.time, "sleep", lambda _: None)
    def fail(self):
        raise redis.ConnectionError()
    monkeypatch.setattr(redis.Redis, "ping", fail)
    fixture = test_durable_edge.redis_broker.__wrapped__()
    with pytest.raises(pytest.fail.Exception, match="failed to start"):
        next(fixture)
    assert children and all(not child.alive for child in children)


def test_redis_readiness_failure_after_chdir_cleans_child(tmp_path, monkeypatch):
    import time
    from scripts import local_runtime as runtime
    sleeper = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("SQLALCHEMY_DATABASE_URI", "postgresql+psycopg2:///ecg_failure?host=/tmp")
    monkeypatch.setenv("LOCAL_DATABASE_NAME", "ecg_failure")
    monkeypatch.setenv("APP_PORT", "0")
    monkeypatch.setenv("EDGE_STATUS_PORT", "0")
    monkeypatch.delenv("REDIS_URI", raising=False)
    owned = []
    def fail_ready(probe, children, timeout=35):
        owned.extend(children)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            if runtime.identify(children[0].pid)["cwd"] == str(tmp_path / "redis"):
                raise RuntimeError("forced Redis readiness failure after chdir")
            time.sleep(.01)
        pytest.fail("Owned Redis did not change cwd")
    monkeypatch.setattr(runtime, "wait_until", fail_ready)
    try:
        with pytest.raises(RuntimeError, match="after chdir"):
            runtime.start(tmp_path)
        assert owned and all(child.poll() is not None for child in owned)
        assert sleeper.poll() is None
        assert not (tmp_path / "processes.json").exists()
    finally:
        sleeper.terminate()
        sleeper.wait(timeout=2)


def test_health_roles_dynamic_dependencies_and_no_secret(ingest, monkeypatch):
    from application import database
    client = ingest["client"]
    assert client.get("/healthcheck").text == "OK"
    monkeypatch.setattr(database, "redisdb", None)
    response = client.get("/readycheck")
    assert response.status_code == 503 and response.json()["checks"] == {"database": True, "redis": False}
    assert client.get("/api/v1/ops/health", headers=ingest["viewer"]).status_code == 403
    response = client.get("/api/v1/ops/health", headers=ingest["admin"])
    assert response.status_code == 200
    assert response.json()["ecg_capability"] == "degraded"
    assert response.json()["providers"]["delivery"] == "not_asserted"
    assert Config.EDGE_API_KEY not in response.text and "postgresql" not in response.text


def test_demo_scope_generation_ttl_and_source(ingest, monkeypatch):
    from application import database
    from application.models import EdgeNode, MonitoringSession, Wearer
    from datetime import timedelta
    from application.models.base import utcnow
    from jobs.wearable_simulator import effective_demo
    client = ingest["client"]
    monkeypatch.setattr(Config, "ENVIRONMENT", "test")
    body = {"device_code": "INGEST-WEAR", "session_id": ingest["session_id"], "event_type": "pvc", "duration_seconds": 15}
    assert client.post("/api/v1/demo/inject", json=body, headers=ingest["viewer"]).status_code == 403
    first = client.post("/api/v1/demo/inject", json=body, headers=ingest["monitor"])
    assert first.status_code == 200, first.text
    command = first.json()
    report = {k: command[k] for k in ("request_id", "session_id", "generation", "event_type")}
    report.update(status="applied", source="synthetic", sample_sequence=5)
    path = f"/api/v1/ops/edge/{Config.EDGE_NODE_ID}/demo-report"
    assert client.post(path, json=report).status_code == 200
    second = client.post("/api/v1/demo/inject", json=body, headers=ingest["monitor"]).json()
    assert second["generation"] == command["generation"] + 1
    assert client.post(path, json=report).status_code == 409
    cfg = {"demo_commands": [second]}
    assert effective_demo(cfg, body["device_code"], "new-session", "synthetic") is None
    assert effective_demo(cfg, body["device_code"], body["session_id"], "mitbih") is None
    assert effective_demo(cfg, body["device_code"], body["session_id"], "synthetic", (utcnow()+timedelta(minutes=1)).timestamp())["status"] == "expired"
    with database.SessionLocal() as db:
        node = db.get(EdgeNode, ingest["edge_id"])
        info = dict(node.hardware_info)
        info["demo_commands"][body["session_id"]]["end_at"] = (utcnow()-timedelta(seconds=1)).isoformat()
        node.hardware_info = {**info, "test_generation_marker": True}
        db.commit()
    status = client.get("/api/v1/ops/demo/" + body["session_id"], headers=ingest["monitor"]).json()
    assert status["desired"]["status"] == "expired" and status["desired"]["expired_at"]
    assert len(status["history"]) == 1
    with database.SessionLocal() as db:
        db.get(MonitoringSession, body["session_id"]).source = "mitbih"
        db.commit()
    assert client.post("/api/v1/demo/inject", json=body, headers=ingest["monitor"]).status_code == 409
    monkeypatch.setattr(Config, "ENVIRONMENT", "production")
    assert client.post("/api/v1/demo/inject", json=body, headers=ingest["admin"]).status_code == 403


def test_mode_generation_rejects_stale_report(ingest):
    client = ingest["client"]
    path = f"/api/v1/edge-nodes/{Config.EDGE_NODE_ID}/mode"
    assert client.post(path, json={"mode": "cloud_only"}, headers=ingest["monitor"]).status_code == 403
    assert client.post(path, json={"mode": "cloud_only"}, headers=ingest["admin"]).status_code == 200
    desired = client.get(f"/api/v1/edge/config/{Config.EDGE_NODE_ID}").json()["mode_desired"]
    report = {k: desired[k] for k in ("request_id", "generation", "mode", "network_simulated_down")}
    report_path = f"/api/v1/ops/edge/{Config.EDGE_NODE_ID}/mode-report"
    assert client.post(report_path, json=report).status_code == 200
    client.post(path, json={"mode": "edge"}, headers=ingest["admin"])
    assert client.post(report_path, json=report).status_code == 409


def test_backup_path_and_integrity_rejection(tmp_path):
    from scripts.backup_restore import safe_path, verify_bundle, digest
    import json
    for value in ("../escape", "/absolute", "ecg/../../escape", "ecg\\bad", "ecg//bad"):
        with pytest.raises(ValueError):
            safe_path(tmp_path, value)
    (tmp_path / "link").symlink_to(tmp_path)
    with pytest.raises(ValueError):
        safe_path(tmp_path, "link/file")
    (tmp_path / "link").unlink()
    (tmp_path / "database.dump").write_bytes(b"private fixture")
    manifest = {"version": 1, "format": "ecg-local-private-v1", "files": {"database.dump": digest(tmp_path / "database.dump")}}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    assert verify_bundle(tmp_path) == manifest
    (tmp_path / "database.dump").write_bytes(b"changed")
    with pytest.raises(ValueError, match="integrity"):
        verify_bundle(tmp_path)


def test_complete_seed_idempotency_private_files_and_quick_login(tmp_path, monkeypatch):
    from click.testing import CliRunner
    from fastapi.testclient import TestClient
    import manage
    from application import database
    from application.models import User, Wearer, WearerAccess, WearableDevice, MonitoringSession, SymptomLog, ECGSegment
    from application.server import create_app
    from application.services.ecg_segment_service import read_waveform, utc
    from application.models.base import utcnow
    monkeypatch.setattr(Config, "ENVIRONMENT", "demo")
    monkeypatch.setattr(Config, "ECG_STORAGE_PATH", str(tmp_path / "ecg"))
    monkeypatch.setattr(Config, "SQLALCHEMY_DATABASE_URI", "sqlite:///" + str(tmp_path / "seed.db"))
    runner = CliRunner()
    result = runner.invoke(manage.cli, ["init_db"])
    assert result.exit_code == 0, result.output
    models = (User, Wearer, WearerAccess, WearableDevice, MonitoringSession, SymptomLog, ECGSegment)
    with database.SessionLocal() as db:
        ids = {m.__name__: sorted(row.id for row in db.query(m)) for m in models}
        assert [len(ids[m.__name__]) for m in models] == [6, 3, 4, 4, 3, 0, 3]
        user = db.query(User).filter_by(username="monitor").one()
        user.password_hash = "edited-password"
        admin_id = db.query(User).filter_by(username="admin").one().id
        revoked = db.query(WearerAccess).filter_by(user_id=admin_id).first()
        revoked.deleted = True
        revoked_id = revoked.id
        for symptom in db.query(SymptomLog):
            segment = db.get(ECGSegment, symptom.segment_id)
            samples, blob = read_waveform(segment)
            assert len(samples) == 7200 and len(blob) == 28800
            assert segment.analysis_json["source"] == "seed_synthetic"
            assert utc(symptom.occurred_at) <= utcnow()
        db.commit()
    assert runner.invoke(manage.cli, ["init_db"]).exit_code == 0
    with database.SessionLocal() as db:
        assert ids == {m.__name__: sorted(row.id for row in db.query(m)) for m in models}
        assert db.query(User).filter_by(username="monitor").one().password_hash == "edited-password"
        assert db.get(WearerAccess, revoked_id).deleted is True
    app = create_app(Config.SQLALCHEMY_DATABASE_URI)
    local = TestClient(app, client=("127.0.0.1", 50000))
    remote = TestClient(app, client=("192.0.2.1", 50000))
    monkeypatch.setattr(Config, "DEMO_QUICK_LOGIN", True)
    body = {"username": "monitor"}
    assert local.post("/api/v1/auth/demo-login", json=body).status_code == 200
    assert remote.post("/api/v1/auth/demo-login", json=body, headers={"X-Forwarded-For": "127.0.0.1"}).status_code == 403
    assert local.post("/api/v1/auth/demo-login", json={**body, "role": "admin"}).status_code == 422
    monkeypatch.setattr(Config, "ENVIRONMENT", "production")
    assert local.post("/api/v1/auth/demo-login", json=body).status_code == 403


def test_diagnostic_same_origin_page_never_embeds_keys(tmp_path, monkeypatch):
    import httpx
    from jobs.edge_status import start_status_server
    monkeypatch.setattr(Config, "EDGE_STATUS_TOKEN", "separate-local-operator-value")
    class Processor:
        def local_status(self):
            return {"counts": {}, "storage_error": None, "uplink_attempt_bytes": 0, "latest_alert": {"local": True}}
    server = start_status_server(Processor(), 0)
    try:
        root = "http://127.0.0.1:" + str(server.server_address[1])
        response = httpx.get(root)
        assert response.status_code == 200
        assert Config.EDGE_STATUS_TOKEN not in response.text and Config.EDGE_API_KEY not in response.text
        assert httpx.get(root + "/status").status_code == 403
        good = httpx.get(root + "/status", headers={"Authorization": "Bearer " + Config.EDGE_STATUS_TOKEN, "Origin": "https://foreign.example"})
        assert good.status_code == 200 and "Access-Control-Allow-Origin" not in good.headers
        monkeypatch.setattr(Config, "EDGE_STATUS_TOKEN", Config.EDGE_API_KEY)
        assert httpx.get(root + "/status", headers={"Authorization": "Bearer " + Config.EDGE_API_KEY}).status_code == 403
    finally:
        server.shutdown()
        server.server_close()
