from typing import Optional
import ipaddress

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from application.database import get_db
from application.config import Config
from application.models.model_user import AuditLog, User
from application.services.auth_service import (
    create_access_token,
    get_current_user,
    hash_password,
    require_roles,
    verify_password,
    write_audit_log,
    check_login_limit,
    clear_login_limit,
    operational_audit_dict,
)

router = APIRouter(prefix="/api/v1", tags=["auth"])


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(max_length=256)


class DemoLoginRequest(BaseModel):
    model_config = {"extra": "forbid"}
    username: str = Field(pattern=r"^(admin|monitor)$")


@router.post("/auth/demo-login")
def demo_login(body: DemoLoginRequest, request: Request, db: Session = Depends(get_db)):
    try:
        local = request.client is not None and ipaddress.ip_address(request.client.host).is_loopback
    except ValueError:
        local = False
    if not Config.DEMO_QUICK_LOGIN or Config.ENVIRONMENT != "demo" or not local:
        raise HTTPException(403, "Quick login requires explicitly enabled loopback demo mode")
    check_login_limit(request.client.host, "demo:" + body.username)
    user = db.query(User).filter_by(username=body.username, deleted=False, is_active=True).first()
    expected = "wearer" if body.username.startswith("wearer") else body.username
    seeded = user and db.query(AuditLog.id).filter_by(action="demo.account_seed", resource_id=user.id).first()
    if not seeded or user.role != expected:
        raise HTTPException(403, "Active seeded demo account required")
    db.add(AuditLog(actor_username=user.username, actor_role=user.role, action="auth.demo_login",
        resource_type="user", resource_id=user.id, metadata_json={"local_demo": True}))
    db.commit()
    return {"access_token": create_access_token(user), "token_type": "bearer", "user": user.to_safe_dict()}




@router.post("/auth/login")
def login(body: LoginRequest, request: Request, db: Session = Depends(get_db)):
    key = check_login_limit(request.client.host if request.client else "unknown", body.username)
    user = db.query(User).filter(User.username == body.username, User.deleted.is_(False)).first()
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Sai tên đăng nhập hoặc mật khẩu")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Tài khoản đã bị vô hiệu hóa")
    clear_login_limit(key)
    token = create_access_token(user)
    write_audit_log(db, user.username, user.role, "auth.login", "user", user.id, "Đăng nhập hệ thống")
    return {"access_token": token, "token_type": "bearer", "user": user.to_safe_dict()}




@router.get("/auth/me")
def get_me(user: User = Depends(get_current_user)):
    return user.to_safe_dict()


class PasswordChange(BaseModel):
    current_password: str = Field(max_length=256)
    new_password: str


@router.post("/auth/change-password")
def change_password(body: PasswordChange, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(403, "Current password incorrect")
    user.password_hash = hash_password(body.new_password)
    user.token_version = User.token_version + 1
    db.commit()
    return {"status": "password_changed"}


@router.post("/auth/logout")
def logout(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    user.token_version = User.token_version + 1
    db.commit()
    return {"status": "logged_out"}


@router.get("/audit-logs")
def list_audit_logs(
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin")),
):
    rows = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit).all()
    return {"objects": [operational_audit_dict(r) for r in rows], "num_results": len(rows)}
