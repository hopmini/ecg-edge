"""Portable real-model inference and alert attribution; no dataset or provider needed."""
import json

import pytest

from application import database
from application.config import Config
from application.models import ECGSegment
from application.services import ecg_inference_service as inference
from application.services.model_registry_service import BUNDLED_MODEL_PATH, BUNDLED_MODEL_SHA256, sha256_file
from application.controllers.api_ai_sandbox import _build_preset_signal
from tests.test_ecg_ingest_storage import ingest


def test_bundled_default_runs_real_onnx_with_pinned_provenance(monkeypatch):
    monkeypatch.setattr(Config, "ECG_MODEL_PATH", str(BUNDLED_MODEL_PATH))
    engine = inference.ECGInferenceEngine()
    card = json.loads(BUNDLED_MODEL_PATH.with_name("model_card.json").read_text())
    assert sha256_file(BUNDLED_MODEL_PATH)[0] == card["sha256"] == BUNDLED_MODEL_SHA256
    assert engine.backend == "onnxruntime"
    assert engine.model_version == card["model_version"]
    assert all(card["evaluation"]["per_class"][c]["recall"] == 0 for c in ("S", "F", "Q"))
    assert engine.runtime_status()["research_only"] is True


def test_corrupt_bundled_model_falls_back_explicitly(tmp_path, monkeypatch):
    bad = tmp_path / "model_int8.onnx"
    bad.write_bytes(b"corrupt")
    monkeypatch.setattr(inference, "BUNDLED_MODEL_PATH", bad)
    engine = inference.ECGInferenceEngine(str(bad))
    assert engine.backend == "heuristic_fallback"
    assert engine.runtime_status()["error_code"] == "model_validation_failed"


@pytest.mark.parametrize("preset,origin,beat_class", [
    ("pvc", "ai", "V"), ("tachycardia", "rule", "TACHY"),
    ("lead_off", "rule", "POOR_SIGNAL"), ("normal", None, None),
])
def test_real_model_cloud_ingest_alert_and_replay(ingest, monkeypatch, preset, origin, beat_class):
    engine = inference.ECGInferenceEngine(str(BUNDLED_MODEL_PATH))
    monkeypatch.setattr(inference, "_default_engine", engine)
    body = {**ingest["payload"], "samples": _build_preset_signal(preset)}
    client = ingest["client"]
    response = client.post("/api/v1/cloud/raw-ecg", json=body)
    assert response.status_code == 200, response.text
    result = response.json()
    if beat_class is None:
        assert result["alert"] is None
    else:
        assert result["alert"]["origin"] == origin
        assert result["alert"]["beat_class"] == beat_class
    if preset != "lead_off":
        assert result["model_backend"] == "onnxruntime"
        with database.SessionLocal() as db:
            assert db.query(ECGSegment).one().analysis_json["model_backend"] == "onnxruntime"
    assert client.post("/api/v1/cloud/raw-ecg", json=body).json() == result


def test_heuristic_is_not_labeled_ai(ingest, monkeypatch):
    monkeypatch.setattr(inference, "_default_engine", inference.ECGInferenceEngine(model_path=""))
    response = ingest["client"].post("/api/v1/cloud/raw-ecg", json={**ingest["payload"], "samples": _build_preset_signal("pvc")})
    assert response.status_code == 200
    assert response.json()["model_backend"] == "heuristic_fallback"
    assert response.json()["alert"]["origin"] == "rule"


def test_runtime_access_and_actual_backend(ingest, monkeypatch):
    monkeypatch.setattr(inference, "_default_engine", inference.ECGInferenceEngine(str(BUNDLED_MODEL_PATH)))
    client = ingest["client"]
    assert client.get("/api/v1/ai/runtime").status_code == 401
    assert client.get("/api/v1/ai/runtime", headers=ingest["viewer"]).status_code == 403
    response = client.get("/api/v1/ai/runtime", headers=ingest["monitor"])
    assert response.status_code == 200
    status = response.json()
    assert status["backend"] == "onnxruntime"
    assert status["checksum"] == BUNDLED_MODEL_SHA256
    assert status["confidence_calibrated"] is False
    assert status["scope"] == "cloud_analysis"


def test_real_edge_model_outbox_to_cloud_alert(ingest, monkeypatch, tmp_path):
    from jobs.edge_worker import EdgeNodeProcessor
    monkeypatch.setattr(inference, "_default_engine", inference.ECGInferenceEngine(str(BUNDLED_MODEL_PATH)))
    packet = {k: v for k, v in ingest["payload"].items() if k != "event_id"}
    packet.update(packet_id="edge-ai-pvc", samples=_build_preset_signal("pvc"))
    proc = EdgeNodeProcessor(offline_db_path=str(tmp_path / "edge.db"))
    proc.bindings = {packet["session_id"]: {**packet, "started_at": "2020-01-01T00:00:00+00:00", "bpm_low": 50, "bpm_high": 120}}
    try:
        assert proc.process_packet(json.dumps(packet).encode()) is True
        pending = proc.offline_store.peek_batch()
        alert = next(payload for _, endpoint, payload in pending if endpoint == "/api/v1/edge/alerts")
        assert alert["model_backend"] == "onnxruntime" and alert["beat_class"] == "V"
        response = ingest["client"].post("/api/v1/edge/alerts", json=alert)
        assert response.status_code == 201, response.text
        assert response.json()["origin"] == "ai"
        preview = proc.offline_store.get_state("latest_preview")
        assert preview["model_backend"] == "onnxruntime"
        assert ingest["client"].post("/api/v1/edge/live-preview", json=preview).status_code == 200
    finally:
        proc.http.close()
