"""Canonical ingest, original ownership and real private segment regressions."""
import json
from datetime import timedelta

import numpy as np
import pytest
from fastapi.testclient import TestClient

from application import database
from application.config import Config
from application.database import create_all_tables
from application.models import DeviceAssignment, EdgeNode, ECGAlert, ECGIngestEvent, ECGSegment, MonitoringSession, Wearer, WearerAccess, User, WearableDevice
from application.models.base import utcnow
from application.server import create_app
from application.services.auth_service import create_access_token
from application.services.ecg_ingest_service import _limits


@pytest.fixture
def ingest(tmp_path, monkeypatch):
    _limits.clear()
    monkeypatch.setattr(Config, "ECG_STORAGE_PATH", str(tmp_path / "segments"), raising=False)
    app = create_app(database_uri=f"sqlite:///{tmp_path / 'ingest.db'}")
    create_all_tables()
    client = TestClient(app)
    with database.SessionLocal() as db:
        doctor = User(username="ingest-doctor", full_name="Doctor", password_hash="unused", role="monitor")
        relative = User(username="ingest-relative", full_name="Relative", password_hash="unused", role="viewer")
        admin = User(username="ingest-admin", full_name="Admin", password_hash="unused", role="admin")
        db.add_all([doctor, relative, admin]); db.flush()
        patient = Wearer(patient_code="INGEST-1", full_name="Original", assigned_doctor_id=doctor.id)
        other = Wearer(patient_code="INGEST-2", full_name="Other")
        edge = EdgeNode(node_code=Config.EDGE_NODE_ID, name="Edge")
        db.add_all([patient, other, edge]); db.flush()
        device = WearableDevice(device_code="INGEST-WEAR", name="Wear", patient_id=patient.id, edge_node_id=edge.id)
        db.add(device); db.flush()
        assignment = DeviceAssignment(device_id=device.id, patient_id=patient.id, doctor_id=doctor.id, assigned_at=utcnow()-timedelta(hours=2))
        db.add(assignment); db.flush()
        session = MonitoringSession(patient_id=patient.id, device_id=device.id, edge_node_id=edge.id, assignment_id=assignment.id, started_at=utcnow()-timedelta(hours=1))
        db.add_all([session, WearerAccess(user_id=relative.id, patient_id=patient.id, access_level="viewer")]); db.commit()
        context = {"patient_id": patient.id, "other_id": other.id, "session_id": session.id, "device_id": device.id, "assignment_id": assignment.id, "edge_id": edge.id}
        for user in (doctor, relative, admin):
            context[user.role] = {"Authorization": "Bearer " + create_access_token(user)}
    context["client"] = client
    context["payload"] = {"schema_version": 1, "event_id": "window-1", "session_id": context["session_id"], "device_code": "INGEST-WEAR", "edge_node_code": Config.EDGE_NODE_ID, "sequence": 0, "sampled_at": (utcnow()-timedelta(minutes=5)).isoformat(), "sample_rate_hz": 360, "unit": "mV", "source": "synthetic"}
    client.headers["X-Edge-API-Key"] = Config.EDGE_API_KEY
    return context


def test_canonical_window_roundtrip_scope_and_idempotency(ingest):
    c, p = ingest["client"], ingest["payload"]
    samples = np.linspace(-1, 1, 1080).tolist()
    body = {**p, "samples": samples, "r_peaks": [100, 500], "model_version": "heuristic_v1"}
    first = c.post("/api/v1/edge/ecg-segments", json=body)
    assert first.status_code == 201, first.text
    segment = first.json()
    assert "file_ref" not in segment and "checksum" not in segment
    assert c.post("/api/v1/edge/ecg-segments", json={**body, "synced_from_offline": True}).json() == segment
    assert c.post("/api/v1/edge/ecg-segments", json={**body, "samples": [0.] * 1080}).status_code == 409
    assert c.post("/api/v1/edge/ecg-segments", json={**body, "event_id": "different"}).status_code == 409
    for role in ("monitor", "viewer"):
        headers = ingest[role]
        assert c.get("/api/v1/ecg-segments", headers=headers).json()["num_results"] == 1
        data = c.get(f"/api/v1/ecg-segments/{segment['id']}/waveform", headers=headers).json()
        assert data["samples"] == np.asarray(samples, dtype="<f4").tolist()
        assert data["r_peaks"] == [100, 500]
        assert data["actual_start_at"].endswith("+00:00")
        assert c.get(f"/api/v1/ecg-segments/{segment['id']}/download", headers=headers).content == np.asarray(samples, dtype="<f4").tobytes()
    assert c.get(f"/api/v1/ecg-segments/{segment['id']}", headers=ingest["admin"]).status_code == 403
    with database.SessionLocal() as db:
        assert db.query(ECGIngestEvent).count() == db.query(ECGSegment).count() == 1
        admin = db.query(User).filter_by(username="ingest-admin").one()
        db.add(WearerAccess(user_id=admin.id, patient_id=ingest["patient_id"], access_level="monitor"))
        db.commit()
    assert c.get(f"/api/v1/ecg-segments/{segment['id']}/waveform", headers=ingest["admin"]).status_code == 200


@pytest.mark.parametrize("change", [{"sequence": -1}, {"sample_rate_hz": 250}, {"unit": "V"}, {"sampled_at": "2026-01-01T00:00:00"}, {"patient_id": "spoof"}, {"source": "mitbih"}, {"samples": [1.] * 10801}, {"r_peaks": [1080]}, {"session_id": "wrong"}])
def test_invalid_ingest_boundaries(ingest, change):
    body = {**ingest["payload"], "samples": [0.] * 1080, **change}
    assert ingest["client"].post("/api/v1/edge/ecg-segments", json=body).status_code in (403, 409, 422)


def test_nonfinite_size_missing_identity_and_key(ingest):
    c, p = ingest["client"], ingest["payload"]
    assert c.post("/api/v1/edge/metrics", json={"device_code": "INGEST-WEAR"}).status_code == 422
    for value in (float("nan"), float("inf")):
        response = c.post("/api/v1/edge/ecg-segments", content=json.dumps({**p, "samples": [value] * 360}), headers={"Content-Type": "application/json"})
        assert response.status_code == 422
    assert c.post("/api/v1/edge/ecg-segments", content=b" " * (1024 * 1024 + 1)).status_code == 413
    assert c.post("/api/v1/edge/ecg-segments", json={}, headers={"X-Edge-API-Key": "wrong"}).status_code == 401


def test_delayed_original_session_and_whole_interval(ingest):
    with database.SessionLocal() as db:
        session = db.get(MonitoringSession, ingest["session_id"])
        end = utcnow()-timedelta(minutes=1)
        session.ended_at, session.status = end, "completed"
        db.get(DeviceAssignment, ingest["assignment_id"]).returned_at = end
        device = db.get(WearableDevice, ingest["device_id"])
        device.patient_id, device.status = ingest["other_id"], "offline"
        db.commit()
    body = {**ingest["payload"], "beat_class": "V", "anomaly_type": "PVC", "waveform": [0.] * 1080}
    response = ingest["client"].post("/api/v1/edge/alerts", json=body)
    assert response.status_code == 201, response.text
    assert response.json()["patient_id"] == ingest["patient_id"]
    with database.SessionLocal() as db:
        assert db.get(WearableDevice, ingest["device_id"]).status == "offline"
    body.update(event_id="after-close", sequence=1, sampled_at=(end-timedelta(seconds=1)).isoformat())
    assert ingest["client"].post("/api/v1/edge/alerts", json=body).status_code == 422


def test_snapshot_truthful_coverage_and_missing_file(ingest):
    from application.services.ecg_segment_service import request_snapshot, mark_snapshot_missing, segment_metadata
    event_time = utcnow()-timedelta(minutes=4)
    with database.SessionLocal() as db:
        pending = request_snapshot(db, ingest["patient_id"], ingest["session_id"], event_time)
        db.commit()
        assert pending.state == "pending"
        assert (pending.requested_end_at-pending.requested_start_at).total_seconds() == 20
        mark_snapshot_missing(pending, "source_unavailable")
        db.commit()
        assert segment_metadata(pending)["state"] == "missing"
    body = {**ingest["payload"], "samples": [0.25] * 7200, "sampled_at": (event_time-timedelta(seconds=10)).isoformat()}
    response = ingest["client"].post("/api/v1/edge/ecg-segments", json=body)
    assert response.status_code == 201
    with database.SessionLocal() as db:
        ready = request_snapshot(db, ingest["patient_id"], ingest["session_id"], event_time)
        db.commit()
        assert ready.state == "ready" and ready.sample_count == 7200
        path = __import__("pathlib").Path(Config.ECG_STORAGE_PATH) / ready.file_ref
        path.unlink()
        ready_id = ready.id
    assert ingest["client"].get(f"/api/v1/ecg-segments/{ready_id}/waveform", headers=ingest["monitor"]).status_code == 409


def test_atomic_rollback_removes_files_and_durable_effects(ingest, monkeypatch):
    from pathlib import Path
    from sqlalchemy.orm import Session
    from application.models import AlertNotification, AuditLog
    from application.extensions import realtime_hub
    calls = []
    async def broadcast(payload):
        calls.append(payload)
    monkeypatch.setattr(realtime_hub, "broadcast", broadcast)
    def fail_commit(self):
        raise RuntimeError("synthetic commit failure")
    monkeypatch.setattr(Session, "commit", fail_commit)
    body = {**ingest["payload"], "beat_class": "V", "anomaly_type": "PVC", "waveform": [0.] * 360}
    with pytest.raises(RuntimeError, match="synthetic commit failure"):
        ingest["client"].post("/api/v1/edge/alerts", json=body)
    assert not list(Path(Config.ECG_STORAGE_PATH).glob("*"))
    with database.SessionLocal() as db:
        for model in (ECGAlert, ECGIngestEvent, ECGSegment, AlertNotification, AuditLog):
            assert db.query(model).count() == 0
    assert calls == []


def test_new_storage_ancestors_synced_before_metadata_commit(ingest, monkeypatch):
    import os
    import stat
    from pathlib import Path
    from sqlalchemy.orm import Session
    root = Path(Config.ECG_STORAGE_PATH) / "nested"
    monkeypatch.setattr(Config, "ECG_STORAGE_PATH", str(root))
    original_fsync, original_commit = os.fsync, Session.commit
    synced = set()
    def record_fsync(fd):
        info = os.fstat(fd)
        if stat.S_ISDIR(info.st_mode):
            synced.add((info.st_dev, info.st_ino))
        return original_fsync(fd)
    def checked_commit(db):
        for directory in (root, root.parent, root.parent.parent):
            info = directory.stat()
            assert (info.st_dev, info.st_ino) in synced
        assert len(list(root.glob("*.f32"))) == 1
        return original_commit(db)
    monkeypatch.setattr(os, "fsync", record_fsync)
    monkeypatch.setattr(Session, "commit", checked_commit)
    body = {**ingest["payload"], "samples": [.1] * 360}
    assert ingest["client"].post("/api/v1/edge/ecg-segments", json=body).status_code == 201


def test_alert_retry_no_provider_audit_notification_or_broadcast_repeat(ingest, monkeypatch):
    from application.extensions import realtime_hub
    from application.models import AlertNotification, AuditLog
    import application.services.notification_service as notifications
    calls = []
    async def broadcast(payload):
        calls.append(payload)
    def forbidden(*args, **kwargs):
        pytest.fail("Provider dispatch during ingest")
    monkeypatch.setattr(realtime_hub, "broadcast", broadcast)
    monkeypatch.setattr(notifications, "dispatch_alert_notifications", forbidden)
    body = {**ingest["payload"], "beat_class": "V", "anomaly_type": "PVC", "sqi_score": .1, "waveform": [0.] * 360}
    first = ingest["client"].post("/api/v1/edge/alerts", json=body)
    assert first.status_code == 201
    assert first.json()["beat_class"] == "POOR_SIGNAL" and first.json()["severity"] == "info"
    assert ingest["client"].post("/api/v1/edge/alerts", json={**body, "synced_from_offline": True}).json() == first.json()
    assert len(calls) == 1
    assert calls[0]["data"]["patient_id"] == ingest["patient_id"]
    assert calls[0]["data"]["session_id"] == ingest["session_id"]
    with database.SessionLocal() as db:
        assert db.query(AlertNotification).count() == db.query(AuditLog).count() == 1
        assert db.query(AlertNotification).one().status == "pending"


def test_node_keys_source_mapping_preview_and_rate_limit(ingest, monkeypatch):
    c, p = ingest["client"], ingest["payload"]
    with database.SessionLocal() as db:
        second = EdgeNode(node_code="other-node", name="Other", api_key="synthetic-node-test-key")
        db.add(second)
        db.get(EdgeNode, ingest["edge_id"]).api_key = "synthetic-original-test-key"
        db.commit()
    body = {**p, "samples": [0.] * 360}
    assert c.post("/api/v1/edge/ecg-segments", json=body).status_code == 403
    own = {"X-Edge-API-Key": "synthetic-original-test-key"}
    assert c.post("/api/v1/edge/ecg-segments", json=body, headers=own).status_code == 201
    assert c.post("/api/v1/edge/ecg-segments", json={**body, "event_id": "bad-node", "edge_node_code": "other-node"}, headers=own).status_code == 403
    assert c.post("/api/v1/edge/ecg-segments", json={**body, "event_id": "bad-node", "edge_node_code": "other-node"}, headers={"X-Edge-API-Key": "synthetic-node-test-key"}).status_code == 403
    preview = {**p, "waveform_preview": [0.2] * 360}
    assert c.post("/api/v1/edge/live-preview", json={**preview, "patient_id": ingest["other_id"]}, headers=own).status_code == 403
    assert c.post("/api/v1/edge/live-preview", json=preview, headers=own).status_code == 200
    _limits.clear()
    monkeypatch.setattr(Config, "INGEST_REQUESTS_PER_MINUTE", 1)
    assert c.post("/api/v1/edge/ecg-segments", json=body, headers=own).status_code == 201
    assert c.post("/api/v1/edge/ecg-segments", json=body, headers=own).status_code == 429


def test_snapshot_manifest_requires_matching_node_and_full_fulfillment(ingest):
    from application.services.ecg_segment_service import request_snapshot
    event_time = utcnow()-timedelta(minutes=4)
    with database.SessionLocal() as db:
        snapshot = request_snapshot(db, ingest["patient_id"], ingest["session_id"], event_time)
        db.commit()
        snapshot_id = snapshot.id
    c, p = ingest["client"], ingest["payload"]
    manifest = c.get(f"/api/v1/edge/snapshot-requests/{Config.EDGE_NODE_ID}")
    assert manifest.status_code == 200 and manifest.json()["objects"][0]["id"] == snapshot_id
    assert c.get("/api/v1/edge/snapshot-requests/other-node").status_code == 403
    body = {**p, "snapshot_request_id": snapshot_id, "sampled_at": (event_time-timedelta(seconds=10)).isoformat(), "samples": [.1] * 1080}
    assert c.post("/api/v1/edge/ecg-segments", json=body).status_code == 422
    body["samples"] = [.1] * 7200
    response = c.post("/api/v1/edge/ecg-segments", json=body)
    assert response.status_code == 201, response.text
    assert response.json()["id"] == snapshot_id and response.json()["state"] == "ready"
    assert c.post("/api/v1/edge/ecg-segments", json=body).json() == response.json()
    assert c.get(f"/api/v1/edge/snapshot-requests/{Config.EDGE_NODE_ID}").json()["objects"] == []


def test_cloud_raw_original_thresholds_fallback_and_atomic_retry(ingest, monkeypatch):
    import application.services.ecg_signal_service as signal
    import application.services.ecg_inference_service as inference
    from application.models import AlertNotification, EdgeMetric
    calls = []
    def analyze(samples, fs):
        calls.append("analyze")
        return {"beats": [], "valid_peaks": [], "r_peaks": [], "bpm": 80, "sqi_score": .9, "sqi_status": "good", "hrv": {}}
    class Engine:
        backend = "heuristic_fallback"
        model_version = "heuristic_v1"
        def predict_beats(self, *args, **kwargs):
            return [], .1
    monkeypatch.setattr(signal, "analyze_window", analyze)
    monkeypatch.setattr(inference, "get_inference_engine", lambda: Engine())
    with database.SessionLocal() as db:
        db.get(Wearer, ingest["patient_id"]).bpm_high_threshold = 75
        db.commit()
    body = {**ingest["payload"], "samples": [.1] * 1080}
    response = ingest["client"].post("/api/v1/cloud/raw-ecg", json=body)
    assert response.status_code == 200, response.text
    assert response.json()["alert"]["beat_class"] == "TACHY"
    assert response.json()["model_backend"] == "unspecified"
    assert ingest["client"].post("/api/v1/cloud/raw-ecg", json=body).json() == response.json()
    assert calls == ["analyze"]
    with database.SessionLocal() as db:
        assert db.query(ECGIngestEvent).count() == db.query(ECGSegment).count() == db.query(ECGAlert).count() == db.query(EdgeMetric).count() == db.query(AlertNotification).count() == 1


def test_sequence_streams_gaps_out_of_order_and_file_integrity(ingest):
    from pathlib import Path
    c, p = ingest["client"], ingest["payload"]
    for sequence, status in ((3, "first"), (5, "gap"), (4, "out_of_order")):
        response = c.post("/api/v1/edge/metrics", json={**p, "event_id": f"metric-{sequence}", "sequence": sequence})
        assert response.status_code == 201 and response.json()["sequence_status"] == status
    # Same source window sequence across alert and metric streams remains distinct.
    response = c.post("/api/v1/edge/alerts", json={**p, "event_id": "alert-3", "sequence": 3, "beat_class": "V", "anomaly_type": "PVC", "waveform": [.2] * 360})
    assert response.status_code == 201
    segment_id = response.json()["segment_id"]
    with database.SessionLocal() as db:
        row = db.get(ECGSegment, segment_id)
        path = Path(Config.ECG_STORAGE_PATH) / row.file_ref
        path.write_bytes(b"x" * row.size_bytes)
    assert c.get(f"/api/v1/ecg-segments/{segment_id}/download", headers=ingest["viewer"]).status_code == 409


def test_fractional_grid_snapshot_contains_real_samples_without_resampling(ingest):
    from application.services.ecg_segment_service import request_snapshot
    start = utcnow()-timedelta(minutes=5)
    values = np.linspace(-1, 1, 7560).tolist()
    body = {**ingest["payload"], "samples": values, "sampled_at": start.isoformat(), "r_peaks": [200, 4000]}
    assert ingest["client"].post("/api/v1/edge/ecg-segments", json=body).status_code == 201
    event_time = start+timedelta(seconds=10, microseconds=1000)
    with database.SessionLocal() as db:
        snapshot = request_snapshot(db, ingest["patient_id"], ingest["session_id"], event_time)
        db.commit()
        assert snapshot.state == "ready" and snapshot.sample_count == 7201
        assert snapshot.actual_start_at <= snapshot.requested_start_at
        assert snapshot.actual_end_at >= snapshot.requested_end_at
        snapshot_id = snapshot.id
    data = ingest["client"].get(f"/api/v1/ecg-segments/{snapshot_id}/waveform", headers=ingest["monitor"]).json()
    assert data["samples"] == np.asarray(values[:7201], dtype="<f4").tolist()
    assert data["r_peaks"] == [200, 4000]


def test_short_alert_cannot_fill_snapshot_missing_decision_idempotent(ingest):
    from application.services.ecg_segment_service import request_snapshot
    c, p = ingest["client"], ingest["payload"]
    event_time = utcnow()-timedelta(minutes=4)
    body = {**p, "beat_class": "V", "anomaly_type": "PVC", "waveform": [0.] * 1080, "sampled_at": (event_time-timedelta(seconds=1)).isoformat()}
    assert c.post("/api/v1/edge/alerts", json=body).status_code == 201
    with database.SessionLocal() as db:
        snapshot = request_snapshot(db, ingest["patient_id"], ingest["session_id"], event_time)
        db.commit()
        assert snapshot.state == "pending" and snapshot.sample_count == 0
        snapshot_id = snapshot.id
    url = f"/api/v1/edge/snapshot-requests/{snapshot_id}/missing"
    decision = {"edge_node_code": Config.EDGE_NODE_ID, "reason": "retention_expired"}
    assert c.post(url, json={**decision, "edge_node_code": "other-node"}).status_code == 403
    first = c.post(url, json=decision)
    assert first.status_code == 200 and first.json()["state"] == "missing"
    assert c.post(url, json=decision).json() == first.json()
    assert c.post(url, json={**decision, "reason": "source_unavailable"}).status_code == 409


def test_time_and_amplitude_validation_and_cross_patient_list(ingest):
    c, p = ingest["client"], ingest["payload"]
    for change in ({"sampled_at": (utcnow()+timedelta(minutes=6)).isoformat()}, {"sampled_at": utcnow().timestamp()}, {"samples": [1e100] * 360}, {"schema_version": True}, {"sampled_at": "2020-01-01T00:00:00Z"}):
        assert c.post("/api/v1/edge/ecg-segments", json={**p, "samples": [0.] * 360, **change}).status_code == 422
    assert c.get("/api/v1/ecg-segments", params={"patient_id": ingest["other_id"]}, headers=ingest["viewer"]).status_code == 403
    assert c.get("/api/v1/ecg-segments", params={"limit": 101}, headers=ingest["monitor"]).status_code == 422


def test_containing_snapshot_fulfillment_and_ready_cannot_be_marked_missing(ingest):
    from application.services.ecg_segment_service import request_snapshot
    start = utcnow()-timedelta(minutes=5)
    event_time = start+timedelta(seconds=10, microseconds=1000)
    with database.SessionLocal() as db:
        snapshot = request_snapshot(db, ingest["patient_id"], ingest["session_id"], event_time)
        db.commit()
        snapshot_id = snapshot.id
    body = {**ingest["payload"], "samples": [.2] * 7201, "sampled_at": start.isoformat(), "snapshot_request_id": snapshot_id}
    c = ingest["client"]
    response = c.post("/api/v1/edge/ecg-segments", json=body)
    assert response.status_code == 201
    assert response.json()["requested_start_at"] != response.json()["actual_start_at"]
    assert response.json()["event_id"] == c.get(f"/api/v1/ecg-segments/{snapshot_id}", headers=ingest["monitor"]).json()["event_id"]
    assert c.post(f"/api/v1/edge/snapshot-requests/{snapshot_id}/missing", json={"edge_node_code": Config.EDGE_NODE_ID, "reason": "source_unavailable"}).status_code == 409


@pytest.mark.parametrize("sampled_at", ["9999-12-31T23:59:59Z", "9999-12-31T23:59:59-23:59", "0001-01-01T00:00:00+23:59"])
def test_timestamp_extremes_reject_422_without_arithmetic_failure(ingest, sampled_at):
    body = {**ingest["payload"], "sampled_at": sampled_at, "samples": [.1] * 360}
    assert ingest["client"].post("/api/v1/edge/ecg-segments", json=body).status_code == 422


@pytest.mark.parametrize("storage_exists", [False, True])
def test_directory_fsync_failure_rolls_back_without_ack_or_file(ingest, monkeypatch, storage_exists):
    import os
    import stat
    from pathlib import Path
    from application.models import AlertNotification, AuditLog
    root = Path(Config.ECG_STORAGE_PATH)
    if storage_exists:
        root.mkdir()
    original_fsync = os.fsync
    synced_directories = []
    def failing_directory_fsync(fd):
        if stat.S_ISDIR(os.fstat(fd).st_mode):
            synced_directories.append(True)
            raise OSError("synthetic directory sync failure")
        return original_fsync(fd)
    monkeypatch.setattr(os, "fsync", failing_directory_fsync)
    body = {**ingest["payload"], "beat_class": "V", "anomaly_type": "PVC", "waveform": [.1] * 360}
    with pytest.raises(OSError, match="synthetic directory sync failure"):
        ingest["client"].post("/api/v1/edge/alerts", json=body)
    assert synced_directories and not list(root.glob("*.f32")) and not list(root.glob(".pending-*"))
    with database.SessionLocal() as db:
        for model in (ECGAlert, ECGIngestEvent, ECGSegment, AlertNotification, AuditLog):
            assert db.query(model).count() == 0
    monkeypatch.setattr(os, "fsync", original_fsync)
    assert ingest["client"].post("/api/v1/edge/alerts", json=body).status_code == 201
    assert len(list(root.glob("*.f32"))) == 1
