"""Cổng Quản trị Admin: quản lý tài khoản RBAC, gán quyền bệnh nhân & trạng thái dịch vụ."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from application.config import Config
from application.database import engine, get_db, redisdb
from application.models.model_ai_model import AIModel
from application.models.model_device import EdgeNode, WearableDevice
from application.models.model_ecg_alert import ECGAlert
from application.models.model_wearer import Wearer
from application.models.model_user import WearerAccess, User
from application.services.auth_service import hash_password, require_roles, write_audit_log
from application.services.ecg_inference_service import get_inference_engine

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


class AccountCreate(BaseModel):
    username: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str
    full_name: str = Field(min_length=1, max_length=255)
    email: Optional[str] = Field(default=None, max_length=255)
    role: str = "patient"

    @field_validator("password")
    @classmethod
    def password_bytes(cls, value):
        if not 8 <= len(value.encode("utf-8")) <= 72:
            raise ValueError("Password must contain 8–72 UTF-8 bytes")
        return value

    @field_validator("full_name", "email")
    @classmethod
    def nonblank(cls, value):
        if value is not None and not value.strip():
            raise ValueError("Value cannot be blank")
        return value



class AdminUserCreate(AccountCreate):
    role: str = "monitor"


class AdminUserToggle(BaseModel):
    is_active: Optional[bool] = None
    role: Optional[str] = None
    full_name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    email: Optional[str] = Field(default=None, max_length=255)
    password: Optional[str] = None


class AssignAccessBody(BaseModel):
    user_id: str
    patient_id: str
    access_level: str = "viewer"


def _commit_identity(db):
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Username, email or grant already exists")


def _protect_admin(db, user, admin, disabling):
    if not disabling:
        return
    if user.id == admin.id:
        raise HTTPException(409, "Cannot disable or demote current administrator")
    if user.role == "admin" and user.is_active:
        active = db.query(User).filter(User.role == "admin", User.is_active.is_(True), User.deleted.is_(False)).with_for_update().all()
        if len(active) <= 1:
            raise HTTPException(409, "Cannot remove last active administrator")


@router.get("/overview")
def get_admin_overview(db: Session = Depends(get_db)):
    """Tổng quan sức khỏe dịch vụ cho Landing Page & Cổng Quản trị Admin."""
    db_ok = False
    try:
        if engine is not None:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            db_ok = True
    except Exception:
        db_ok = False

    redis_ok = False
    try:
        if redisdb is not None and redisdb.ping():
            redis_ok = True
    except Exception:
        redis_ok = False

    inf = get_inference_engine()
    active_model = db.query(AIModel).filter(AIModel.is_active.is_(True), AIModel.deleted.is_(False)).first()

    return {
        "services": {
            "postgresql": {"status": "online" if db_ok else "offline", "uri": "PostgreSQL 16 (JSONB)"},
            "redis": {"status": "online" if redis_ok else "offline", "transport": Config.STREAM_TRANSPORT},
            "edge_ai": {"status": "online", "backend": inf.backend, "active_model": active_model.version if active_model else inf.model_version},
            "telegram_channel": {"status": "configured" if Config.TELEGRAM_BOT_TOKEN else "mock_mode"},
            "smtp_channel": {"status": "configured" if Config.SMTP_HOST else "mock_mode"},
        },
        "counts": {
            "users": db.query(func.count(User.id)).filter(User.deleted.is_(False)).scalar() or 0,
            "patients": db.query(func.count(Wearer.id)).filter(Wearer.deleted.is_(False)).scalar() or 0,
            "wearables": db.query(func.count(WearableDevice.id)).filter(WearableDevice.deleted.is_(False)).scalar() or 0,
            "edge_nodes": db.query(func.count(EdgeNode.id)).filter(EdgeNode.deleted.is_(False)).scalar() or 0,
            "alerts": db.query(func.count(ECGAlert.id)).filter(ECGAlert.deleted.is_(False)).scalar() or 0,
            "models": db.query(func.count(AIModel.id)).filter(AIModel.deleted.is_(False)).scalar() or 0,
        },
    }


@router.get("/users")
def list_users(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin")),
):
    rows = db.query(User).filter(User.deleted.is_(False)).order_by(User.created_at.desc()).all()
    return {"objects": [r.to_safe_dict() for r in rows], "num_results": len(rows)}


@router.post("/users", status_code=201)
def create_user(
    body: AdminUserCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin")),
):
    if body.role not in ("admin", "monitor", "viewer", "wearer"):
        raise HTTPException(status_code=400, detail="Role phải là admin, monitor, wearer hoặc viewer")
    if db.query(User).filter(User.username == body.username).first():
        raise HTTPException(status_code=409, detail="Username đã tồn tại")
    user = User(
        username=body.username,
        email=body.email,
        full_name=body.full_name,
        password_hash=hash_password(body.password),
        role=body.role,
    )
    db.add(user)
    try:
        db.flush()
        if user.role == "wearer":
            db.add(Wearer(patient_code=f"PT-{user.id}", full_name=user.full_name, user_id=user.id))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Username or email already exists")
    db.refresh(user)
    write_audit_log(db, admin.username, admin.role, "admin.user_create", "user", user.id, f"Tạo user {user.username} ({user.role})")
    return user.to_safe_dict()


@router.patch("/users/{user_id}")
def update_user(
    user_id: str,
    body: AdminUserToggle,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin")),
):
    user = db.query(User).filter(User.id == user_id, User.deleted.is_(False)).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if body.role is not None and body.role not in ("admin", "monitor", "viewer", "wearer"):
        raise HTTPException(422, "Invalid role")
    _protect_admin(db, user, admin, body.is_active is False or (body.role is not None and body.role != "admin"))
    if body.role is not None and body.role != user.role:
        user.token_version = User.token_version + 1
    if body.password is not None:
        user.password_hash = hash_password(body.password)
        user.token_version = User.token_version + 1
    if body.is_active is not None:
        if user.is_active != body.is_active:
            user.token_version = User.token_version + 1
        user.is_active = body.is_active
    if body.role is not None:
        user.role = body.role
    for field in ("full_name", "email"):
        if field in body.model_fields_set:
            value = getattr(body, field)
            if (field == "full_name" and value is None) or (isinstance(value, str) and not value.strip()):
                raise HTTPException(422, "Value cannot be blank")
            setattr(user, field, value)
    if user.role == "wearer" and not db.query(Wearer).filter(Wearer.user_id == user.id).first():
        db.add(Wearer(patient_code=f"PT-{user.id}", full_name=user.full_name, user_id=user.id))
    _commit_identity(db)
    db.refresh(user)
    write_audit_log(db, admin.username, admin.role, "admin.user_update", "user", user.id, f"Cập nhật {user.username}: active={user.is_active}, role={user.role}")
    return user.to_safe_dict()


@router.delete("/users/{user_id}")
def delete_user(user_id: str, db: Session = Depends(get_db), admin: User = Depends(require_roles("admin"))):
    user = db.query(User).filter(User.id == user_id, User.deleted.is_(False)).first()
    if not user:
        raise HTTPException(404, "User not found")
    _protect_admin(db, user, admin, True)
    user.deleted = True
    user.is_active = False
    user.token_version = User.token_version + 1
    db.commit()
    write_audit_log(db, admin.username, admin.role, "admin.user_delete", "user", user.id, "User soft deleted")
    return {"status": "deleted", "id": user.id}


@router.get("/wearer-access")
def list_patient_access(db: Session = Depends(get_db), _: User = Depends(require_roles("admin"))):
    rows = db.query(WearerAccess).filter(WearerAccess.deleted.is_(False)).all()
    return {"objects": [row.to_dict() for row in rows], "num_results": len(rows)}


@router.post("/wearer-access", status_code=201)
def assign_patient_access(
    body: AssignAccessBody,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin")),
):
    user = db.query(User).filter(User.id == body.user_id, User.deleted.is_(False), User.is_active.is_(True)).first()
    patient = db.query(Wearer).filter(Wearer.id == body.patient_id, Wearer.deleted.is_(False)).first()
    if not user or not patient:
        raise HTTPException(404, "User or patient not found")
    allowed_roles = {"viewer": ("viewer",), "monitor": ("monitor", "admin")}
    if body.access_level not in allowed_roles or user.role not in allowed_roles[body.access_level]:
        raise HTTPException(422, "Grant level incompatible with user role")
    existing = (
        db.query(WearerAccess)
        .filter(WearerAccess.user_id == body.user_id, WearerAccess.patient_id == body.patient_id)
        .first()
    )
    if existing:
        existing.deleted = False
        existing.access_level = body.access_level
    rec = existing or WearerAccess(user_id=body.user_id, patient_id=body.patient_id, access_level=body.access_level)
    db.add(rec)
    try:
        db.flush()
        write_audit_log(db, admin.username, admin.role, "admin.assign_access", "patient_access", rec.id, "Wearer access assigned")
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Grant already exists")
    db.refresh(rec)
    return rec.to_dict()


@router.delete("/wearer-access/{access_id}")
def revoke_patient_access(access_id: str, db: Session = Depends(get_db), admin: User = Depends(require_roles("admin"))):
    grant = db.query(WearerAccess).filter(WearerAccess.id == access_id, WearerAccess.deleted.is_(False)).first()
    if not grant:
        raise HTTPException(404, "Grant not found")
    grant.deleted = True
    write_audit_log(db, admin.username, admin.role, "admin.revoke_access", "patient_access", grant.id, "Wearer access revoked")
    return {"status": "revoked", "id": grant.id}
