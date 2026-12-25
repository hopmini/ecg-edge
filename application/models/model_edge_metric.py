from datetime import timezone

from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String

from application.database import Base
from application.models.base import CommonModelMixin


class EdgeMetric(CommonModelMixin, Base):
    """Lưu thống kê định kỳ từ Edge Node / Cloud-only để benchmark độ trễ, băng thông & tài nguyên."""

    __tablename__ = "edge_metrics"

    patient_id = Column(String(36), ForeignKey("patients.id"), nullable=True, index=True)
    session_id = Column(String(36), ForeignKey("monitoring_sessions.id"), nullable=True, index=True)
    ingest_event_id = Column(String(36), ForeignKey("ecg_ingest_events.id"), nullable=True, unique=True)
    sampled_at = Column(DateTime(timezone=True), nullable=True)
    received_at = Column(DateTime(timezone=True), nullable=True)

    edge_node_code = Column(String(64), nullable=False, index=True)
    device_code = Column(String(64), nullable=False, index=True)
    processing_mode = Column(String(32), default="edge", nullable=False, index=True)  # "edge" | "cloud_only"
    window_seconds = Column(Float, default=5.0, nullable=False)

    total_beats = Column(Integer, default=0, nullable=False)
    abnormal_beats = Column(Integer, default=0, nullable=False)
    avg_bpm = Column(Float, nullable=True)
    sqi_avg = Column(Float, default=1.0, nullable=False)

    raw_bytes_received = Column(Integer, default=0, nullable=False)
    cloud_bytes_sent = Column(Integer, default=0, nullable=False)
    bandwidth_saved_pct = Column(Float, default=0.0, nullable=False)

    avg_inference_ms = Column(Float, default=0.0, nullable=False)
    avg_end_to_end_ms = Column(Float, default=0.0, nullable=False)
    p95_end_to_end_ms = Column(Float, default=0.0, nullable=False)

    edge_cpu_pct = Column(Float, default=0.0, nullable=False)
    edge_ram_mb = Column(Float, default=0.0, nullable=False)

    def to_dict(self):
        data = super().to_dict()
        for name in ("sampled_at", "received_at"):
            value = getattr(self, name)
            if value is not None:
                data[name] = (value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)).isoformat()
        return data
