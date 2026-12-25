"""Regression checks for identity, revocation and patient boundaries."""
import pytest
import asyncio
from starlette.websockets import WebSocketDisconnect

from tests.test_auth_rbac import _setup_app
from application import database
from application.models.model_wearer import Wearer
from application.models.model_user import WearerAccess, User
from application.models.model_ecg_alert import ECGAlert
from application.models.model_device import WearableDevice
from application.extensions import RealtimeHub
from application.services.auth_service import _failed_logins


@pytest.mark.parametrize("method,path", [
    ("get", "/api/v1/wearers"), ("get", "/api/v1/wearers/missing"),
    ("get", "/api/v1/wearers/missing/report"), ("get", "/api/v1/alerts"),
    ("get", "/api/v1/alerts/export/csv"), ("get", "/api/v1/devices"),
    ("get", "/api/v1/admin/overview"), ("get", "/api/v1/benchmark/summary"),
    ("get", "/api/v1/models"),
])
def test_private_requires_bearer(tmp_path, method, path):
    client = _setup_app(tmp_path)
    response = client.request(method, path, json={} if method == "post" else None)
    assert response.status_code == 401
    assert client.request(method, path, headers={"Authorization": "Bearer invalid"}).status_code == 401


def test_private_provisioning_and_revocation(tmp_path):
    client = _setup_app(tmp_path)
    body = {"username": "newpatient", "password": "wearer123", "full_name": "New Wearer"}
    assert client.post("/api/v1/auth/register", json=body).status_code == 404
    admin = _headers(client, "admin")
    assert client.post("/api/v1/admin/users", headers=admin, json={**body, "role": "wearer"}).status_code == 201
    assert client.post("/api/v1/admin/users", headers=admin, json={**body, "role": "wearer"}).status_code == 409
    token = client.post("/api/v1/auth/login", json={"username": body["username"], "password": body["password"]}).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    patients = client.get("/api/v1/wearers", headers=headers).json()["objects"]
    assert len(patients) == 1
    with database.SessionLocal() as db:
        other = db.query(Wearer).filter_by(patient_code="BN-001").one().id
    assert client.get(f"/api/v1/wearers/{other}", headers=headers).status_code == 403
    assert client.get(f"/api/v1/wearers/{patients[0]['id']}", headers=headers).status_code == 200
    assert client.patch(f"/api/v1/wearers/{patients[0]['id']}", json={"medical_notes": "change"}, headers=headers).status_code == 403
    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 200
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401


def test_missing_edge_key_rejected(tmp_path):
    client = _setup_app(tmp_path)
    assert client.get("/api/v1/edge/config/edge-node-01").status_code == 401
    for path in ("/api/v1/edge/alerts", "/api/v1/edge/metrics", "/api/v1/edge/live-preview", "/api/v1/cloud/raw-ecg"):
        assert client.post(path, json={}).status_code == 401
        assert client.post(path, json={}, headers={"X-Edge-API-Key": "invalid"}).status_code == 401


def test_anonymous_mutations_fail_before_body_validation(tmp_path):
    client = _setup_app(tmp_path)
    for method, path in (
        ("POST", "/api/v1/wearers"), ("PATCH", "/api/v1/wearers/missing"),
        ("DELETE", "/api/v1/wearers/missing"), ("PATCH", "/api/v1/alerts/missing/ack"),
        ("POST", "/api/v1/admin/users"), ("POST", "/api/v1/demo/inject"),
        ("POST", "/api/v1/ai/analyze"), ("POST", "/api/v1/benchmark/run"),
        ("POST", "/api/v1/devices"), ("POST", "/api/v1/edge-nodes"),
        ("POST", "/api/v1/models/missing/activate"),
    ):
        assert client.request(method, path, json={}).status_code == 401


def _headers(client, name):
    response = client.post("/api/v1/auth/login", json={"username": name, "password": f"{name}123"})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _clinical_data():
    with database.SessionLocal() as db:
        doc = db.query(User).filter_by(username="monitor").one()
        p1 = db.query(Wearer).filter_by(patient_code="BN-001").one()
        p2 = db.query(Wearer).filter_by(patient_code="BN-002").one()
        p1.assigned_doctor_id = doc.id
        a1 = ECGAlert(device_code="OWN-DEVICE", edge_node_code="edge-1", patient_id=p1.id, beat_class="V", anomaly_type="PVC", severity="critical", waveform_json=[1.0])
        a2 = ECGAlert(device_code="OTHER-DEVICE", edge_node_code="edge-2", patient_id=p2.id, beat_class="V", anomaly_type="PVC", severity="critical", waveform_json=[2.0])
        db.add_all([a1, a2, WearableDevice(device_code="OWN-DEVICE", name="Own", patient_id=p1.id), WearableDevice(device_code="OTHER-DEVICE", name="Other", patient_id=p2.id)])
        db.commit()
        return p1.id, p2.id, a1.id, a2.id


def test_clinical_boundaries_and_grants(tmp_path, monkeypatch):
    client = _setup_app(tmp_path)
    p1, p2, a1, a2 = _clinical_data()
    admin, doc, rel = (_headers(client, name) for name in ("admin", "monitor", "viewer"))
    for headers in (doc, rel):
        assert client.get("/api/v1/wearers", headers=headers).json()["num_results"] == 1
        assert client.get(f"/api/v1/wearers/{p1}/report", headers=headers).status_code == 200
        assert client.get(f"/api/v1/wearers/{p2}", headers=headers).status_code == 403
        assert client.get("/api/v1/wearers/missing", headers=headers).status_code == 404
        assert client.get(f"/api/v1/alerts/{a2}", headers=headers).status_code == 403
        assert client.get("/api/v1/alerts", headers=headers).json()["num_results"] == 1
        assert "OTHER-DEVICE" not in client.get("/api/v1/alerts/export/csv", headers=headers).text
        assert client.get("/api/v1/devices", headers=headers).json()["num_results"] == 1
        assert client.get("/api/v1/benchmark/summary", headers=headers).status_code == 403
    assert client.patch(f"/api/v1/alerts/{a1}/ack", json={}, headers=rel).status_code == 403
    assert client.patch(f"/api/v1/alerts/{a2}/ack", json={}, headers=doc).status_code == 403
    assert client.patch(f"/api/v1/alerts/{a1}/ack", json={}, headers=doc).status_code == 200
    assert client.get(f"/api/v1/wearers/{p1}", headers=admin).status_code == 403
    assert client.get("/api/v1/wearers", headers=admin).json()["num_results"] == 0
    assert client.get("/api/v1/audit-logs", headers=doc).status_code == 403
    with database.SessionLocal() as db:
        admin_id = db.query(User).filter_by(username="admin").one().id
        doc_id = db.query(User).filter_by(username="monitor").one().id
    grant = client.post("/api/v1/admin/wearer-access", json={"user_id": admin_id, "patient_id": p1, "access_level": "monitor"}, headers=admin)
    assert grant.status_code == 201
    assert client.get(f"/api/v1/wearers/{p1}", headers=admin).status_code == 200
    assert client.patch(f"/api/v1/alerts/{a1}/ack", json={}, headers=admin).status_code == 200
    assert client.delete(f"/api/v1/admin/wearer-access/{grant.json()['id']}", headers=admin).status_code == 200
    assert client.get(f"/api/v1/wearers/{p1}", headers=admin).status_code == 403
    assert client.post("/api/v1/admin/wearer-access", json={"user_id": doc_id, "patient_id": p2, "access_level": "viewer"}, headers=admin).status_code == 422
    grant2 = client.post("/api/v1/admin/wearer-access", json={"user_id": doc_id, "patient_id": p2, "access_level": "monitor"}, headers=admin)
    assert grant2.status_code == 201
    assert client.get(f"/api/v1/wearers/{p2}", headers=doc).status_code == 200


def test_password_lock_role_and_admin_guards(tmp_path):
    client = _setup_app(tmp_path)
    admin, doc = (_headers(client, name) for name in ("admin", "monitor"))
    with database.SessionLocal() as db:
        admin_id = db.query(User).filter_by(username="admin").one().id
        doc_id = db.query(User).filter_by(username="monitor").one().id
        assert "password_hash" not in db.query(User).first().to_dict()
    for body in ({"is_active": False}, {"role": "wearer"}):
        assert client.patch(f"/api/v1/admin/users/{admin_id}", json=body, headers=admin).status_code == 409
    assert client.delete(f"/api/v1/admin/users/{admin_id}", headers=admin).status_code == 409
    assert client.patch(f"/api/v1/admin/users/{doc_id}", json={"is_active": False}, headers=admin).status_code == 200
    assert client.get("/api/v1/auth/me", headers=doc).status_code == 401
    client.patch(f"/api/v1/admin/users/{doc_id}", json={"is_active": True}, headers=admin)
    assert client.get("/api/v1/auth/me", headers=doc).status_code == 401
    doc = _headers(client, "monitor")
    assert client.patch(f"/api/v1/admin/users/{doc_id}", json={"role": "viewer"}, headers=admin).status_code == 200
    assert client.get("/api/v1/auth/me", headers=doc).status_code == 401
    doc = _headers(client, "monitor")
    assert client.post("/api/v1/auth/change-password", json={"current_password": "wrong", "new_password": "new-password"}, headers=doc).status_code == 403
    assert client.post("/api/v1/auth/change-password", json={"current_password": "monitor123", "new_password": "new-password"}, headers=doc).status_code == 200
    assert client.get("/api/v1/auth/me", headers=doc).status_code == 401
    assert client.post("/api/v1/auth/login", json={"username": "monitor", "password": "new-password"}).status_code == 200
    new = client.post("/api/v1/admin/users", json={"username": "new-patient", "password": "password123", "full_name": "Wearer", "role": "wearer"}, headers=admin)
    assert new.status_code == 201
    with database.SessionLocal() as db:
        assert db.query(Wearer).filter_by(user_id=new.json()["id"]).count() == 1
    assert client.delete(f"/api/v1/admin/users/{doc_id}", headers=admin).status_code == 200
    assert client.get("/api/v1/auth/me", headers=doc).status_code == 401
    audits = client.get("/api/v1/audit-logs", headers=admin).text
    assert "password_hash" not in audits and "new-password" not in audits and admin["Authorization"][7:] not in audits


def test_registration_validation_and_throttle(tmp_path):
    client = _setup_app(tmp_path)
    for path in ("/api/v1/auth/register", "/api/v1/chatbot/ask", "/api/v1/sos", "/api/v1/symptoms", "/api/v1/ai/explain"):
        assert client.post(path, json={}).status_code == 404
    _failed_logins.clear()
    for _ in range(5):
        assert client.post("/api/v1/auth/login", json={"username": "missing", "password": "wrong"}).status_code == 401
    assert client.post("/api/v1/auth/login", json={"username": "missing", "password": "wrong"}).status_code == 429
    assert all("missing" not in key for key in _failed_logins)
    _failed_logins.clear()


def test_websocket_auth_isolation_and_revocation(tmp_path):
    client = _setup_app(tmp_path)
    p1, p2, _, _ = _clinical_data()
    rel = _headers(client, "viewer")
    token = rel["Authorization"][7:]
    with client.websocket_connect("/ws/ecg?token=" + token) as ws:
        ws.send_json({"type": "auth", "token": "invalid"})
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()
    with client.websocket_connect("/ws/ecg") as ws:
        ws.send_json({"type": "auth", "token": token})
        assert ws.receive_json() == {"type": "authenticated"}
    with client.websocket_connect("/ws/ecg", headers=rel) as ws:
        assert ws.receive_json() == {"type": "authenticated"}

    class Socket:
        def __init__(self):
            self.frames = []
            self.closed = None
        async def send_json(self, payload):
            self.frames.append(payload)
        async def close(self, code):
            self.closed = code

    async def check():
        hub, socket = RealtimeHub(), Socket()
        await hub.connect(socket, token)
        await hub.broadcast({"type": "alert", "data": {"patient_id": p2}})
        await hub.broadcast({"type": "metric", "data": {"patient_id": p1}})
        assert socket.frames == []
        own = {"type": "ecg_preview", "data": {"device_code": "OWN-DEVICE", "waveform_preview": [1]}}
        await hub.broadcast(own)
        assert socket.frames == [own]
        with database.SessionLocal() as db:
            grant = db.query(WearerAccess).one()
            grant.deleted = True
            db.commit()
        await hub.broadcast(own)
        assert socket.frames == [own]
        client.post("/api/v1/auth/logout", headers=rel)
        await hub.broadcast(own)
        assert socket.closed == 4401
        admin = _headers(client, "admin")
        operational = Socket()
        await hub.connect(operational, admin["Authorization"][7:])
        await hub.broadcast({"type": "metric", "data": {"avg_bpm": 90, "edge_cpu_pct": 5}})
        assert operational.frames == [{"type": "metric", "data": {"edge_cpu_pct": 5}}]
    asyncio.run(check())


def test_production_rejects_development_credentials(monkeypatch):
    from application.server import create_app
    from application.config import Config
    monkeypatch.setattr(Config, "ENVIRONMENT", "production")
    monkeypatch.setattr(Config, "JWT_SECRET_KEY", "ecg-thesis-jwt-secret-change-in-prod")
    with pytest.raises(RuntimeError, match="credentials"):
        create_app()
