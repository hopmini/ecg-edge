"""Đăng ký toàn bộ controllers & route hệ thống (giống cdp/application/controllers/__init__.py)."""

from fastapi import Depends, FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse
from sqlalchemy import text

from application.services.ops_service import readiness
from application.extensions import templates


def init_views(app: FastAPI):
    from application.services.auth_service import get_current_user, require_roles
    from application.controllers.api_admin import router as admin_router
    from application.controllers.api_ai_sandbox import router as ai_sandbox_router
    from application.controllers.api_alert import router as alert_router
    from application.controllers.api_auth import router as auth_router
    from application.controllers.api_benchmark import router as benchmark_router
    from application.controllers.api_device import router as device_router
    from application.controllers.api_ecg_ingest import router as ingest_router
    from application.controllers.api_ecg_segment import router as segment_router
    from application.controllers.api_model import router as model_router
    from application.controllers.api_wearer import router as patient_router
    from application.controllers.api_stream import router as stream_router
    from application.controllers.api_notification import router as notification_router
    from application.controllers.api_triage import router as triage_router
    from application.controllers.api_ops import router as ops_router

    app.include_router(auth_router)
    app.include_router(ops_router)
    app.include_router(admin_router, dependencies=[Depends(require_roles("admin"))])
    app.include_router(ai_sandbox_router, dependencies=[Depends(require_roles("admin", "monitor"))])
    app.include_router(patient_router, dependencies=[Depends(get_current_user)])
    app.include_router(device_router)
    app.include_router(model_router)
    app.include_router(ingest_router)
    app.include_router(segment_router)
    app.include_router(alert_router)
    app.include_router(notification_router)
    app.include_router(triage_router)
    app.include_router(benchmark_router, dependencies=[Depends(require_roles("admin"))])
    app.include_router(stream_router)

    @app.get("/", response_class=HTMLResponse)
    def landing(request: Request):
        return templates.TemplateResponse(
            request=request,
            name="landing_home.html",
            context={"portal": "landing", "page": "home"},
        )

    @app.get("/guide", response_class=HTMLResponse)
    def guide_page(request: Request):
        return templates.TemplateResponse(request=request, name="guide.html", context={"portal": "guide", "page": "guide"})

    @app.get("/architecture", response_class=HTMLResponse)
    def architecture_page(request: Request):
        return templates.TemplateResponse(
            request=request,
            name="landing_architecture.html",
            context={"portal": "architecture", "page": "architecture"},
        )

    @app.get("/research", response_class=HTMLResponse)
    def research_page(request: Request):
        return templates.TemplateResponse(
            request=request,
            name="landing_research.html",
            context={"portal": "research", "page": "research"},
        )

    @app.get("/login", response_class=HTMLResponse)
    def login_page(request: Request):
        return templates.TemplateResponse(
            request=request,
            name="auth_login.html",
            context={"portal": "login", "page": "login"},
        )

    @app.get("/dashboard", response_class=HTMLResponse)
    def dashboard(request: Request):
        return templates.TemplateResponse(request=request, name="dashboard.html",
            context={"portal": "dashboard", "page": "dashboard"})

    @app.get("/monitor", include_in_schema=False)
    @app.get("/admin", include_in_schema=False)
    def console_alias():
        return RedirectResponse("/dashboard", status_code=307)

    @app.get("/healthcheck", response_class=PlainTextResponse)
    def healthcheck():
        return "OK"

    @app.get("/readycheck")
    def readycheck():
        checks = readiness()
        ready = all(checks.values())
        return JSONResponse({"status": "ready" if ready else "degraded", "checks": checks,
            "scope": "core_api_dependencies"}, status_code=200 if ready else 503)
