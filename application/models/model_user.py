from sqlalchemy import Boolean, Column, ForeignKey, Integer, String, Text, UniqueConstraint

from application.database import Base
from application.models.base import CommonModelMixin, JSONVariant


class User(CommonModelMixin, Base):
    __tablename__ = "users"

    username = Column(String(64), unique=True, nullable=False, index=True)
    email = Column(String(255), unique=True, nullable=True, index=True)
    full_name = Column(String(255), nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(32), default="monitor", nullable=False, index=True)  # admin | monitor | wearer | viewer
    is_active = Column(Boolean, default=True, nullable=False)
    token_version = Column(Integer, default=0, nullable=False)

    def to_dict(self):
        d = super().to_dict()
        d.pop("password_hash", None)
        return d

    def to_safe_dict(self):
        d = self.to_dict()
        d.pop("password_hash", None)
        return d


class WearerAccess(CommonModelMixin, Base):
    """Scoped read-only or monitoring access to wearer data."""

    __tablename__ = "patient_access"
    __table_args__ = (UniqueConstraint("user_id", "patient_id", name="uq_patient_access_user_patient"),)

    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    patient_id = Column(String(36), ForeignKey("patients.id"), nullable=False, index=True)
    access_level = Column(String(32), default="viewer", nullable=False)  # viewer | monitor


class AuditLog(CommonModelMixin, Base):
    """Nhật ký kiểm toán các thao tác y tế và cấu hình hệ thống."""

    __tablename__ = "audit_logs"

    actor_username = Column(String(64), nullable=False, index=True)
    actor_role = Column(String(32), nullable=False)
    action = Column(String(128), nullable=False, index=True)
    resource_type = Column(String(64), nullable=False)
    resource_id = Column(String(64), nullable=True)
    detail = Column(Text, nullable=True)
    metadata_json = Column(JSONVariant, default=dict, nullable=True)
