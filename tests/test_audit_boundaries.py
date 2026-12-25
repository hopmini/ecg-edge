import pytest
from fastapi import HTTPException

from application import database
from application.models.model_user import AuditLog, WearerAccess, User
from application.services.auth_service import verify_edge_api_key
from tests.test_auth_rbac import _setup_app
from tests.test_identity_security import _clinical_data, _headers


def test_historical_and_new_clinical_audits_redact_values(tmp_path):
    client = _setup_app(tmp_path)
    p1, _, alert_id, _ = _clinical_data()
    admin, doctor = (_headers(client, role) for role in ("admin", "monitor"))
    marker, contact = "SYNTHETIC-CLINICAL-MARKER", "synthetic-contact@example.test"
    with database.SessionLocal() as db:
        db.add(AuditLog(actor_username="monitor", actor_role="monitor", action="patient.update", resource_type="wearer", resource_id=p1,
                        detail=marker, metadata_json={"medical_notes": marker, "emergency_contact": contact, "changed_fields": [marker, "medical_notes"]}))
        db.commit()
    assert client.patch(f"/api/v1/wearers/{p1}", headers=doctor, json={"emergency_contact": contact}).status_code == 422
    response = client.patch(f"/api/v1/wearers/{p1}", headers=doctor, json={"medical_notes": marker})
    assert response.status_code == 200
    response = client.patch(f"/api/v1/alerts/{alert_id}/ack", headers=doctor, json={"note": marker, "clinical_feedback": "false_positive"})
    assert response.status_code == 200
    assert client.get(f"/api/v1/wearers/{p1}", headers=admin).status_code == 403
    response = client.get("/api/v1/audit-logs", headers=admin)
    assert response.status_code == 200
    assert all(value not in response.text for value in (marker, contact, "false_positive"))
    rows = response.json()["objects"]
    assert any(row["action"] == "auth.login" and row["detail"] for row in rows)
    assert any(row["resource_id"] == p1 and row["action"] == "patient.update" for row in rows)
    with database.SessionLocal() as db:
        for row in db.query(AuditLog).filter(AuditLog.resource_type.in_(["wearer", "ecg_alert"])).all():
            if row.detail == marker:  # Historical rows stay intact in storage.
                continue
            assert all(value not in str(row.to_dict()) for value in (marker, contact, "false_positive"))


def test_unicode_wrong_edge_key_is_unauthorized():
    with pytest.raises(HTTPException) as exc:
        verify_edge_api_key("é")
    assert exc.value.status_code == 401


def test_grant_reactivation_audited_once_without_duplicate(tmp_path):
    client = _setup_app(tmp_path)
    admin = _headers(client, "admin")
    with database.SessionLocal() as db:
        grant = db.query(WearerAccess).one()
        grant.deleted = True
        grant_id, user_id, patient_id = grant.id, grant.user_id, grant.patient_id
        db.commit()
    response = client.post("/api/v1/admin/wearer-access", headers=admin, json={"user_id": user_id, "patient_id": patient_id})
    assert response.status_code == 201 and response.json()["id"] == grant_id
    with database.SessionLocal() as db:
        assert db.query(WearerAccess).count() == 1
        assert not db.query(WearerAccess).one().deleted
        audit = db.query(AuditLog).filter_by(resource_type="patient_access", resource_id=grant_id).one()
        assert audit.action == "admin.assign_access" and audit.actor_role == "admin"
