import logging
from typing import Generator, Optional

import redis
from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from application.config import Config

logger = logging.getLogger("ecg.database")


class Base(DeclarativeBase):
    pass


engine = None
SessionLocal: Optional[sessionmaker] = None
redisdb: Optional[redis.Redis] = None


def _build_engine(uri: str):
    if uri.startswith("sqlite"):
        sqlite_engine = create_engine(uri, connect_args={"check_same_thread": False})

        @event.listens_for(sqlite_engine, "connect")
        def enable_foreign_keys(connection, _):
            connection.execute("PRAGMA foreign_keys=ON")

        return sqlite_engine
    return create_engine(
        uri,
        pool_size=Config.DB_POOL_SIZE,
        max_overflow=Config.DB_MAX_OVERFLOW,
        pool_timeout=30,
        pool_recycle=300,
        pool_pre_ping=True,
    )


def init_database(app=None, database_uri: Optional[str] = None):
    global engine, SessionLocal, redisdb
    uri = database_uri or Config.SQLALCHEMY_DATABASE_URI
    engine = _build_engine(uri)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    try:
        redisdb = redis.StrictRedis.from_url(
            Config.REDIS_URI,
            socket_timeout=2,
            socket_connect_timeout=2,
            decode_responses=True,
        )
    except Exception as exc:
        logger.warning("Redis init skipped: %s", exc)
        redisdb = None

    return engine


def get_db() -> Generator[Session, None, None]:
    if SessionLocal is None:
        init_database()
    db = SessionLocal()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def create_all_tables():
    if engine is None:
        init_database()
    # Import toàn bộ models trước khi create_all
    import application.models  # noqa: F401

    Base.metadata.create_all(bind=engine)
