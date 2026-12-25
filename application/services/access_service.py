"""Shared clinical scope: identity, assignment and explicit nondeleted grants."""
from fastapi import HTTPException
from sqlalchemy import or_

from application.models.model_wearer import Wearer
from application.models.model_user import WearerAccess


def scoped_patients(db, user, physician=False):
    grants = db.query(WearerAccess.patient_id).filter(
        WearerAccess.user_id == user.id, WearerAccess.deleted.is_(False),
    )
    if physician or user.role in ("monitor", "admin"):
        grants = grants.filter(WearerAccess.access_level == "monitor")
    elif user.role == "viewer":
        grants = grants.filter(WearerAccess.access_level == "viewer")
    else:
        grants = grants.filter(False)
    allowed = Wearer.id.in_(grants)
    if user.role == "monitor":
        allowed = or_(allowed, Wearer.assigned_doctor_id == user.id)
    elif user.role == "wearer" and not physician:
        allowed = Wearer.user_id == user.id
    return db.query(Wearer).filter(Wearer.deleted.is_(False), allowed)


def patient_ids(db, user):
    return scoped_patients(db, user).with_entities(Wearer.id)


def get_patient(db, user, patient_id, *, physician=False, mutate=False):
    patient = db.query(Wearer).filter(Wearer.id == patient_id, Wearer.deleted.is_(False)).first()
    if patient is None:
        raise HTTPException(404, "Wearer not found")
    if mutate and user.role not in ("admin", "monitor"):
        raise HTTPException(403, "Monitor role required")
    if not scoped_patients(db, user, physician=physician or mutate).filter(Wearer.id == patient_id).first():
        raise HTTPException(403, "Wearer access denied")
    return patient
