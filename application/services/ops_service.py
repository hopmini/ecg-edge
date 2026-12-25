"""Read-only operational observations, distinct from clinical capability."""
import json
import os
from pathlib import Path
import shutil
import time

from sqlalchemy import text

from application import database
from application.config import Config


def readiness():
    checks = {"database": False, "redis": False}
    try:
        if database.engine is not None:
            with database.engine.connect() as connection:
                connection.execute(text("SELECT 1"))
            checks["database"] = True
    except Exception:
        pass
    try:
        checks["redis"] = bool(database.redisdb is not None and database.redisdb.ping())
    except Exception:
        pass
    return checks


def worker_heartbeat(name):
    if Config.RUNTIME_DIR:
        path = Path(Config.RUNTIME_DIR) / (name + ".heartbeat")
        # One writer per worker; fresh timestamp is liveness, never clinical freshness.
        temporary = path.with_suffix(".heartbeat." + str(os.getpid()))
        temporary.write_text(json.dumps({"pid": os.getpid(), "observed_at": time.time()}))
        temporary.chmod(0o600)
        os.replace(temporary, path)


def worker_status(name):
    try:
        if not Config.RUNTIME_DIR:
            raise ValueError()
        path = Path(Config.RUNTIME_DIR) / (name + ".heartbeat")
        value = json.loads(path.read_text())
        age = max(0, time.time() - value["observed_at"])
        return {"state": "fresh" if age < 30 else "stale", "age_seconds": round(age, 2)}
    except (OSError, ValueError, KeyError, TypeError):
        return {"state": "unobserved", "age_seconds": None}


def broker_status():
    result = {"available": False, "persistence": "unverified", "queue_entries": None}
    try:
        client = database.redisdb
        result["available"] = bool(client is not None and client.ping())
        if result["available"]:
            info = client.info("persistence")
            result["persistence"] = "aof_enabled" if info.get("aof_enabled") and info.get("aof_last_write_status") == "ok" else "degraded"
            result["queue_entries"] = client.xlen(f"{Config.MQTT_TOPIC_PREFIX}:raw:{Config.EDGE_NODE_ID}")
    except Exception:
        pass
    return result


def disk_status():
    try:
        root = Path(Config.ECG_STORAGE_PATH)
        while not root.exists():
            root = root.parent
        usage = shutil.disk_usage(root)
        return {"free_bytes": usage.free, "total_bytes": usage.total,
            "raw_capacity_bytes": Config.EDGE_RAW_CAPACITY_BYTES, "raw_retention_seconds": Config.EDGE_RAW_RETENTION_SECONDS}
    except OSError:
        return {"state": "unavailable"}
