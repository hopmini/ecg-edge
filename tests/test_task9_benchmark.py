import json
import os
import pytest

from jobs.run_benchmark import run_benchmark


def test_measured_benchmark_uses_real_http_and_private_artifacts(tmp_path):
    result = run_benchmark(windows=2, repetitions=1, smoke=True, output_dir=tmp_path)
    root = tmp_path / result["run_id"]
    assert result["status"] == "completed"
    assert result["config"]["protocol"] == "offline_replay_compute_only"
    assert "application/services/ecg_segment_service.py" in result["config"]["source_sha256"]
    assert result["modes"]["edge"]["http_body_bytes"]["raw"]
    assert result["modes"]["cloud_only"]["http_body_bytes"]["raw"]
    assert result["modes"]["edge"]["http_body_bytes"]["raw"] != [220]
    assert (root / "raw-observations.json").is_file()
    assert (root / "observations.csv").is_file()
    manifest = json.loads((root / "manifest.json").read_text())
    assert manifest["status"] == "completed"
    assert result["resource_samples"]
    assert result["measurement_boundary"]["cloud"] == "actual_application_ingest"
    assert result["trials"][0]["reconciliation"]["missing"] == []
    assert result["trials"][0]["cloud_pid"] != result["trials"][0]["edge_pid"]
    for trial in result["trials"]:
        counts = trial["reconciliation"]
        assert counts["sender_attempt_bytes"] == counts["server_received_bytes"] == counts["prepared_attempt_bytes"]
        assert counts["generated"] == counts["persisted_locally"] == 3
        assert counts["broker_pending"] == counts["quarantined"] == 0
        loaded = [row["checksum"] for side in ("edge", "cloud") for row in trial[side] if row["kind"] == "loaded_model"]
        assert loaded == [result["config"]["model_sha256"]] * 2
        assert trial["resource_summary"].keys() == {"edge", "cloud"}
        assert trial["traffic"]["sender"] == trial["traffic"]["receiver"]
        assert sum(row["body_bytes"] for row in trial["traffic"]["sender"].values()) == counts["sender_attempt_bytes"]
        assert trial["traffic"]["sender"]["warmup"]["body_bytes"] > 0
        assert trial["traffic"]["sender"]["measured"]["body_bytes"] > 0
        assert trial["traffic"]["sender"]["unattributed"]["body_bytes"] == 0
        assert trial["decision_denominator"]["observed_decisions"] == 2
        assert trial["decision_denominator"]["missing_decisions"] == 0
        assert trial["stages"]["source_packet_ready_to_decision_ms"]["n"] == 2
        assert trial["stages"]["source_packet_ready_to_decision_ms"]["min"] >= 0
    assert os.stat(root).st_mode & 0o777 == 0o700
    assert all(os.stat(path).st_mode & 0o077 == 0 for path in root.rglob("*") if path.is_file())
    edges = [row["input_sha256"] for row in result["trials"][0]["edge"] if row["kind"] == "preprocess"]
    clouds = [row["input_sha256"] for row in result["trials"][1]["cloud"] if row["kind"] == "preprocess"]
    assert edges == clouds


def test_benchmark_rejects_non_thesis_repetition_count(tmp_path):
    try:
        run_benchmark(windows=1, repetitions=1, output_dir=tmp_path)
    except ValueError as exc:
        assert str(exc) == "minimum_five_repetitions"
    else:
        raise AssertionError("normal runs must require five repetitions")


def test_pooled_percentiles_negative_savings_and_episode_matching():
    from jobs.run_benchmark import _dist, savings, match_episodes, _isolated_postgres
    assert _dist([0, 0, 0, 100])["p95"] == pytest.approx(85)
    assert savings(200, 100) == -100
    assert savings(50, 100) == 50
    episode = {"beat_class": "TACHY", "session_id": "one", "start": 10, "end": 20}
    alert = {"beat_class": "TACHY", "session_id": "one", "seconds": 12}
    result = match_episodes([alert, alert, {**alert, "session_id": "other"}], [episode])
    assert result["unmatched_alerts"] == [1, 2]
    assert result["missed_episodes"] == []
    with pytest.raises(ValueError):
        _isolated_postgres("postgresql://localhost/clinical")


def test_sqi_safe_default_and_isolated_ablation_preserve_quality(tmp_path):
    from application.services.alert_service import evaluate_anomaly
    assert evaluate_anomaly([], 160, sqi_score=.1, sqi_status="poor")["beat_class"] == "POOR_SIGNAL"
    assert evaluate_anomaly([], 160, sqi_score=.1, sqi_status="poor", sqi_gate=False)["beat_class"] == "TACHY"
    results = [run_benchmark(windows=1, repetitions=1, smoke=True, scenario="noise", sqi_gate=gate, preview=False, output_dir=tmp_path) for gate in (True, False)]
    assert results[0]["config"]["input_sha256"] == results[1]["config"]["input_sha256"]
    qualities = [[row["sqi_score"] for trial in result["trials"] for row in trial["edge"] if row["kind"] == "preprocess"] for result in results]
    assert qualities[0] == qualities[1]
    assert max(qualities[0]) < .4
    for result in results:
        for trial in result["trials"]:
            side = "edge" if trial["mode"] == "edge" else "cloud"
            scores = [row["sqi_score"] for row in trial[side] if row["kind"] == "preprocess"]
            assert scores == qualities[0]
            assert all(row["sqi_status"] == "poor" for row in trial[side] if row["kind"] == "preprocess")
            assert all(row["alert"]["beat_class"] == "POOR_SIGNAL" for row in trial[side] if row["kind"] == "decision") if result["config"]["sqi_gate"] else True


def test_real_uplink_failure_preserves_acquisition_and_reconciles(tmp_path):
    result = run_benchmark(windows=2, repetitions=1, smoke=True, scenario="tachycardia", protocol="realtime_acquisition",
                           outage_seconds=2, outage_after_seconds=2, preview=False, output_dir=tmp_path)
    for trial in result["trials"]:
        assert len(trial["outage"]["transitions"]) == 2
        assert trial["outage"]["actual_seconds"] >= 1.9
        assert trial["reconciliation"]["missing"] == []
        assert trial["reconciliation"]["failed_http_attempts"] >= 1
        assert trial["outage"]["generated_during_outage"] >= 1
        assert any(row.get("synced_from_offline") for row in trial["cloud"] if row["kind"] == "http_received" and row["status"] < 300)
        assert trial["stages"]["source_to_decision_ms"]["n"] == 2
        assert trial["stages"]["source_to_decision_ms"]["min"] >= 3000
    assert result["trials"][0]["outage"]["local_decisions_during_outage"]


def test_private_jobs_scope_bounds_and_legacy_telemetry(tmp_path, monkeypatch):
    from application.controllers import api_benchmark as api
    from types import SimpleNamespace
    from fastapi import HTTPException
    calls = []
    monkeypatch.setattr(api, "_ROOT", tmp_path)
    monkeypatch.setattr(api, "_STARTED", False)
    monkeypatch.setattr(api, "_RUNNER", SimpleNamespace(submit=lambda *args: calls.append(args)))
    owner, other = SimpleNamespace(id="owner"), SimpleNamespace(id="other")
    request = api.BenchmarkRequest(windows=1, repetitions=1, smoke=True)
    job = api.trigger_benchmark_run(request, owner)
    assert job["status"] == "queued"
    assert api.list_benchmark_runs(user=other)["total"] == 0
    with pytest.raises(HTTPException) as denied:
        api.benchmark_run_status(job["run_id"], other)
    assert denied.value.status_code == 404
    for _ in range(7):
        api.trigger_benchmark_run(request, owner)
    with pytest.raises(HTTPException) as full:
        api.trigger_benchmark_run(request, owner)
    assert full.value.status_code == 429
    with pytest.raises(HTTPException):
        api.benchmark_run_status("../secret", owner)
    assert len(calls) == 8


def test_run_api_auth_recovery_and_export_audit(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from types import SimpleNamespace
    from application.controllers import api_benchmark as api
    from application.services.auth_service import get_current_user
    from application.database import get_db
    from jobs.run_benchmark import _write, _sha
    calls, audits = [], []
    monkeypatch.setattr(api, "_ROOT", tmp_path)
    monkeypatch.setattr(api, "_STARTED", False)
    monkeypatch.setattr(api, "_RUNNER", SimpleNamespace(submit=lambda *args: calls.append(args)))
    app = FastAPI()
    app.include_router(api.router)
    actor = SimpleNamespace(id="one", username="research-admin", role="monitor")
    app.dependency_overrides[get_current_user] = lambda: actor
    app.dependency_overrides[get_db] = lambda: SimpleNamespace(add=audits.append, commit=lambda: None)
    client = TestClient(app)
    assert client.post("/api/v1/benchmark/run", json={}).status_code == 403
    actor.role = "admin"
    response = client.post("/api/v1/benchmark/run", json={"windows": 1, "repetitions": 1, "smoke": True})
    assert response.status_code == 202
    run_id = response.json()["run_id"]
    path = tmp_path / (run_id + ".json")
    job = json.loads(path.read_text()); job["status"] = "running"; _write(path, job)
    monkeypatch.setattr(api, "_STARTED", False)
    assert client.get(f"/api/v1/benchmark/runs/{run_id}").json()["error_code"] == "interrupted"
    job["status"] = "completed"; _write(path, job)
    run = tmp_path / run_id; run.mkdir()
    (run / "observations.csv").write_text("mode,bytes\nedge,100\n")
    _write(run / "manifest.json", {"files": {"observations.csv": _sha(run / "observations.csv")}})
    response = client.get(f"/api/v1/benchmark/runs/{run_id}/export")
    assert response.status_code == 200
    assert audits[0].action == "benchmark.export"
    assert audits[0].actor_username == actor.username
    (run / "observations.csv").write_text("tampered")
    assert client.get(f"/api/v1/benchmark/runs/{run_id}/export").status_code == 409


def test_provider_environment_isolation_before_config_import(tmp_path, monkeypatch):
    import subprocess
    import sys
    from jobs.run_benchmark import _child_env
    for key in ("NOTIFICATION_MODE", "NOTIFICATION_ALLOW_EXTERNAL", "CHATBOT_MODE", "TELEGRAM_BOT_TOKEN", "SMTP_HOST", "GEMINI_API_KEY"):
        monkeypatch.setenv(key, "unsafe-inherited-value")
    env = _child_env(tmp_path, {"database_uri": "sqlite:///:memory:", "redis_socket": str(tmp_path / "redis.sock"), "cloud_port": 12345, "model_file": "unused"})
    check = """
import os
from application.config import Config
assert Config.NOTIFICATION_MODE == 'sink'
assert Config.NOTIFICATION_ALLOW_EXTERNAL is False
assert not hasattr(Config, 'CHATBOT_MODE')
assert not any((Config.TELEGRAM_BOT_TOKEN, Config.TELEGRAM_CHAT_ID, Config.SMTP_HOST, Config.SMTP_USER, Config.SMTP_PASSWORD, Config.SMTP_FROM, os.environ['GEMINI_API_KEY']))
assert Config.SQLALCHEMY_DATABASE_URI == 'sqlite:///:memory:'
"""
    subprocess.run([sys.executable, "-c", check], env=env, check=True, capture_output=True, timeout=15)


def test_warmup_snapshot_traffic_uses_original_event_not_stream_sequence():
    from jobs.run_benchmark import _traffic
    rows = [
        {"endpoint": "/api/v1/edge/metrics", "sequence": 0, "body_bytes": 10},
        {"endpoint": "/api/v1/edge/metrics", "sequence": 1, "body_bytes": 20},
        {"endpoint": "/api/v1/edge/ecg-segments", "sequence": 0, "snapshot_request_id": "measured", "body_bytes": 30},
        {"endpoint": "/api/v1/edge/snapshot-requests/warmup/missing", "body_bytes": 40},
        {"endpoint": "/unknown", "body_bytes": 50},
    ]
    traffic = _traffic(rows, 1, {"measured": "measured", "warmup": "warmup"})
    assert {phase: value["body_bytes"] for phase, value in traffic.items()} == {"measured": 50, "warmup": 50, "unattributed": 50}


def test_job_worker_persists_success_failure_and_recovers_queue(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from application.controllers import api_benchmark as api
    from jobs import run_benchmark as runner
    calls = []
    monkeypatch.setattr(api, "_ROOT", tmp_path)
    monkeypatch.setattr(api, "_STARTED", False)
    monkeypatch.setattr(api, "_RUNNER", SimpleNamespace(submit=lambda *args: calls.append(args)))
    job = {"run_id": "job-" + "a" * 32, "owner_user_id": "owner", "status": "queued", "config": {}}
    path = tmp_path / (job["run_id"] + ".json")
    runner._write(path, job)
    api._recover()
    api._recover()
    assert len(calls) == 1
    def complete(**kwargs):
        assert json.loads(path.read_text())["status"] == "running"
        return {"status": "completed"}
    monkeypatch.setattr(runner, "run_benchmark", complete)
    api._work(path)
    assert json.loads(path.read_text())["status"] == "completed"
    def fail(**kwargs):
        raise RuntimeError("private error details")
    monkeypatch.setattr(runner, "run_benchmark", fail)
    api._work(path)
    saved = json.loads(path.read_text())
    assert saved["status"] == "failed"
    assert saved["error_code"] == "experiment_failed"
    assert "private error details" not in path.read_text()


def test_owned_children_die_after_abrupt_parent_crash(tmp_path):
    import subprocess
    import sys
    import time
    import psutil
    from jobs.run_benchmark import ROOT
    script = "from jobs.run_benchmark import run_benchmark; run_benchmark(windows=20, repetitions=1, smoke=True, protocol='realtime_acquisition', output_dir=" + repr(str(tmp_path)) + ", run_id='crash')"
    unrelated = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
    parent = subprocess.Popen([sys.executable, "-c", script], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    children = []
    try:
        deadline = time.monotonic() + 30
        ownership = tmp_path / "crash/trial-0-edge/children.json"
        while time.monotonic() < deadline:
            if ownership.exists():
                children = list(json.loads(ownership.read_text()).values())
                if len(children) == 3 and (ownership.parent / "edge.ready").exists():
                    break
            time.sleep(.05)
        assert len(children) == 3
        parent.kill(); parent.wait(timeout=5)
        deadline = time.monotonic() + 5
        def alive(pid):
            return psutil.pid_exists(pid) and psutil.Process(pid).status() != psutil.STATUS_ZOMBIE
        while any(alive(row["pid"]) for row in children) and time.monotonic() < deadline:
            time.sleep(.05)
        assert not any(alive(row["pid"]) for row in children)
        assert unrelated.poll() is None
    finally:
        if parent.poll() is None:
            parent.kill(); parent.wait(timeout=5)
        unrelated.terminate(); unrelated.wait(timeout=5)


def test_failed_start_keeps_provenance_partial_trial_and_denominators(tmp_path, monkeypatch):
    from jobs import run_benchmark as runner
    def fail(*args, **kwargs):
        raise OSError("private host details")
    monkeypatch.setattr(runner.subprocess, "Popen", fail)
    with pytest.raises(RuntimeError, match="child_spawn_failed"):
        runner.run_benchmark(windows=1, repetitions=1, smoke=True, output_dir=tmp_path, run_id="failed-start")
    root = tmp_path / "failed-start"
    summary = json.loads((root / "summary.json").read_text())
    manifest = json.loads((root / "manifest.json").read_text())
    assert summary["trial_denominator"] == {"planned": 2, "attempted": 1, "completed": 0, "failed": 1, "not_run": 1}
    assert summary["trials"][0]["reconciliation"]["cloud_committed"] is None
    assert summary["trials"][0]["reconciliation"]["generated"] == 0
    assert manifest["input_sha256"] and manifest["model_sha256"] and manifest["source_sha256"]
    assert manifest["files"]["trial-0-edge/result.json"] == runner._sha(root / "trial-0-edge/result.json")
    assert "private host details" not in (root / "summary.json").read_text()


def test_actual_snapshot_fulfillment_retry_and_phase_accounting(tmp_path):
    import hashlib
    import numpy as np
    from datetime import datetime, timezone
    result = run_benchmark(windows=8, warmup_windows=5, snapshots=True, repetitions=1, smoke=True,
        preview=False, protocol="realtime_acquisition", outage_after_seconds=23, outage_seconds=4, output_dir=tmp_path)
    assert result["status"] == "completed"
    for trial in result["trials"]:
        snapshots = [row for row in trial["cloud"] if row["kind"] == "http_received" and row["endpoint"].endswith("/ecg-segments")]
        assert any(row["status"] == 503 for row in snapshots)
        assert {row["traffic_phase"] for row in snapshots if 200 <= row["status"] < 300} == {"warmup", "measured"}
        assert len(trial["snapshots"]) == 2
        assert all(row["state"] == "ready" and row["sample_count"] >= 7200 for row in trial["snapshots"])
        trial_root = tmp_path / result["run_id"] / ("trial-0-" + trial["mode"])
        epoch = json.loads((trial_root / "start.json").read_text())["source_epoch"]
        source = np.load(trial_root.parent / "input.npy", allow_pickle=False).flatten()
        for snapshot in trial["snapshots"]:
            start = datetime.fromisoformat(snapshot["actual_start_at"])
            start = start.replace(tzinfo=timezone.utc) if start.tzinfo is None else start
            offset = round((start.timestamp() - epoch) * 360)
            expected = source[offset:offset + snapshot["sample_count"]].astype("<f4").tobytes()
            assert hashlib.sha256(expected).hexdigest() == snapshot["checksum"]
        counts = trial["reconciliation"]
        assert counts["sender_attempt_bytes"] == counts["server_received_bytes"] == counts["prepared_attempt_bytes"]
        assert counts["missing"] == []
        assert trial["traffic"]["sender"] == trial["traffic"]["receiver"]


@pytest.mark.parametrize("boundary", ["worker", "timeout"])
def test_failed_running_trial_retains_resources_and_raw_evidence(tmp_path, monkeypatch, boundary):
    import signal
    import threading
    import time
    from types import SimpleNamespace
    from jobs import run_benchmark as runner
    root = tmp_path / boundary
    trial = root / "trial-0-edge"
    stop = threading.Event()
    killer = None
    if boundary == "worker":
        def kill_worker():
            while not stop.wait(.02):
                log = trial / "edge.jsonl"
                if log.exists() and '"kind": "generated"' in log.read_text():
                    pid = json.loads((trial / "children.json").read_text())["edge"]["pid"]
                    os.kill(pid, signal.SIGKILL)
                    return
        killer = threading.Thread(target=kill_worker)
        killer.start()
    else:
        ticks = 0
        def watchdog_clock():
            nonlocal ticks
            if (trial / "start.json").exists():
                ticks += 1
            return time.monotonic() + (1000 if ticks > 4 else 0)
        monkeypatch.setattr(runner, "time", SimpleNamespace(monotonic=watchdog_clock, time=time.time, sleep=time.sleep))
    try:
        with pytest.raises(RuntimeError, match="edge_failed" if boundary == "worker" else "trial_timeout"):
            runner.run_benchmark(windows=3, repetitions=1, smoke=True, output_dir=tmp_path,
                                 run_id=boundary, protocol="realtime_acquisition")
    finally:
        stop.set()
        if killer:
            killer.join(5)
    saved = json.loads((trial / "result.json").read_text())
    assert saved["resource_samples"]
    assert saved["reconciliation"]["complete"] is False
    assert saved["decision_denominator"]["missing_decisions"] >= 1
    assert saved["edge"] and saved["cloud"]
    manifest = json.loads((root / "manifest.json").read_text())
    assert manifest["trial_denominator"]["attempted"] == 1
    assert manifest["trial_denominator"]["failed"] == 1
    assert manifest["files"]["trial-0-edge/edge.jsonl"] == runner._sha(trial / "edge.jsonl")
