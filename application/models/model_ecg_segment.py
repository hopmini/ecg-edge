"""Durable ingest identity and private float32 segment metadata."""
from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Integer, String, UniqueConstraint

from application.database import Base
from application.models.base import CommonModelMixin, JSONVariant


class ECGIngestEvent(CommonModelMixin, Base):
    __tablename__ = "ecg_ingest_events"
    __table_args__ = (
        UniqueConstraint("edge_node_id", "event_id", name="uq_ingest_node_event"),
        UniqueConstraint("session_id", "stream_kind", "sequence", name="uq_ingest_session_stream_sequence"),
        CheckConstraint("schema_version = 1", name="ck_ingest_schema"),
        CheckConstraint("sequence >= 0", name="ck_ingest_sequence"),
        CheckConstraint("stream_kind IN ('alert','metric','raw','window')", name="ck_ingest_stream"),
    )
    schema_version = Column(Integer, nullable=False)
    event_id = Column(String(128), nullable=False)
    session_id = Column(String(36), ForeignKey("monitoring_sessions.id"), nullable=False, index=True)
    patient_id = Column(String(36), ForeignKey("patients.id"), nullable=False, index=True)
    device_id = Column(String(36), ForeignKey("wearable_devices.id"), nullable=False)
    edge_node_id = Column(String(36), ForeignKey("edge_nodes.id"), nullable=False)
    stream_kind = Column(String(16), nullable=False)
    sequence = Column(Integer, nullable=False)
    sampled_at = Column(DateTime(timezone=True), nullable=False)
    received_at = Column(DateTime(timezone=True), nullable=False)
    fingerprint = Column(String(64), nullable=False)
    sequence_status = Column(String(16), nullable=False)
    response_json = Column(JSONVariant, nullable=False, default=dict)


class ECGSegment(CommonModelMixin, Base):
    __tablename__ = "ecg_segments"
    __table_args__ = (
        CheckConstraint("kind IN ('window','snapshot')", name="ck_segment_kind"),
        CheckConstraint("state IN ('pending','ready','missing')", name="ck_segment_state"),
        CheckConstraint("sample_rate_hz = 360", name="ck_segment_rate"),
        CheckConstraint("unit = 'mV'", name="ck_segment_unit"),
        CheckConstraint("sample_count >= 0 AND sample_count <= 10800", name="ck_segment_count"),
    )
    ingest_event_id = Column(String(36), ForeignKey("ecg_ingest_events.id"), nullable=True, unique=True)
    patient_id = Column(String(36), ForeignKey("patients.id"), nullable=False, index=True)
    session_id = Column(String(36), ForeignKey("monitoring_sessions.id"), nullable=False, index=True)
    device_id = Column(String(36), ForeignKey("wearable_devices.id"), nullable=False)
    edge_node_id = Column(String(36), ForeignKey("edge_nodes.id"), nullable=False, index=True)
    event_id = Column(String(128), nullable=False)
    sequence = Column(Integer, nullable=True)
    sampled_at = Column(DateTime(timezone=True), nullable=False)
    received_at = Column(DateTime(timezone=True), nullable=False)
    sample_rate_hz = Column(Integer, nullable=False, default=360)
    unit = Column(String(8), nullable=False, default="mV")
    sample_count = Column(Integer, nullable=False, default=0)
    kind = Column(String(16), nullable=False)
    state = Column(String(16), nullable=False)
    requested_start_at = Column(DateTime(timezone=True), nullable=True)
    requested_end_at = Column(DateTime(timezone=True), nullable=True)
    actual_start_at = Column(DateTime(timezone=True), nullable=True, index=True)
    actual_end_at = Column(DateTime(timezone=True), nullable=True)
    file_ref = Column(String(160), nullable=True)
    checksum = Column(String(64), nullable=True)
    size_bytes = Column(Integer, nullable=True)
    analysis_json = Column(JSONVariant, nullable=False, default=dict)
    missing_reason = Column(String(160), nullable=True)
