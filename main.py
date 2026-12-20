from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from starlette.middleware.sessions import SessionMiddleware
from starlette.staticfiles import StaticFiles

from app.database import SessionLocal, ensure_schema_extensions as initialize_schema_extensions
from app.routes import ROUTE_PREFIX, router, _render


ARTIFACT_DIR = Path(__file__).resolve().parent
BASE_PATH = os.getenv("BASE_PATH", "/").strip()
STATIC_URL = f"{ROUTE_PREFIX}/static" if ROUTE_PREFIX else "/static"
APP_ENV = os.getenv("APP_ENV", "development").lower()
SESSION_SECRET = os.getenv("SESSION_SECRET", "")
if not SESSION_SECRET and APP_ENV == "production":
    raise RuntimeError("SESSION_SECRET must be configured in production.")
SESSION_SECRET = SESSION_SECRET or "local-demo-session-secret-change-before-deploy"

app = FastAPI(
    title="ОмскСпецТех",
    description="Агрегатор аренды спецтехники и грузоперевозок в Омске и области.",
    version="1.0.0",
    docs_url=f"{ROUTE_PREFIX}/docs" if ROUTE_PREFIX else "/docs",
    openapi_url=f"{ROUTE_PREFIX}/openapi.json" if ROUTE_PREFIX else "/openapi.json",
)
app.add_middleware(
    SessionMiddleware,
    secret_key=SESSION_SECRET,
    session_cookie="omsk_spetstech_session",
    same_site="lax",
    https_only=APP_ENV == "production",
    max_age=60 * 60 * 24 * 14,
)
app.mount(STATIC_URL, StaticFiles(directory=str(ARTIFACT_DIR / "static")), name="static")
app.include_router(router)


@app.on_event("startup")
def ensure_schema_extensions() -> None:
    initialize_schema_extensions()


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    return response


@app.exception_handler(HTTPException)
async def http_error_handler(request: Request, exc: HTTPException) -> Response:
    if "/api/" in request.url.path or request.url.path.endswith("/healthz"):
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail},
            headers=exc.headers,
        )
    with SessionLocal() as db:
        return _render(
            request,
            "error.html",
            db,
            status_code=exc.status_code,
            error=str(exc.detail),
            error_code=exc.status_code,
        )


@app.exception_handler(404)
async def not_found_handler(request: Request, exc: Exception) -> HTMLResponse:
    with SessionLocal() as db:
        return _render(
            request,
            "error.html",
            db,
            status_code=404,
            error="Страница не найдена.",
            error_code=404,
        )
