"""FastAPI application factory (modular monolith: API + webhook ingestion)."""

import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import func, select, text

from app.api.routes import admin, auth, billing, dashboard, dev, instagram, rules, webhooks
from app.core.config import get_settings
from app.core.db import SessionLocal, utcnow
from app.core.logging import configure_logging, log, request_id_var
from app.models import OutboxJob
from app.services.billing import seed_plans

logger = logging.getLogger("app")


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    configure_logging(s.log_level)
    if s.sentry_dsn:
        log(logger, logging.INFO, "SENTRY_DSN set; install sentry-sdk and init here to enable error reporting")
    db = SessionLocal()
    try:
        seed_plans(db)  # idempotent: inserts the initial catalogue only if missing
        db.commit()
    finally:
        db.close()
    if s.inline_worker and not s.is_production:
        from app.workers.run import start_inline_thread

        start_inline_thread()
        log(logger, logging.INFO, "inline worker started (development only)")
    log(logger, logging.INFO, "api started", environment=s.environment, meta_mode=s.meta_mode,
        payments_mode=s.payments_mode)
    yield
    log(logger, logging.INFO, "api stopping")


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(
        title="CommentLink API",
        version="0.6.0",
        lifespan=lifespan,
        docs_url=None if s.is_production else "/docs",
        redoc_url=None,
        openapi_url=None if s.is_production else "/openapi.json",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=s.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "X-CSRF-Token", "X-Workspace-Id"],
    )

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        rid = request.headers.get("X-Request-Id") or uuid.uuid4().hex
        token = request_id_var.set(rid[:64])
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            logger.exception("unhandled error")
            response = JSONResponse({"detail": "Internal server error", "request_id": rid}, status_code=500)
        duration_ms = round((time.perf_counter() - start) * 1000, 1)
        response.headers["X-Request-Id"] = rid
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers.setdefault("Cache-Control", "no-store")
        if s.is_production:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        if not request.url.path.startswith(("/health", "/ready")):
            # Path only (no query string: may contain OAuth codes/state).
            log(logger, logging.INFO, "request", method=request.method, path=request.url.path,
                status=response.status_code, duration_ms=duration_ms)
        request_id_var.reset(token)
        return response

    for r in (auth.router, instagram.router, rules.router, dashboard.router, billing.router,
              admin.router, webhooks.router, dev.router):
        app.include_router(r)

    @app.get("/health", tags=["ops"])
    def health() -> dict:
        """Liveness: the process is up."""
        return {"status": "ok"}

    @app.get("/ready", tags=["ops"])
    def ready() -> JSONResponse:
        """Readiness: DB reachable; reports queue backlog."""
        db = SessionLocal()
        try:
            db.execute(text("SELECT 1"))
            oldest = db.scalar(select(func.min(OutboxJob.due_at)).where(OutboxJob.state == "pending",
                                                                        OutboxJob.due_at <= utcnow()))
            age = int((utcnow() - oldest).total_seconds()) if oldest else 0
            return JSONResponse({"status": "ready", "database": "ok", "queue_age_seconds": age})
        except Exception:  # noqa: BLE001
            logger.exception("readiness check failed")
            return JSONResponse({"status": "unavailable", "database": "error"}, status_code=503)
        finally:
            db.close()

    return app


app = create_app()
