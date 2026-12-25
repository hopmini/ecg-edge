"""App entry point (cấu trúc theo cdp/application/server.py nhưng dùng FastAPI)."""

import os
import time
from contextlib import asynccontextmanager
from os.path import join

os.environ["TZ"] = "Asia/Ho_Chi_Minh"
if hasattr(time, "tzset"):
    time.tzset()

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from application.config import BASE_DIR, Config
from application.controllers import init_views
from application.database import init_database
from application.extensions import init_extensions
from application.services.ingest_body_limit import IngestBodyLimit


def create_app(database_uri: str | None = None) -> FastAPI:
    if Config.ENVIRONMENT not in ("development", "test", "demo"):
        if (not Config.JWT_SECRET_KEY or Config.JWT_SECRET_KEY == "ecg-thesis-jwt-secret-change-in-prod"
                or not Config.EDGE_API_KEY or Config.EDGE_API_KEY == "ecg-edge-dev-key-2026"):
            raise RuntimeError("Configure non-default JWT and Edge credentials before startup")
    @asynccontextmanager
    async def lifespan(app):
        from sqlalchemy.orm import sessionmaker
        from application.services.ai_analysis_service import AIJobRunner
        from application.services.ecg_inference_service import restore_cloud_selection
        factory = sessionmaker(bind=app.state.database_engine)
        restore_cloud_selection(factory)
        runner = AIJobRunner(factory)
        runner.start()
        app.state.ai_job_runner = runner
        try:
            yield
        finally:
            runner.stop()

    application = FastAPI(
        title="ECG Wearable & Edge Computing Alert System",
        version="1.0.0",
        lifespan=lifespan,
    )

    @application.exception_handler(RequestValidationError)
    async def validation_error(_request, exc):
        # Validation responses must not echo credentials or clinical request bodies.
        return JSONResponse(status_code=422, content={"detail": [
            {key: value for key, value in error.items() if key in ("loc", "msg", "type")}
            for error in exc.errors()
        ]})

    application.add_middleware(
        CORSMiddleware,
        allow_origins=Config.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.add_middleware(IngestBodyLimit)

    application.state.database_engine = init_database(application, database_uri=database_uri)
    init_extensions(application)
    init_views(application)

    # Static assets live at repository root beside application/.
    static_dir = join(BASE_DIR, "static")
    os.makedirs(static_dir, exist_ok=True)
    application.mount(Config.STATIC_URL, StaticFiles(directory=static_dir), name="static")

    return application


app = create_app()
