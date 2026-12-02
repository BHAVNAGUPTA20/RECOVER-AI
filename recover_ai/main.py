"""FastAPI application factory."""
from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from .core.config import VERSION, get_settings
from .core.db import get_engine
from .api.routers import admin, auth, clinical, governance, interop, portal, quality, sysadmin


class JsonFormatter(logging.Formatter):
    def format(self, record):
        base = {"ts": self.formatTime(record), "level": record.levelname, "logger": record.name, "msg": record.getMessage()}
        for k in ("request_id", "path", "status", "ms", "tasks_created"):
            if hasattr(record, k):
                base[k] = getattr(record, k)
        return json.dumps(base)


def configure_logging() -> None:
    h = logging.StreamHandler()
    h.setFormatter(JsonFormatter())
    root = logging.getLogger("recover")
    root.handlers = [h]
    root.setLevel(get_settings().log_level)
    root.propagate = False


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    task = None
    if s.background_jobs:
        from .jobs import scheduler
        task = asyncio.create_task(scheduler(s.job_interval_seconds))
    yield
    if task:
        task.cancel()


def create_app() -> FastAPI:
    configure_logging()
    s = get_settings()
    app = FastAPI(
        title="RECOVER AI API", version=VERSION, lifespan=lifespan,
        description=("Surgical Recovery Intelligence Platform. SYNTHETIC DEMONSTRATION BUILD — not a medical device, "
                     "not validated clinical decision support. All permissions are enforced server-side."),
        docs_url="/api/docs", redoc_url="/api/redoc", openapi_url="/api/openapi.json",
    )
    log = logging.getLogger("recover.http")

    @app.middleware("http")
    async def security_and_logging(request: Request, call_next):
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
        start = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Request-ID"] = rid
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if not request.url.path.startswith("/api/docs") and not request.url.path.startswith("/api/redoc"):
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
                "font-src 'self' https://fonts.gstatic.com data:; script-src 'self'; connect-src 'self'; frame-ancestors 'none'")
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
            log.info("request", extra={"request_id": rid, "path": f"{request.method} {request.url.path}",
                                       "status": response.status_code, "ms": round((time.perf_counter() - start) * 1000, 1)})
        return response

    for r in (auth, clinical, portal, admin, governance, quality, sysadmin, interop):
        app.include_router(r.router)

    @app.get("/api/health", tags=["ops"])
    def health():
        try:
            with get_engine().connect() as c:
                c.execute(text("SELECT 1"))
            db_ok = True
        except Exception:
            db_ok = False
        return JSONResponse({"status": "ok" if db_ok else "degraded", "database": db_ok, "version": VERSION,
                             "environment": s.environment, "demo_mode": s.demo_mode, "abdm_mode": s.abdm_mode},
                            status_code=200 if db_ok else 503)

    dist: Path = s.frontend_dist
    if dist.exists():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        def spa(full_path: str):
            if full_path.startswith("api/"):
                return JSONResponse({"detail": "Not found"}, status_code=404)
            candidate = (dist / full_path).resolve()
            if full_path and candidate.is_file() and dist.resolve() in candidate.parents:
                return FileResponse(candidate)
            return FileResponse(dist / "index.html")
    return app
