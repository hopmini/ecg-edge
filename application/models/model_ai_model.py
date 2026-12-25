from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, Float, ForeignKey, Integer, String, Text

from application.database import Base
from application.models.base import CommonModelMixin, JSONVariant


class AIModel(CommonModelMixin, Base):
    """Quản lý vòng đời mô hình Edge AI (ONNX FP32/INT8) và số liệu đánh giá MIT-BIH."""

    __tablename__ = "ai_models"

    version = Column(String(64), unique=True, nullable=False, index=True)
    name = Column(String(255), nullable=False)
    architecture = Column(String(64), default="Lightweight-1D-CNN", nullable=False)
    precision = Column(String(16), default="INT8", nullable=False)  # FP32 | INT8 | HEURISTIC
    dataset_name = Column(String(128), default="MIT-BIH Arrhythmia", nullable=False)
    file_path = Column(String(512), nullable=True)
    file_size_kb = Column(Float, default=0.0, nullable=False)

    accuracy = Column(Float, default=0.0, nullable=False)
    macro_f1 = Column(Float, default=0.0, nullable=False)
    weighted_f1 = Column(Float, default=0.0, nullable=False)
    avg_latency_ms = Column(Float, default=0.0, nullable=False)
    trained_samples = Column(Integer, default=0, nullable=False)

    per_class_metrics_json = Column(JSONVariant, default=dict, nullable=True)
    confusion_matrix_json = Column(JSONVariant, default=list, nullable=True)
    notes = Column(Text, nullable=True)
    is_active = Column(Boolean, default=False, nullable=False, index=True)
    provenance_json = Column(JSONVariant, nullable=True)


class AIAnalysisJob(CommonModelMixin, Base):
    __tablename__ = "ai_analysis_jobs"
    __table_args__ = (CheckConstraint("state IN ('queued','running','completed','failed','cancelled')", name="ck_ai_analysis_job_state"),)

    owner_user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    patient_id = Column(String(36), ForeignKey("patients.id"), nullable=True, index=True)
    session_id = Column(String(36), ForeignKey("monitoring_sessions.id"), nullable=True, index=True)
    state = Column(String(16), default="queued", nullable=False, index=True)
    input_json = Column(JSONVariant, nullable=False)
    result_json = Column(JSONVariant, nullable=True)
    error_code = Column(String(64), nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
