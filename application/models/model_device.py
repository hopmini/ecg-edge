from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, Float, ForeignKey, Integer, String

from application.database import Base
from application.models.base import CommonModelMixin, JSONVariant


class EdgeNode(CommonModelMixin, Base):
    __tablename__ = "edge_nodes"

    node_code = Column(String(64), unique=True, nullable=False, index=True)
    name = Column(String(255), nullable=False)
    location = Column(String(255), nullable=True)
    mode = Column(String(32), default="edge", nullable=False)  # "edge" | "cloud_only"
    model_version = Column(String(64), default="ecg_cnn_int8_v1", nullable=False)
    api_key = Column(String(128), nullable=True)
    status = Column(String(32), default="online", nullable=False, index=True)
    last_heartbeat_at = Column(DateTime(timezone=True), nullable=True)

    # Tài nguyên biên thực tế & trạng thái Offline Store-and-Forward
    cpu_percent = Column(Float, default=0.0, nullable=False)
    memory_mb = Column(Float, default=0.0, nullable=False)
    offline_queue_size = Column(Integer, default=0, nullable=False)
    network_simulated_down = Column(Boolean, default=False, nullable=False)
    hardware_info = Column(JSONVariant, default=dict, nullable=True)


class WearableDevice(CommonModelMixin, Base):
    __tablename__ = "wearable_devices"
    __table_args__ = (CheckConstraint("inventory_status IN ('available','assigned','maintenance','retired')", name="ck_device_inventory_status"),)

    device_code = Column(String(64), unique=True, nullable=False, index=True)
    name = Column(String(255), nullable=False)
    sensor_type = Column(String(64), default="AD8232-ECG", nullable=False)
    sample_rate_hz = Column(Integer, default=360, nullable=False)
    patient_id = Column(String(36), ForeignKey("patients.id"), nullable=True, index=True)
    edge_node_id = Column(String(36), ForeignKey("edge_nodes.id"), nullable=True, index=True)
    battery_level = Column(Float, default=100.0, nullable=False)
    sqi_score = Column(Float, default=1.0, nullable=False)
    status = Column(String(32), default="online", nullable=False, index=True)
    inventory_status = Column(String(32), default="available", nullable=False)
    last_seen_at = Column(DateTime(timezone=True), nullable=True)
    extra_data = Column(JSONVariant, default=dict, nullable=True)
