"""Xác thực JWT, phân quyền RBAC (admin/monitor/wearer/viewer), Edge API Key và Audit Log."""

from datetime import datetime, timedelta, timezone
from typing import Callable, Optional
from collections import OrderedDict
import hashlib
import hmac
import threading
import time

import bcrypt
import jwt
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from application.config import Config
from application.database import get_db
from application.models.model_user import AuditLog, User

bearer_scheme = HTTPBearer(auto_error=False)
_failed_logins = OrderedDict()
_login_lock = threading.Lock()


def check_login_limit(ip: str, username: str):
    key = hashlib.sha256(f"{ip}\0{username}".encode()).hexdigest()
    now = time.monotonic()
    # ponytail: single-process ceiling; use shared rate limiter before multiple workers.
    with _login_lock:
        for old in list(_failed_logins):
            if _failed_logins[old][1] <= now - 60:
                del _failed_logins[old]
        if key in _failed_logins and _failed_logins[key][0] >= 5:
            raise HTTPException(429, "Too many login attempts; retry after one minute")
        if key not in _failed_logins and len(_failed_logins) >= 10000:
            raise HTTPException(429, "Login capacity reached; retry later")
        count, started = _failed_logins.get(key, (0, now))
        _failed_logins[key] = (count + 1, started)
    return key


def clear_login_limit(key):
    with _login_lock:
        _failed_logins.pop(key, None)


def hash_password(plain_password: str) -> str:
    if not 8 <= len(plain_password.encode("utf-8")) <= 72:
        raise HTTPException(422, "Password must contain 8–72 UTF-8 bytes")
    return bcrypt.hashpw(plain_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False


def create_access_token(user: User) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=Config.JWT_EXPIRE_MINUTES)
    payload = {
        "sub": user.id,
        "username": user.username,
        "role": user.role,
        "full_name": user.full_name,
        "exp": expire,
        "ver": user.token_version,
    }
    return jwt.encode(payload, Config.JWT_SECRET_KEY, algorithm=Config.JWT_ALGORITHM)


def decode_access_token(token: str) -> dict:
    try:
        return jwt.decode(token, Config.JWT_SECRET_KEY, algorithms=[Config.JWT_ALGORITHM], options={"require": ["sub", "exp", "ver"]})
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token đã hết hạn") from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token không hợp lệ") from exc


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if not credentials or not credentials.credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Yêu cầu đăng nhập")
    return user_from_token(db, credentials.credentials)


def user_from_token(db, token):
    payload = decode_access_token(token)
    user = db.query(User).filter(User.id == payload.get("sub"), User.deleted.is_(False), User.is_active.is_(True)).first()
    if not user or payload.get("ver") != user.token_version:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Tài khoản không tồn tại hoặc bị khóa")
    return user


def get_optional_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> Optional[User]:
    """Legacy import name; authentication is mandatory on every private route."""
    return get_current_user(credentials, db)


def require_roles(*allowed_roles: str) -> Callable:
    def _checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Vai trò '{user.role}' không có quyền thực hiện thao tác này",
            )
        return user

    return _checker


def verify_edge_api_key(x_edge_api_key: Optional[str] = Header(default=None)) -> str:
    """Xác thực kết nối từ Edge Node lên Cloud API (nếu gửi kèm header sai sẽ từ chối)."""
    expected = Config.EDGE_API_KEY
    if not expected or not x_edge_api_key or not hmac.compare_digest(x_edge_api_key.encode("utf-8"), expected.encode("utf-8")):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid X-Edge-API-Key")
    return x_edge_api_key


_CLINICAL_RESOURCES = {"wearer", "ecg_alert"}
_CLINICAL_FIELDS = {
    "full_name", "age", "gender", "emergency_contact", "bpm_low_threshold", "bpm_high_threshold", "medical_notes",
    "status", "acknowledged_by", "acknowledged_at", "resolved_at", "clinical_feedback", "note",
}
_CLINICAL_ACTIONS = {"patient.create", "patient.update", "patient.delete", "alert.acknowledged", "alert.resolved"}


def _clinical_audit_metadata(metadata):
    fields = metadata.get("changed_fields", []) if isinstance(metadata, dict) else []
    return {"changed_fields": sorted({field for field in fields if isinstance(field, str) and field in _CLINICAL_FIELDS})} if isinstance(fields, list) else {}


def operational_audit_dict(entry):
    data = entry.to_dict()
    if entry.resource_type in _CLINICAL_RESOURCES:
        data = {key: data[key] for key in (
            "id", "created_at", "updated_at", "deleted", "actor_username", "actor_role", "action", "resource_type", "resource_id",
        )}
        data["action"] = entry.action if entry.action in _CLINICAL_ACTIONS else "clinical.update"
        data["detail"] = None
        data["metadata_json"] = _clinical_audit_metadata(entry.metadata_json)
    return data


def write_audit_log(
    db: Session,
    actor_username: str,
    actor_role: str,
    action: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    detail: Optional[str] = None,
    metadata: Optional[dict] = None,
) -> AuditLog:
    if resource_type in _CLINICAL_RESOURCES:
        detail = None
        metadata = _clinical_audit_metadata(metadata)
        action = action if action in _CLINICAL_ACTIONS else "clinical.update"
    entry = AuditLog(
        actor_username=actor_username,
        actor_role=actor_role,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        detail=detail,
        metadata_json=metadata or {},
    )
    db.add(entry)
    db.commit()
    return entry
