"""Governed research artifacts, private analysis and actual network deployment."""
from pathlib import Path
import json
import threading
import time
import socket

import numpy as np
import pytest

from application import database
from application.config import Config
from application.models import AIModel, AIAnalysisJob, EdgeNode, Wearer, User, AuditLog
from application.services.auth_service import create_access_token
from application.services import ecg_inference_service as inference
from tests.test_auth_rbac import _setup_app
from tests.test_ecg_ingest_storage import ingest
from tests.test_task6_postgres import clinical_pg, postgres_engine

from application.services.ecg_inference_service import ECGInferenceEngine

RUN = Path(__file__).resolve().parents[1] / "data/research/mitbih-seed42-cnn12-atomic"


def test_failed_reload_retains_good_session_path_version(tmp_path):
    engine = ECGInferenceEngine(str(RUN / "model_fp32.onnx"), "verified-fp32")
    before = (engine.session, engine.model_path, engine.model_version, engine.backend)
    bad = tmp_path / "bad.onnx"
    bad.write_bytes(b"corrupt")
    assert engine.reload_model(str(bad), "bad") is False
    assert (engine.session, engine.model_path, engine.model_version, engine.backend) == before
    result, _ = engine.predict_beats([np.zeros(187, dtype=np.float32)])
    assert result[0]["backend"] == "onnxruntime"
    assert result[0]["model_version"] == "verified-fp32"


def test_registry_import_genuine_provenance_and_negative_findings():
    from application.services.model_registry_service import verified_run
    path, provenance, metrics = verified_run("mitbih-seed42-cnn12-atomic", "INT8")
    assert path == RUN / "model_int8.onnx"
    assert provenance["metric_provenance"] == "verified_saved_held_out_evaluation_not_recomputed"
    assert provenance["research_only"] is True
    assert metrics["macro_f1"] == 0.36382090060610117
    assert all(metrics["per_class"][label]["recall"] == 0 for label in ("S", "F", "Q"))
    assert "zero recall S/F/Q" in provenance["limitations"]


@pytest.fixture
def ai(tmp_path, monkeypatch):
    monkeypatch.setattr(Config, "AI_JOB_STORAGE_PATH", str(tmp_path / "private-jobs"))
    monkeypatch.setattr(inference, "_default_engine", ECGInferenceEngine(model_path=""))
    client = _setup_app(tmp_path)
    with database.SessionLocal() as db:
        doctor = db.query(User).filter_by(username="monitor").one()
        second = User(username="doctor2", full_name="Other doctor", role="monitor", password_hash=doctor.password_hash)
        db.add(second)
        patient = db.query(Wearer).filter_by(patient_code="BN-001").one()
        patient.assigned_doctor_id = doctor.id
        db.commit()
        tokens = {u.username: {"Authorization": "Bearer " + create_access_token(u)} for u in db.query(User).all()}
        patient_id = patient.id
    yield client, tokens, patient_id
    client.close()


def register(client, tokens, precision="INT8"):
    response = client.post("/api/v1/models/register", headers=tokens["admin"], json={"run_id": RUN.name, "precision": precision})
    assert response.status_code == 201, response.text
    return response.json()


@pytest.mark.parametrize("invalid", ["checksum", "shape", "class", "external", "nan", "precision", "custom"])
def test_invalid_candidate_never_replaces_last_good(tmp_path, invalid):
    import onnx
    engine = ECGInferenceEngine(str(RUN / "model_fp32.onnx"), "fp32")
    before = engine.snapshot()
    model = onnx.load(RUN / "model_int8.onnx")
    args = {}
    if invalid == "checksum":
        args["checksum"] = "0" * 64
    elif invalid == "shape":
        model.graph.input[0].type.tensor_type.shape.dim[2].dim_value = 188
    elif invalid == "class":
        next(entry for entry in model.metadata_props if entry.key == "labels").value = '["S","N","V","F","Q"]'
    elif invalid == "external":
        tensor = model.graph.initializer[0]
        tensor.data_location = onnx.TensorProto.EXTERNAL
        tensor.external_data.add(key="location", value="../../forbidden")
    elif invalid == "nan":
        model = onnx.load(RUN / "model_fp32.onnx")
        tensor = next(t for t in model.graph.initializer if t.data_type == onnx.TensorProto.FLOAT)
        tensor.CopyFrom(onnx.numpy_helper.from_array(np.full(tuple(tensor.dims), np.nan, dtype=np.float32), tensor.name))
    elif invalid == "precision":
        args["precision"] = "FP32"
    else:
        model.opset_import.add(domain="custom.library", version=1)
    path = tmp_path / "invalid.onnx"
    path.write_bytes(model.SerializeToString())
    assert engine.reload_model(str(path), "invalid", **args) is False
    assert engine.snapshot() == before


def test_runtime_failure_is_explicit_heuristic_not_onnx():
    engine = ECGInferenceEngine(str(RUN / "model_fp32.onnx"), "fp32")
    class Broken:
        def run(self, *args):
            raise RuntimeError("private exception must not escape")
    engine.session = Broken()
    predictions, _ = engine.predict_beats([np.zeros(187, dtype=np.float32)])
    assert predictions[0]["backend"] == "heuristic_fallback"
    assert predictions[0]["model_version"] == "heuristic_v1"
    assert engine.runtime_status()["error_code"] == "runtime_inference_failed"


def test_registration_safe_legacy_pagination_and_roles(ai):
    client, tokens, _ = ai
    model = register(client, tokens)
    assert model["is_active"] is False and "file_path" not in model
    assert "zero recall S/F/Q" in model["provenance"]["limitations"]
    assert model["per_class_metrics_json"]["Q"]["support"] == 2
    with database.SessionLocal() as db:
        db.add(AIModel(version="legacy", name="legacy", accuracy=.999, file_path="/private/path"))
        db.commit()
    response = client.get("/api/v1/models?limit=1", headers=tokens["monitor"]).json()
    assert response["num_results"] == 2 and len(response["objects"]) == 1
    assert "/private" not in json.dumps(response)
    all_models = client.get("/api/v1/models", headers=tokens["monitor"]).json()["objects"]
    legacy = next(m for m in all_models if m["version"] == "legacy")
    assert legacy["accuracy"] is None and legacy["provenance"]["status"] == "legacy_unverified"
    assert client.post(f"/api/v1/models/{legacy['id']}/activate", headers=tokens["admin"]).status_code == 409
    assert client.post("/api/v1/models/register", json={"run_id": "../../etc", "precision": "INT8"}, headers=tokens["admin"]).status_code == 422
    assert client.post("/api/v1/models/register", json={"run_id": RUN.name, "precision": "FP32"}, headers=tokens["monitor"]).status_code == 403
    assert client.get("/api/v1/models", headers=tokens["viewer"]).status_code == 403


@pytest.mark.parametrize("boundary", ["install", "commit"])
def test_cloud_activation_transaction_failure_retains_runtime_and_db(ai, monkeypatch, boundary):
    from sqlalchemy import event
    from sqlalchemy.orm import Session
    client, tokens, _ = ai
    fp32, int8 = register(client, tokens, "FP32"), register(client, tokens)
    first = client.post(f"/api/v1/models/{fp32['id']}/activate", headers=tokens["admin"])
    assert first.status_code == 200
    engine = inference.get_inference_engine()
    before = engine.snapshot()
    with database.SessionLocal() as db:
        desired = db.query(EdgeNode).filter_by(node_code=Config.EDGE_NODE_ID).one().hardware_info
        audit_count = db.query(AuditLog).count()
    def failure(*args):
        if boundary == "install":
            engine.model_version = "half-swapped"
        raise RuntimeError("injected boundary")
    if boundary == "install":
        monkeypatch.setattr(engine, "install_candidate", failure)
    else:
        event.listen(Session, "before_commit", failure)
    try:
        response = client.post(f"/api/v1/models/{int8['id']}/activate", headers=tokens["admin"])
        assert response.status_code == 503
    finally:
        if boundary == "commit":
            event.remove(Session, "before_commit", failure)
    assert engine.snapshot() == before
    with database.SessionLocal() as db:
        assert db.query(AIModel).filter_by(is_active=True).one().id == fp32["id"]
        assert db.query(EdgeNode).filter_by(node_code=Config.EDGE_NODE_ID).one().hardware_info == desired
        assert db.query(AuditLog).count() == audit_count


def test_real_http_ota_checksum_retry_apply_rollback_and_scope(ai, tmp_path, monkeypatch):
    import httpx
    import uvicorn
    from jobs.edge_worker import EdgeNodeProcessor
    client, tokens, _ = ai
    fp32, int8 = register(client, tokens, "FP32"), register(client, tokens)
    corruption = {"enabled": True, "requests": 0, "bytes": 0}
    class FaultInjection:
        def __init__(self, app):
            self.app = app
        async def __call__(self, scope, receive, send):
            artifact = "/artifact/" in scope.get("path", "")
            if artifact:
                corruption["requests"] += 1
            async def wrapped(message):
                if artifact and message["type"] == "http.response.body" and message.get("body"):
                    blob = message["body"]
                    corruption["bytes"] += len(blob)
                    if corruption["enabled"]:
                        message = {**message, "body": bytes([blob[0] ^ 1]) + blob[1:]}
                await send(message)
            await self.app(scope, receive, wrapped)
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(FaultInjection(client.app), log_level="error", lifespan="off"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(.02)
    assert server.started
    monkeypatch.setattr(Config, "CLOUD_API_URL", f"http://127.0.0.1:{port}")
    monkeypatch.setattr("jobs.edge_worker.get_inference_engine", lambda: ECGInferenceEngine(model_path=""))
    worker = EdgeNodeProcessor(offline_db_path=str(tmp_path / "edge.db"))
    try:
        first = client.post(f"/api/v1/models/{fp32['id']}/deploy", headers=tokens["admin"], json={"node_codes": [Config.EDGE_NODE_ID]}).json()["desired"][0]
        worker.sync_runtime_config(force=True)
        assert worker.engine.backend == "heuristic_fallback"
        assert worker.offline_store.get_state("model_attempt")["state"] == "failed"
        status = client.get(f"/api/v1/edge-nodes/{Config.EDGE_NODE_ID}/model-deployment", headers=tokens["admin"]).json()
        assert status["model_reported"]["state"] == "failed" and status["model_actual"] is None
        corruption["enabled"] = False
        attempt = worker.offline_store.get_state("model_attempt")
        worker.offline_store.set_state("model_attempt", {**attempt, "retry_at": 0})
        worker.sync_runtime_config(force=True)
        assert worker.engine.model_version == fp32["version"]
        assert worker.offline_store.get_state("model_attempt")["state"] == "applied"
        current_path = Path(worker.engine.model_path)
        assert current_path.read_bytes() == (RUN / "model_fp32.onnx").read_bytes()
        status = client.get(f"/api/v1/edge-nodes/{Config.EDGE_NODE_ID}/model-deployment", headers=tokens["admin"]).json()
        report = {k: v for k, v in status["model_reported"].items() if k != "observed_at"}
        key = {"X-Edge-API-Key": Config.EDGE_API_KEY}
        assert client.post(f"/api/v1/edge/models/{Config.EDGE_NODE_ID}/report", json=report, headers=key).status_code == 200
        assert client.post(f"/api/v1/edge/models/{Config.EDGE_NODE_ID}/report", json={**report, "sequence": report['sequence'] - 1}, headers=key).status_code == 409
        assert client.post("/api/v1/edge/models/other-node/report", json=report, headers=key).status_code == 403
        assert client.post(f"/api/v1/edge/models/{Config.EDGE_NODE_ID}/report", json=report, headers=tokens["admin"]).status_code == 401
        second = client.post(f"/api/v1/models/{int8['id']}/deploy", headers=tokens["admin"], json={"node_codes": [Config.EDGE_NODE_ID]}).json()["desired"][0]
        assert second["generation"] == first["generation"] + 1
        assert client.post(f"/api/v1/edge/models/{Config.EDGE_NODE_ID}/report", json=report, headers=key).status_code == 409
        worker.sync_runtime_config(force=True)
        assert worker.engine.model_version == int8["version"]
        rollback = client.post(f"/api/v1/models/{fp32['id']}/deploy", headers=tokens["admin"], json={"node_codes": [Config.EDGE_NODE_ID], "action": "rollback"})
        assert rollback.status_code == 200, rollback.text
        downloads_before = corruption["requests"]
        worker.sync_runtime_config(force=True)
        assert worker.engine.model_version == fp32["version"]
        assert worker.offline_store.get_state("model_attempt")["state"] == "rolled_back"
        assert corruption["requests"] == downloads_before
        restarted = EdgeNodeProcessor(offline_db_path=str(tmp_path / "edge.db"))
        assert restarted.engine.model_version == fp32["version"]
        restarted.http.close()
        assert corruption["bytes"] == 39084 * 2 + 19543
        print(f"REAL_HTTP_OTA bytes={corruption['bytes']} downloads={corruption['requests']} checksum_failure=retained retry=applied rollback=local_validated")
    finally:
        worker.http.close()
        server.should_exit = True
        thread.join(5)
        sock.close()


@pytest.mark.parametrize("body", [
    {"samples": []}, {"samples": [0.] * 59}, {"samples": None}, {"samples": [101.] * 360},
    {"samples": [True] * 360}, {"samples": ["0"] * 360}, {"samples": [0.] * 10801},
    {"preset": "missing"}, {"preset": "pvc", "sample_rate_hz": 250}, {"preset": "pvc", "unit": "V"},
    {"samples": [0.] * 360, "preset": "pvc"},
])
def test_analyze_rejects_explicit_bad_input_without_substitution(ai, body):
    client, tokens, _ = ai
    response = client.post("/api/v1/ai/analyze", headers=tokens["monitor"], json=body)
    assert response.status_code == 422
    assert "filtered_waveform" not in response.text


def test_analyze_truthful_backend_no_signal_and_finite_bounds(ai):
    client, tokens, _ = ai
    response = client.post("/api/v1/ai/analyze", headers=tokens["monitor"], json={"samples": [0.] * 1080}).json()
    assert response["backend"] == "not_run" and response["model_version"] is None
    assert response["loaded_engine"]["backend"] == "heuristic_fallback" and response["loaded_engine"]["model_version"] == "heuristic_v1"
    assert response["diagnosis"]["beat_class"] != "N"
    assert response["data_state"] == "insufficient_data" and response["hrv"]["status"] == "insufficient_data"
    assert response["r_peaks"] == [] and response["input"]["source"] == "uploaded"
    response = client.post("/api/v1/ai/analyze", headers=tokens["monitor"], json={"preset": "pvc"}).json()
    assert response["input"]["source"] == "synthetic_preset"
    assert all(0 <= peak < len(response["filtered_waveform"]) for peak in response["r_peaks"])
    assert len(response["raw_waveform"]) == len(response["filtered_waveform"])
    assert client.post("/api/v1/ai/analyze", headers=tokens["monitor"], content='{"samples":[' + ','.join(['NaN'] * 360) + ']}').status_code == 422
    assert client.post("/api/v1/ai/analyze", headers=tokens["monitor"], content=b"x" * (1024 * 1024 + 1)).status_code == 413


def upload(client, tokens, **overrides):
    from jobs.wearable_simulator import generate_synthetic_beat
    samples = np.concatenate([generate_synthetic_beat() for _ in range(5)]).tolist()
    return client.post("/api/v1/ai/jobs", headers=tokens["monitor"], json={"filename": "ecg.json", "samples": samples, "unit": "mV", "sample_rate_hz": 360, **overrides})


@pytest.mark.parametrize("bad", [
    {"filename": "../escape.json"}, {"filename": "/etc/passwd"}, {"filename": "a\\b.csv"},
    {"unit": "V"}, {"sample_rate_hz": 250}, {"samples": [0.] * 359}, {"samples": [101.] * 360},
    {"samples": None, "csv": "mV\nNaN\n"}, {"samples": None, "csv": "mV,x\n0,1\n"},
    {"samples": None, "csv": "private-sample-text"},
    {"samples": [0.] * 216001}, {"url": "http://localhost/private"}, {"session_id": "missing"},
])
def test_upload_boundaries(ai, bad):
    client, tokens, _ = ai
    response = upload(client, tokens, **bad)
    assert response.status_code in (403, 422)
    assert "private-sample-text" not in response.text
    with database.SessionLocal() as db:
        assert db.query(AIAnalysisJob).count() == 0


def test_private_job_snapshot_completed_restart_scope_and_download(ai, monkeypatch):
    from application.services.ai_analysis_service import AIJobRunner, job_file
    client, tokens, patient_id = ai
    fp32, int8 = register(client, tokens, "FP32"), register(client, tokens)
    assert client.post(f"/api/v1/models/{fp32['id']}/activate", headers=tokens["admin"]).status_code == 200
    response = upload(client, tokens, patient_id=patient_id)
    assert response.status_code == 202, response.text
    job = response.json()
    assert job["state"] == "queued" and job["input"]["model"]["version"] == fp32["version"]
    assert "artifact_ref" not in response.text and str(Config.AI_JOB_STORAGE_PATH) not in response.text
    assert client.post(f"/api/v1/models/{int8['id']}/activate", headers=tokens["admin"]).status_code == 200
    runner = AIJobRunner(database.SessionLocal)
    assert runner.run_one() is True
    result = client.get(f"/api/v1/ai/jobs/{job['id']}", headers=tokens["monitor"]).json()
    assert result["state"] == "completed", result
    assert result["result"]["backend"] == "onnxruntime" and result["result"]["model_version"] == fp32["version"]
    assert result["result"]["checksum"] == fp32["provenance"]["artifact_sha256"]
    AIJobRunner(database.SessionLocal).recover()
    assert client.get(f"/api/v1/ai/jobs/{job['id']}", headers=tokens["monitor"]).json() == result
    waveform = client.get(f"/api/v1/ai/jobs/{job['id']}/waveform?offset=2&limit=20", headers=tokens["monitor"]).json()
    assert len(waveform["samples"]) == 20 and waveform["offset"] == 2
    download = client.get(f"/api/v1/ai/jobs/{job['id']}/download", headers=tokens["monitor"])
    assert download.status_code == 200 and download.json() == result["result"]
    assert "attachment" in download.headers["content-disposition"] and download.headers["cache-control"] == "no-store"
    for user in ("doctor2", "viewer", "admin"):
        for suffix in ("", "/waveform", "/download"):
            assert client.get(f"/api/v1/ai/jobs/{job['id']}{suffix}", headers=tokens[user]).status_code in (403, 404)
    assert client.get("/api/v1/ai/jobs", headers=tokens["doctor2"]).json()["num_results"] == 0
    with database.SessionLocal() as db:
        db.get(Wearer, patient_id).assigned_doctor_id = None
        db.commit()
    for suffix in ("", "/waveform", "/download"):
        assert client.get(f"/api/v1/ai/jobs/{job['id']}{suffix}", headers=tokens["monitor"]).status_code == 404
    assert client.get("/api/v1/ai/jobs", headers=tokens["monitor"]).json()["num_results"] == 0


def test_job_csv_failure_recovery_queue_cancel_and_timeout(ai, monkeypatch):
    from application.services.ai_analysis_service import AIJobRunner, job_file
    client, tokens, _ = ai
    monkeypatch.setattr(Config, "AI_JOB_MAX_PENDING", 1)
    response = upload(client, tokens, filename="ecg.csv", samples=None, csv="mV\n" + "0.1\n" * 1080)
    assert response.status_code == 202
    job_id = response.json()["id"]
    assert upload(client, tokens).status_code == 429
    assert client.post(f"/api/v1/ai/jobs/{job_id}/cancel", headers=tokens["doctor2"]).status_code == 404
    assert client.post(f"/api/v1/ai/jobs/{job_id}/cancel", headers=tokens["monitor"]).json()["state"] == "cancelled"
    runner = AIJobRunner(database.SessionLocal)
    assert runner.run_one() is False
    bad = upload(client, tokens).json()["id"]
    job_file(bad, "input.npy").write_bytes(b"tampered")
    assert runner.run_one() is True
    failed = client.get(f"/api/v1/ai/jobs/{bad}", headers=tokens["monitor"]).json()
    assert failed["state"] == "failed" and failed["error_code"] == "analysis_failed"
    assert client.get(f"/api/v1/ai/jobs/{bad}/waveform", headers=tokens["monitor"]).status_code == 409
    interrupted = upload(client, tokens).json()["id"]
    with database.SessionLocal() as db:
        db.get(AIAnalysisJob, interrupted).state = "running"
        db.commit()
    runner.recover()
    assert client.get(f"/api/v1/ai/jobs/{interrupted}", headers=tokens["monitor"]).json()["error_code"] == "interrupted"
    timeout = upload(client, tokens).json()["id"]
    monkeypatch.setattr(Config, "AI_JOB_TIMEOUT_SECONDS", .01)
    assert runner.run_one() is True
    timed = client.get(f"/api/v1/ai/jobs/{timeout}", headers=tokens["monitor"]).json()
    assert timed["state"] == "failed" and timed["error_code"] == "analysis_timeout"






@pytest.mark.parametrize("overlap", [False, True])
def test_postgres_stale_heartbeat_preserves_desired_reported_and_actual(clinical_pg, overlap):
    from concurrent.futures import ThreadPoolExecutor
    from sqlalchemy.orm import Session
    from application.services.alert_service import upsert_device_heartbeat
    engine, _ = clinical_pg
    loaded, holding, release, attempting = (threading.Event() for _ in range(4))
    def old_ingest():
        with Session(engine, autoflush=False) as db:
            old = db.query(EdgeNode).filter_by(node_code="task6-node").one()
            assert not (old.hardware_info or {}).get("model_desired")
            loaded.set()
            assert holding.wait(5)
            if not overlap:
                assert release.wait(5)
            attempting.set()
            upsert_device_heartbeat(db, "task6-wearable", "task6-node", processing_mode="edge")
            db.commit()
    desired = {"model_desired": {"generation": 2, "version": "new"}, "model_reported": {"generation": 2, "state": "applied"},
               "model_actual": {"version": "new", "backend": "onnxruntime"}}
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(old_ingest)
        assert loaded.wait(5)
        with Session(engine) as db:
            node = db.query(EdgeNode).filter_by(node_code="task6-node").with_for_update().one()
            node.hardware_info, node.model_version, node.mode = desired, "new", "cloud_only"
            db.flush()
            holding.set()
            if overlap:
                assert attempting.wait(5)
            db.commit()
        release.set()
        future.result(timeout=5)
    with Session(engine) as db:
        node = db.query(EdgeNode).filter_by(node_code="task6-node").one()
        assert all(node.hardware_info[key] == value for key, value in desired.items())
        assert node.mode == "cloud_only" and node.model_version == "new"
        assert node.hardware_info["last_ingest_mode"] == "edge"


def test_job_lifespan_recovery_and_background_completion(ai):
    from fastapi.testclient import TestClient
    client, tokens, _ = ai
    stale = upload(client, tokens).json()["id"]
    queued = upload(client, tokens).json()["id"]
    with database.SessionLocal() as db:
        db.get(AIAnalysisJob, stale).state = "running"
        db.commit()
    with TestClient(client.app) as running:
        assert running.get(f"/api/v1/ai/jobs/{stale}", headers=tokens["monitor"]).json()["error_code"] == "interrupted"
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            result = running.get(f"/api/v1/ai/jobs/{queued}", headers=tokens["monitor"]).json()
            if result["state"] in ("completed", "failed"):
                break
            time.sleep(.05)
        assert result["state"] == "completed", result
    assert not client.app.state.ai_job_runner.thread.is_alive()


def test_job_real_concurrency_bound_and_running_cancellation(ai, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from application.services.ai_analysis_service import AIJobRunner
    client, tokens, _ = ai
    monkeypatch.setattr(Config, "AI_JOB_MAX_PENDING", 1)
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: upload(client, tokens), range(2)))
    assert sorted(r.status_code for r in responses) == [202, 429]
    job_id = next(r.json()["id"] for r in responses if r.status_code == 202)
    runner = AIJobRunner(database.SessionLocal)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(runner.run_one)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            with database.SessionLocal() as db:
                if db.get(AIAnalysisJob, job_id).state == "running":
                    break
            time.sleep(.01)
        assert runner.run_one() is False
        response = client.post(f"/api/v1/ai/jobs/{job_id}/cancel", headers=tokens["monitor"])
        assert response.status_code == 200
        assert future.result(timeout=5) is True
    assert client.get(f"/api/v1/ai/jobs/{job_id}", headers=tokens["monitor"]).json()["state"] == "cancelled"


def test_cloud_restart_loads_verified_selected_artifact(ai, monkeypatch):
    client, tokens, _ = ai
    model = register(client, tokens)
    assert client.post(f"/api/v1/models/{model['id']}/activate", headers=tokens["admin"]).status_code == 200
    monkeypatch.setattr(inference, "_default_engine", ECGInferenceEngine(model_path=""))
    inference.restore_cloud_selection(database.SessionLocal)
    assert inference.get_inference_engine().model_version == model["version"]
    assert inference.get_inference_engine().checksum == model["provenance"]["artifact_sha256"]


def test_worker_local_commit_failure_retains_prior_and_bounded_retries(tmp_path, monkeypatch):
    import httpx
    from jobs.edge_worker import EdgeNodeProcessor
    from application.models.base import new_uuid
    from application.services.model_registry_service import sha256_file
    monkeypatch.setattr("jobs.edge_worker.get_inference_engine", lambda: ECGInferenceEngine(str(RUN / "model_fp32.onnx"), "fp32"))
    worker = EdgeNodeProcessor(offline_db_path=str(tmp_path / "edge.db"))
    worker.http.close()
    blob = (RUN / "model_int8.onnx").read_bytes()
    reports, downloads = [], []
    def transport(request):
        if request.method == "GET":
            downloads.append(1)
            return httpx.Response(200, stream=httpx.ByteStream(blob))
        reports.append(json.loads(request.content))
        return httpx.Response(200, json={"accepted": True})
    worker.http = httpx.Client(transport=httpx.MockTransport(transport))
    desired = {"deployment_id": new_uuid(), "generation": 1, "version": "int8", "checksum": sha256_file(RUN / "model_int8.onnx")[0], "size_bytes": len(blob), "precision": "INT8"}
    old = worker.engine.snapshot()
    original = worker.offline_store._state
    def fail_state(db, key, value):
        if key == "model_current":
            raise OSError("synthetic local disk failure")
        return original(db, key, value)
    monkeypatch.setattr(worker.offline_store, "_state", fail_state)
    try:
        for _ in range(3):
            assert worker.apply_model_deployment(desired) is False
            assert worker.engine.snapshot() == old
            assert worker.offline_store.get_state("model_current") is None
            attempt = worker.offline_store.get_state("model_attempt")
            worker.offline_store.set_state("model_attempt", {**attempt, "retry_at": 0})
        assert worker.apply_model_deployment(desired) is False
        assert len(downloads) == 3 and reports[-1]["state"] == "failed"
        assert reports[-1]["error_code"] == "local_commit_failed"
        assert not list(worker.model_dir.glob(".candidate-*"))
    finally:
        worker.http.close()


@pytest.mark.parametrize("predicted", [True, False])
def test_cloud_receipt_labels_prediction_snapshot_not_later_engine_selection(ingest, monkeypatch, predicted):
    from application.models import ECGSegment, ECGIngestEvent
    class SwappedEngine:
        backend = "onnxruntime"
        model_version = "new-selection-after-inference"
        def predict_beats(self, *args, **kwargs):
            return ([{"beat_class": "N", "confidence": .5, "backend": "heuristic_fallback", "model_version": "heuristic_v1"}] if predicted else []), .1
    monkeypatch.setattr(inference, "get_inference_engine", lambda: SwappedEngine())
    response = ingest["client"].post("/api/v1/cloud/raw-ecg", json={**ingest["payload"], "samples": [.1] * 1080})
    assert response.status_code == 200, response.text
    expected = "heuristic_fallback" if predicted else "unspecified"
    assert response.json()["model_backend"] == expected
    with database.SessionLocal() as db:
        segment = db.query(ECGSegment).one()
        assert segment.analysis_json["model_backend"] == expected
        assert segment.analysis_json["model_version"] == ("heuristic_v1" if predicted else "not_run")
        assert db.query(ECGIngestEvent).one().response_json["model_backend"] == expected


def test_job_session_scope_rechecked_after_revocation(ingest, tmp_path, monkeypatch):
    from application.models import MonitoringSession
    monkeypatch.setattr(Config, "AI_JOB_STORAGE_PATH", str(tmp_path / "private-jobs"))
    monkeypatch.setattr(inference, "_default_engine", ECGInferenceEngine(model_path=""))
    body = {"filename": "ecg.json", "samples": [.1] * 1080, "unit": "mV", "sample_rate_hz": 360,
        "patient_id": ingest["patient_id"], "session_id": ingest["session_id"]}
    client, headers = ingest["client"], ingest["monitor"]
    assert client.post("/api/v1/ai/jobs", headers=ingest["admin"], json=body).status_code == 403
    response = client.post("/api/v1/ai/jobs", headers=headers, json=body)
    assert response.status_code == 202, response.text
    job_id = response.json()["id"]
    assert client.get("/api/v1/ai/jobs", headers=headers).json()["num_results"] == 1
    with database.SessionLocal() as db:
        db.get(MonitoringSession, ingest["session_id"]).deleted = True
        db.commit()
    for suffix in ("", "/waveform", "/download"):
        assert client.get(f"/api/v1/ai/jobs/{job_id}{suffix}", headers=headers).status_code == 404
    assert client.get("/api/v1/ai/jobs", headers=headers).json()["num_results"] == 0


def test_job_session_only_scope_derives_patient_and_rejects_mismatch(ingest, tmp_path, monkeypatch):
    monkeypatch.setattr(Config, "AI_JOB_STORAGE_PATH", str(tmp_path / "private-jobs"))
    monkeypatch.setattr(inference, "_default_engine", ECGInferenceEngine(model_path=""))
    client, headers = ingest["client"], ingest["monitor"]
    body = {"filename": "ecg.json", "samples": [.1] * 1080, "unit": "mV", "sample_rate_hz": 360,
        "session_id": ingest["session_id"]}
    assert client.post("/api/v1/ai/jobs", headers=ingest["admin"], json=body).status_code == 403
    response = client.post("/api/v1/ai/jobs", headers=headers, json=body)
    assert response.status_code == 202, response.text
    job = response.json()
    assert job["patient_id"] == ingest["patient_id"] and job["session_id"] == ingest["session_id"]
    assert client.get(f"/api/v1/ai/jobs/{job['id']}", headers=headers).status_code == 200
    mismatch = {**body, "patient_id": ingest["other_id"]}
    assert client.post("/api/v1/ai/jobs", headers=headers, json=mismatch).status_code == 403
