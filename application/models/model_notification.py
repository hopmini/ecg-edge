from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Integer, String, Text

from application.database import Base
from application.models.base import CommonModelMixin, utcnow


class AlertNotification(CommonModelMixin, Base):
    """Lịch sử gửi cảnh báo đa kênh (WebSocket, Telegram, Email, Escalation)."""

    __tablename__ = "alert_notifications"
    __table_args__ = (CheckConstraint("attempts >= 0", name="ck_notification_attempts"),)

    alert_id = Column(String(36), ForeignKey("ecg_alerts.id"), nullable=False, index=True)
    channel = Column(String(32), nullable=False, index=True)  # websocket | telegram | email | escalation
    recipient = Column(String(255), nullable=False)
    status = Column(String(32), default="pending", nullable=False)
    recipient_user_id = Column(String(36), ForeignKey("users.id"), nullable=True, index=True)
    stage = Column(String(32), default="initial", nullable=False)
    delivery_key = Column(String(160), nullable=True, unique=True)
    attempts = Column(Integer, default=0, nullable=False)
    next_retry_at = Column(DateTime(timezone=True), nullable=True, index=True)
    last_safe_error = Column(String(64), nullable=True)
    read_at = Column(DateTime(timezone=True), nullable=True)
    provider_reference = Column(String(128), nullable=True)
    response_detail = Column(Text, nullable=True)
    sent_at = Column(DateTime(timezone=True), nullable=True)
