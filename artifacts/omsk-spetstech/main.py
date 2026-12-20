from __future__ import annotations

import logging
import os
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from starlette.middleware.gzip import GZipMiddleware
from starlette.middleware.sessions import SessionMiddleware
from starlette.staticfiles import StaticFiles

from app.database import ensure_schema_extensions as initialize_schema_extensions
from app.routes import ROUTE_PREFIX, router, templates
from app.services.assets import static_asset_version
from app.services.seo import LOCAL_BUSINESS_SCHEMA, absolute_site_url, canonical_url


ARTIFACT_DIR = Path(__file__).resolve().parent
logger = logging.getLogger("omsk-spetstech")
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
app.add_middleware(GZipMiddleware, minimum_size=500)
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
    if request.url.path == STATIC_URL or request.url.path.startswith(f"{STATIC_URL}/"):
        response.headers["Cache-Control"] = "public, max-age=86400"
    return response


def _error_page(request: Request, status_code: int, message: str) -> HTMLResponse:
    asset_version = static_asset_version()
    return templates.TemplateResponse(
        request=request,
        name="error.html",
        context={
            "request": request,
            "base_path": ROUTE_PREFIX,
            "csrf_token": "",
            "current_user": None,
            "user": None,
            "person": None,
            "flash": None,
            "canonical_url": canonical_url(request, ROUTE_PREFIX),
            "og_image_url": (
                f"{absolute_site_url(request, '/static/images/hero-omsk-equipment.jpg', ROUTE_PREFIX)}"
                f"?v={asset_version}"
            ),
            "static_version": asset_version,
            "local_business_schema": LOCAL_BUSINESS_SCHEMA,
            "status_code": status_code,
            "error_title": (
                "Страница не найдена."
                if status_code == 404
                else "Ошибка сервера."
                if status_code >= 500
                else "Не удалось выполнить запрос."
            ),
            "error_message": message,
            "error_code": status_code,
        },
        status_code=status_code,
    )


@app.exception_handler(HTTPException)
async def http_error_handler(request: Request, exc: HTTPException) -> Response:
    if "/api/" in request.url.path or request.url.path.endswith(("/healthz", "/health")):
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail},
            headers=exc.headers,
        )
    return _error_page(request, exc.status_code, str(exc.detail))


@app.exception_handler(404)
async def not_found_handler(request: Request, exc: Exception) -> HTMLResponse:
    if "/api/" in request.url.path:
        return JSONResponse(status_code=404, content={"detail": "Страница не найдена."})
    return _error_page(request, 404, "Страница не найдена.")


@app.exception_handler(Exception)
async def internal_server_error_handler(request: Request, exc: Exception) -> Response:
    logger.error(
        "Unhandled server exception on %s",
        request.url.path,
        exc_info=(type(exc), exc, exc.__traceback__),
    )
    if "/api/" in request.url.path:
        return JSONResponse(
            status_code=500,
            content={"detail": "Внутренняя ошибка сервера. Повторите попытку позже."},
        )
    return _error_page(
        request,
        500,
        "Сервис временно не может обработать запрос. Попробуйте ещё раз позже.",
    )
