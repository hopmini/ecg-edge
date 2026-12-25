"""Job quét định kỳ thiết bị đeo mất kết nối & leo thang cảnh báo critical chưa được xác nhận."""

import logging
import time
from datetime import timedelta

from application import database as db_module
from application.config import Config
from application.database import init_database
from application.models.base import utcnow
from application.models.model_device import EdgeNode, WearableDevice
from application.services.notification_service import create_escalations, flush_notifications

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("jobs.device_scanner")


def scan_once(timeout_seconds: int = 30, escalation_seconds: int = Config.ESCALATION_TIMEOUT_SECONDS) -> dict:
    if db_module.SessionLocal is None:
        init_database()
    db = db_module.SessionLocal()
    now = utcnow()
    cutoff = now - timedelta(seconds=timeout_seconds)
    marked_offline = 0
    escalated_count = 0
    try:
        stale_devices = (
            db.query(WearableDevice)
            .filter(WearableDevice.deleted.is_(False), WearableDevice.status == "online", WearableDevice.last_seen_at < cutoff)
            .with_for_update(skip_locked=True)
            .all()
        )
        for dev in stale_devices:
            dev.status = "offline"
            marked_offline += 1

        stale_nodes = (
            db.query(EdgeNode)
            .filter(EdgeNode.deleted.is_(False), EdgeNode.status == "online", EdgeNode.last_heartbeat_at < cutoff)
            .with_for_update(skip_locked=True)
            .all()
        )
        for node in stale_nodes:
            node.status = "offline"
            marked_offline += 1

        db.commit()
        escalated_count = create_escalations(db, escalation_seconds)
        dispatched = flush_notifications(db)
        if marked_offline > 0:
            logger.warning("Marked %d stale wearable/edge devices offline.", marked_offline)

        return {"marked_offline": marked_offline, "escalated": escalated_count, "notification_rows_processed": dispatched}
    finally:
        db.close()


def run_scanner_loop(interval_seconds: int = 10):
    logger.info("Device health & Escalation scanner started (interval=%ds)", interval_seconds)
    try:
        while True:
            scan_once()
            from application.services.ops_service import worker_heartbeat
            worker_heartbeat("scanner")
            time.sleep(interval_seconds)
    except KeyboardInterrupt:
        logger.info("Device health scanner stopped.")
