from datetime import timezone

from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, Float, ForeignKey, Integer, String, Text

from application.database import Base
from application.models.base import CommonModelMixin, JSONVariant


class ECGAlert(CommonModelMixin, Base):
    __tablename__ = "ecg_alerts"
    __table_args__ = (CheckConstraint("origin IN ('legacy','ai','rule','symptom','sos','device')", name="ck_alert_origin"),)

    patient_id = Column(String(36), ForeignKey("patients.id"), nullable=True, index=True)
    session_id = Column(String(36), ForeignKey("monitoring_sessions.id"), nullable=True, index=True)
    ingest_event_id = Column(String(36), ForeignKey("ecg_ingest_events.id"), nullable=True, unique=True)
    segment_id = Column(String(36), ForeignKey("ecg_segments.id"), nullable=True)
    sampled_at = Column(DateTime(timezone=True), nullable=True)
    received_at = Column(DateTime(timezone=True), nullable=True)
    device_code = Column(String(64), nullable=True, index=True)
    edge_node_code = Column(String(64), nullable=True, index=True)
    origin = Column(String(16), nullable=False, default="legacy", index=True)
    occurred_at = Column(DateTime(timezone=True), nullable=True)
    source_actor_id = Column(String(36), ForeignKey("users.id"), nullable=True)
    processing_mode = Column(String(32), default="edge", nullable=False, index=True)  # "edge" | "cloud_only"

    # Phân loại nhịp chuẩn AAMI: N, S, V, F, Q + BRADY, TACHY, AFIB_SUSPECT, POOR_SIGNAL
    beat_class = Column(String(24), nullable=False, index=True)
    anomaly_type = Column(String(160), nullable=False)
    severity = Column(String(32), default="warning", nullable=False, index=True)  # "info" | "warning" | "critical"
    confidence = Column(Float, default=0.0, nullable=False)
    bpm = Column(Float, nullable=True)
    sample_rate_hz = Column(Integer, default=360, nullable=False)

    # Chất lượng tín hiệu (SQI) & Biến thiên nhịp tim (HRV)
    sqi_score = Column(Float, default=1.0, nullable=False)
    hrv_sdnn_ms = Column(Float, nullable=True)
    hrv_rmssd_ms = Column(Float, nullable=True)

    # Thời gian xử lý & độ trễ để so sánh Edge vs Cloud
    edge_inference_ms = Column(Float, default=0.0, nullable=False)
    end_to_end_latency_ms = Column(Float, default=0.0, nullable=False)

    # Đoạn sóng ECG bất thường (chỉ gửi lên Cloud khi phát hiện bất thường)
    waveform_json = Column(JSONVariant, default=list, nullable=True)
    r_peaks_json = Column(JSONVariant, default=list, nullable=True)

    # Quy trình xử lý lâm sàng & leo thang
    status = Column(String(32), default="new", nullable=False, index=True)  # new | acknowledged | resolved
    clinical_feedback = Column(String(32), default="unreviewed", nullable=False)  # unreviewed | true_positive | false_positive
    acknowledged_at = Column(DateTime(timezone=True), nullable=True)
    acknowledged_by = Column(String(128), nullable=True)
    resolved_at = Column(DateTime(timezone=True), nullable=True)
    resolved_by = Column(String(128), nullable=True)
    resolution_reason = Column(Text, nullable=True)
    escalated = Column(Boolean, default=False, nullable=False, index=True)
    synced_from_offline = Column(Boolean, default=False, nullable=False)
    note = Column(Text, nullable=True)

    def to_dict(self):
        data = super().to_dict()
        for name in ("sampled_at", "received_at", "occurred_at", "acknowledged_at", "resolved_at", "created_at", "updated_at"):
            value = getattr(self, name)
            if value is not None:
                data[name] = (value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)).isoformat()
        return data
