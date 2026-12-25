from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Index, Integer, String, Text, text

from application.database import Base
from application.models.base import CommonModelMixin, JSONVariant, utcnow


class DeviceAssignment(CommonModelMixin, Base):
    __tablename__ = "device_assignments"
    __table_args__ = (
        Index("uq_assignment_active_device", "device_id", unique=True, sqlite_where=text("returned_at IS NULL"), postgresql_where=text("returned_at IS NULL")),
        # ponytail: one wearable per patient demo ceiling; replace with per-purpose uniqueness for multiple sensors.
        Index("uq_assignment_active_patient", "patient_id", unique=True, sqlite_where=text("returned_at IS NULL"), postgresql_where=text("returned_at IS NULL")),
    )
    device_id = Column(String(36), ForeignKey("wearable_devices.id"), nullable=False, index=True)
    patient_id = Column(String(36), ForeignKey("patients.id"), nullable=False, index=True)
    doctor_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    assigned_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    returned_at = Column(DateTime(timezone=True), nullable=True)
    notes = Column(Text, nullable=True)


class MonitoringSession(CommonModelMixin, Base):
    __tablename__ = "monitoring_sessions"
    __table_args__ = (
        CheckConstraint("status IN ('active','completed','interrupted')", name="ck_monitoring_status"),
        CheckConstraint("sample_rate_hz = 360", name="ck_monitoring_sample_rate"),
        CheckConstraint("source IN ('synthetic','mitbih')", name="ck_monitoring_source"),
        Index("uq_monitoring_active_device", "device_id", unique=True, sqlite_where=text("status = 'active'"), postgresql_where=text("status = 'active'")),
    )
    patient_id = Column(String(36), ForeignKey("patients.id"), nullable=False, index=True)
    device_id = Column(String(36), ForeignKey("wearable_devices.id"), nullable=False, index=True)
    edge_node_id = Column(String(36), ForeignKey("edge_nodes.id"), nullable=False, index=True)
    assignment_id = Column(String(36), ForeignKey("device_assignments.id"), nullable=False)
    started_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    ended_at = Column(DateTime(timezone=True), nullable=True)
    status = Column(String(32), nullable=False, default="active")
    sample_rate_hz = Column(Integer, nullable=False, default=360)
    source = Column(String(32), nullable=False, default="synthetic")
    config_json = Column(JSONVariant, nullable=False, default=dict)
