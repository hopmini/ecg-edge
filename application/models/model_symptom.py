# ponytail: archived storage for existing databases; remove only with explicit data migration.
"""Immutable patient reports; clinician review fields evolve separately."""
from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint

from application.database import Base
from application.models.base import CommonModelMixin, utcnow


class SymptomLog(CommonModelMixin, Base):
    __tablename__ = "symptom_logs"
    __table_args__ = (
        UniqueConstraint("patient_id", "client_event_id", name="uq_symptom_patient_event"),
        CheckConstraint("severity BETWEEN 1 AND 10", name="ck_symptom_severity"),
        CheckConstraint("source IN ('symptom','sos')", name="ck_symptom_source"),
        CheckConstraint("status IN ('new','reviewed','closed')", name="ck_symptom_status"),
    )

    patient_id = Column(String(36), ForeignKey("patients.id"), nullable=False, index=True)
    client_event_id = Column(String(128), nullable=False)
    fingerprint = Column(String(64), nullable=False)
    source = Column(String(16), nullable=False)
    symptom_type = Column(String(32), nullable=False)
    severity = Column(Integer, nullable=False)
    description = Column(Text, nullable=False, default="")
    occurred_at = Column(DateTime(timezone=True), nullable=False)
    reported_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    reported_by = Column(String(36), ForeignKey("users.id"), nullable=False)
    session_id = Column(String(36), ForeignKey("monitoring_sessions.id"), nullable=True, index=True)
    segment_id = Column(String(36), ForeignKey("ecg_segments.id"), nullable=True)
    unavailable_reason = Column(String(64), nullable=True)
    alert_id = Column(String(36), ForeignKey("ecg_alerts.id"), nullable=False, unique=True)
    status = Column(String(16), nullable=False, default="new")
    reviewed_at = Column(DateTime(timezone=True), nullable=True)
    reviewed_by = Column(String(36), ForeignKey("users.id"), nullable=True)
    closed_at = Column(DateTime(timezone=True), nullable=True)
    closed_by = Column(String(36), ForeignKey("users.id"), nullable=True)
    clinical_note = Column(Text, nullable=True)
