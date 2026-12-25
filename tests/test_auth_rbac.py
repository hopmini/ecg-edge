"""Integration tests cho JWT Auth, phân quyền RBAC (admin/monitor/relative), Edge API Key và Audit Logs."""

from fastapi.testclient import TestClient

from application import database as db_module
from application.database import create_all_tables
from application.models.model_wearer import Wearer
from application.models.model_user import WearerAccess, User
from application.server import create_app
from application.services.auth_service import hash_password
from application.config import Config
from application.models.model_device import EdgeNode


def _setup_app(tmp_path):
    app = create_app(database_uri=f"sqlite:///{tmp_path / 'auth_test.db'}")
    create_all_tables()
    db = db_module.SessionLocal()
    try:
        admin = User(username="admin", full_name="Admin", password_hash=hash_password("admin123"), role="admin")
        doc = User(username="monitor", full_name="Dr. A", password_hash=hash_password("monitor123"), role="monitor")
        rel = User(username="viewer", full_name="Rel", password_hash=hash_password("viewer123"), role="viewer")
        p1 = Wearer(patient_code="BN-001", full_name="Benh nhan 1")
        p2 = Wearer(patient_code="BN-002", full_name="Benh nhan 2")
        db.add_all([admin, doc, rel, p1, p2,
            EdgeNode(node_code=Config.EDGE_NODE_ID, name="Test node"),
            EdgeNode(node_code="other-node", name="Other node", api_key="auth-other-node-key")])
        db.flush()
        db.add(WearerAccess(user_id=rel.id, patient_id=p1.id))
        db.commit()
    finally:
        db.close()
    return TestClient(app)


def test_jwt_login_and_rbac_patient_scoping(tmp_path):
    client = _setup_app(tmp_path)

    # Relative đăng nhập -> chỉ thấy BN-001 và không được tạo bệnh nhân mới
    rel_login = client.post("/api/v1/auth/login", json={"username": "viewer", "password": "viewer123"})
    assert rel_login.status_code == 200
    rel_headers = {"Authorization": f"Bearer {rel_login.json()['access_token']}"}

    patients_rel = client.get("/api/v1/wearers", headers=rel_headers).json()
    assert patients_rel["num_results"] == 1
    assert patients_rel["objects"][0]["patient_code"] == "BN-001"

    forbidden = client.post(
        "/api/v1/wearers",
        json={"patient_code": "BN-999", "full_name": "Unauthorized"},
        headers=rel_headers,
    )
    assert forbidden.status_code == 403

    # Admin controls fleet and identity; clinical reads require explicit grant.
    adm_login = client.post("/api/v1/auth/login", json={"username": "admin", "password": "admin123"})
    adm_headers = {"Authorization": f"Bearer {adm_login.json()['access_token']}"}
    assert client.get("/api/v1/wearers", headers=adm_headers).json()["num_results"] == 0
    audits = client.get("/api/v1/audit-logs", headers=adm_headers)
    assert audits.status_code == 200
    assert audits.json()["num_results"] >= 2


def test_edge_api_key_rejects_invalid_header(tmp_path, monkeypatch):
    monkeypatch.setattr(Config, "EDGE_NODE_ID", "edge-node-01")
    monkeypatch.setattr(Config, "EDGE_API_KEY", "auth-synthetic-edge-key")
    client = _setup_app(tmp_path)
    bad = client.get("/api/v1/edge/config/edge-node-01", headers={"X-Edge-API-Key": "wrong-key"})
    assert bad.status_code == 401
    good = client.get("/api/v1/edge/config/edge-node-01", headers={"X-Edge-API-Key": Config.EDGE_API_KEY})
    assert good.status_code == 200
    assert client.get("/api/v1/edge/config/unknown", headers={"X-Edge-API-Key": Config.EDGE_API_KEY}).status_code == 404
    assert client.get("/api/v1/edge/config/other-node", headers={"X-Edge-API-Key": Config.EDGE_API_KEY}).status_code == 403
