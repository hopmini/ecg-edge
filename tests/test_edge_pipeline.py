"""Unit & API integration tests cho pipeline xử lý ECG, suy luận và FastAPI endpoints."""

import numpy as np
from fastapi.testclient import TestClient

from application.database import create_all_tables
from application import database
from application.config import Config
from application.models.model_user import User
from application.models import DeviceAssignment, EdgeNode, MonitoringSession, WearableDevice
from application.models.base import utcnow
from datetime import timedelta
from application.services.auth_service import hash_password
from application.server import create_app
from application.services.alert_service import evaluate_anomaly
from application.services.ecg_inference_service import ECGInferenceEngine
from application.services.ecg_signal_service import analyze_window
from jobs.wearable_simulator import generate_synthetic_beat


def _make_ecg_window(beat_types, fs=360):
    chunks = [generate_synthetic_beat(fs=fs, beat_type=bt, duration_s=0.8) for bt in beat_types]
    return np.concatenate(chunks).tolist()


def test_signal_preprocessing_and_r_peak_detection():
    raw = _make_ecg_window(["N", "N", "N", "N"], fs=360)
    res = analyze_window(raw, fs=360)
    assert len(res["r_peaks"]) >= 3
    assert res["bpm"] is not None
    assert 60.0 <= res["bpm"] <= 95.0
    assert len(res["beats"]) >= 2


def test_inference_detects_pvc_anomaly():
    raw = _make_ecg_window(["N", "V", "N", "V"], fs=360)
    res = analyze_window(raw, fs=360)
    engine = ECGInferenceEngine(model_path="/nonexistent/ecg_cnn.onnx")
    preds, inf_ms = engine.predict_beats(res["beats"], r_peaks=res["valid_peaks"], fs=360)
    assert len(preds) > 0
    assert inf_ms >= 0.0
    anomaly = evaluate_anomaly(preds, res["bpm"])
    assert anomaly is not None
    assert anomaly["beat_class"] in ("V", "S", "Q")


def test_fastapi_endpoints_end_to_end(tmp_path, monkeypatch):
    monkeypatch.setattr(Config, "ECG_STORAGE_PATH", str(tmp_path / "segments"))
    db_file = tmp_path / "test_ecg.db"
    test_app = create_app(database_uri=f"sqlite:///{db_file}")
    create_all_tables()
    client = TestClient(test_app)
    with database.SessionLocal() as db:
        db.add_all([
            User(username="monitor", full_name="Doctor", password_hash=hash_password("monitor123"), role="monitor"),
            User(username="admin", full_name="Admin", password_hash=hash_password("admin123"), role="admin"),
        ])
        db.commit()
    token = client.post("/api/v1/auth/login", json={"username": "monitor", "password": "monitor123"}).json()["access_token"]
    client.headers["Authorization"] = f"Bearer {token}"
    client.headers["X-Edge-API-Key"] = Config.EDGE_API_KEY

    assert client.get("/healthcheck").text == "OK"

    # Tạo bệnh nhân
    p_resp = client.post(
        "/api/v1/wearers",
        json={"patient_code": "BN-TEST-01", "full_name": "Tran Van B", "age": 60},
    )
    assert p_resp.status_code == 201
    patient_id = p_resp.json()["id"]
    with database.SessionLocal() as db:
        edge = EdgeNode(node_code=Config.EDGE_NODE_ID, name="Test Edge")
        db.add(edge); db.flush()
        device = WearableDevice(device_code="WEAR-ECG-01", name="Test Wearable", patient_id=patient_id, edge_node_id=edge.id)
        db.add(device); db.flush()
        doctor = db.query(User).filter_by(username="monitor").one()
        assignment = DeviceAssignment(device_id=device.id, patient_id=patient_id, doctor_id=doctor.id, assigned_at=utcnow()-timedelta(minutes=10))
        db.add(assignment); db.flush()
        session = MonitoringSession(device_id=device.id, edge_node_id=edge.id, patient_id=patient_id, assignment_id=assignment.id, started_at=utcnow()-timedelta(minutes=5))
        db.add(session); db.commit()
        canonical = {"schema_version": 1, "session_id": session.id, "sequence": 0, "sampled_at": (utcnow()-timedelta(minutes=1)).isoformat(), "source": "synthetic", "sample_rate_hz": 360, "unit": "mV"}

    # Gửi cảnh báo từ Edge Node
    a_resp = client.post(
        "/api/v1/edge/alerts",
        json={
            **canonical, "event_id": "pipeline-alert",
            "device_code": "WEAR-ECG-01",
            "edge_node_code": "edge-node-01",
            "patient_id": patient_id,
            "beat_class": "V",
            "anomaly_type": "Ngoại tâm thu thất (PVC)",
            "severity": "critical",
            "confidence": 0.94,
            "bpm": 112.0,
            "edge_inference_ms": 2.1,
            "end_to_end_latency_ms": 14.5,
            "waveform": [0.1, 0.2, -1.2, 0.3],
        },
    )
    assert a_resp.status_code == 201
    alert_id = a_resp.json()["id"]

    # Gửi metric Edge & Cloud-only rồi kiểm tra benchmark summary
    m_resp = client.post(
        "/api/v1/edge/metrics",
        json={
            **canonical, "event_id": "pipeline-metric",
            "edge_node_code": "edge-node-01",
            "device_code": "WEAR-ECG-01",
            "processing_mode": "edge",
            "total_beats": 6,
            "abnormal_beats": 1,
            "raw_bytes_received": 15000,
            "cloud_bytes_sent": 1500,
            "avg_inference_ms": 2.0,
            "avg_end_to_end_ms": 12.0,
        },
    )
    assert m_resp.status_code == 201

    # Xác nhận cảnh báo (ACK)
    ack_resp = client.patch(f"/api/v1/alerts/{alert_id}/ack", json={"status": "acknowledged"})
    assert ack_resp.status_code == 200
    assert ack_resp.json()["status"] == "acknowledged"

    token = client.post("/api/v1/auth/login", json={"username": "admin", "password": "admin123"}).json()["access_token"]
    bench = client.get("/api/v1/benchmark/summary", headers={"Authorization": f"Bearer {token}"}).json()
    assert bench["evidence_class"] == "runtime_telemetry_not_controlled_experiment"
    assert "total_alerts" not in bench and "critical_alerts" not in bench
    assert bench["modes"]["edge"]["bandwidth_saved_pct"] is None
    assert bench["modes"]["edge"]["raw_bytes"] == 15000
