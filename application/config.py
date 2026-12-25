import os
from os.path import abspath, dirname, join

BASE_DIR = dirname(dirname(abspath(__file__)))
# Configuration comes from the process environment; see docs/INSTALL.md.


class Config:
    DEBUG = os.getenv("ENVIRONMENT", "development") == "development"
    ENVIRONMENT = os.getenv("ENVIRONMENT", "development")
    APP_NAME = os.getenv("APP_NAME", "ecg-edge-alert")
    APP_HOST = os.getenv("APP_HOST", "127.0.0.1")
    APP_PORT = int(os.getenv("APP_PORT", "8088"))
    DEMO_QUICK_LOGIN = os.getenv("DEMO_QUICK_LOGIN", "false").lower() == "true"
    CORS_ORIGINS = [value.strip() for value in os.getenv("CORS_ORIGINS", "").split(",") if value.strip() and value.strip() != "*"]
    RUNTIME_DIR = os.getenv("RUNTIME_DIR", "")
    STATIC_URL = os.getenv("STATIC_URL", "/static")

    SQLALCHEMY_DATABASE_URI = os.getenv(
        "SQLALCHEMY_DATABASE_URI",
        "postgresql+psycopg2:///ecg_edge_db",
    )
    DB_POOL_SIZE = int(os.getenv("DB_POOL_SIZE", "8"))
    DB_MAX_OVERFLOW = int(os.getenv("DB_MAX_OVERFLOW", "10"))

    REDIS_ADDR = os.getenv("REDIS_ADDR", "localhost")
    REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
    REDIS_DB = int(os.getenv("REDIS_DB", "0"))
    REDIS_PASSWORD = os.getenv("REDIS_PASSWORD", "")

    _redis_pass_part = f":{REDIS_PASSWORD}@" if REDIS_PASSWORD else ""
    REDIS_URI = (
        os.getenv("REDIS_URI")
        or f"redis://{_redis_pass_part}{REDIS_ADDR}:{REDIS_PORT}/{REDIS_DB}"
    )

    MQTT_HOST = os.getenv("MQTT_HOST", "localhost")
    MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
    MQTT_TOPIC_PREFIX = os.getenv("MQTT_TOPIC_PREFIX", "ecg")
    STREAM_TRANSPORT = os.getenv("STREAM_TRANSPORT", "redis")  # "redis" | "mqtt"

    CLOUD_API_URL = os.getenv("CLOUD_API_URL", f"http://localhost:{APP_PORT}")
    EDGE_NODE_ID = os.getenv("EDGE_NODE_ID", "edge-node-01")
    EDGE_API_KEY = os.getenv("EDGE_API_KEY", "ecg-edge-dev-key-2026")
    EDGE_MODE = os.getenv("EDGE_MODE", "edge")  # "edge" | "cloud_only"
    ECG_SAMPLE_RATE = int(os.getenv("ECG_SAMPLE_RATE", "360"))
    ECG_MODEL_PATH = os.getenv(
        "ECG_MODEL_PATH", join(BASE_DIR, "models", "model_int8.onnx")
    )
    MODEL_RESEARCH_DIR = os.getenv("MODEL_RESEARCH_DIR", join(BASE_DIR, "data", "research"))
    MODEL_SOURCE_DIR = os.getenv("MODEL_SOURCE_DIR", join(BASE_DIR, "data", "mitbih"))
    # Server-approved immutable manifests; adding a run requires operator review.
    MODEL_APPROVED_RUNS = {"mitbih-seed42-cnn12-atomic": "53612b1d69731fbec7c98da0e8aa8c365d07639efdfc24aefbbb8eae87af38dd"}
    MODEL_MAX_BYTES = 16 * 1024 * 1024
    AI_JOB_STORAGE_PATH = os.getenv("AI_JOB_STORAGE_PATH", join(BASE_DIR, "data", "ai_jobs"))
    AI_JOB_TIMEOUT_SECONDS = 30
    AI_JOB_MAX_PENDING = 8
    GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
    GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b").strip()
    EDGE_OFFLINE_DB_PATH = os.getenv(
        "EDGE_OFFLINE_DB_PATH", join(BASE_DIR, "data", "edge_offline_buffer.db")
    )
    EDGE_RAW_RETENTION_SECONDS = int(os.getenv("EDGE_RAW_RETENTION_SECONDS", "86400"))
    EDGE_RAW_CAPACITY_BYTES = int(os.getenv("EDGE_RAW_CAPACITY_BYTES", str(512*1024*1024)))
    EDGE_PACKET_MAX_BYTES = int(os.getenv("EDGE_PACKET_MAX_BYTES", str(1024*1024)))
    EDGE_STATUS_TOKEN = os.getenv("EDGE_STATUS_TOKEN", "")
    EDGE_STATUS_PORT = int(os.getenv("EDGE_STATUS_PORT", "8787"))
    WEARABLE_STATE_DB_PATH = os.getenv("WEARABLE_STATE_DB_PATH", join(BASE_DIR, "data", "wearable_state.db"))
    ECG_STORAGE_PATH = os.getenv("ECG_STORAGE_PATH", join(BASE_DIR, "data", "ecg_segments"))
    INGEST_REQUESTS_PER_MINUTE = int(os.getenv("INGEST_REQUESTS_PER_MINUTE", "600"))

    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "ecg-thesis-jwt-secret-change-in-prod")
    JWT_ALGORITHM = "HS256"
    JWT_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "720"))

    DEFAULT_BPM_LOW = int(os.getenv("DEFAULT_BPM_LOW", "50"))
    DEFAULT_BPM_HIGH = int(os.getenv("DEFAULT_BPM_HIGH", "120"))
    ALERT_COOLDOWN_SECONDS = int(os.getenv("ALERT_COOLDOWN_SECONDS", "5"))
    ESCALATION_TIMEOUT_SECONDS = int(os.getenv("ESCALATION_TIMEOUT_SECONDS", "30"))
    ESCALATION_MAX_STAGES = int(os.getenv("ESCALATION_MAX_STAGES", "3"))
    NOTIFICATION_MODE = os.getenv("NOTIFICATION_MODE", "sink")
    NOTIFICATION_ALLOW_EXTERNAL = os.getenv("NOTIFICATION_ALLOW_EXTERNAL", "false").lower() == "true"
    NOTIFICATION_MAX_ATTEMPTS = min(10, max(1, int(os.getenv("NOTIFICATION_MAX_ATTEMPTS", "4"))))

    TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
    TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")
    SMTP_HOST = os.getenv("SMTP_HOST", "")
    SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USER = os.getenv("SMTP_USER", "")
    SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
    SMTP_FROM = os.getenv("SMTP_FROM", "")
