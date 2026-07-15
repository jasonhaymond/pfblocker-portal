"""FastAPI application factory and lifecycle."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.config import bootstrap
from app.database import Base, SessionLocal, engine
from app.routers import admin, health, public, setup
from app.services.scheduler import scheduler
from app.services.settings import seed_settings
from app.version import DISPLAY_TITLE, __version__


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_settings(db)
    await scheduler.start()
    try:
        yield
    finally:
        await scheduler.stop()


app = FastAPI(
    title=DISPLAY_TITLE,
    version=__version__,
    lifespan=lifespan,
    docs_url="/api/docs" if bootstrap.environment != "production" else None,
    redoc_url=None,
)

app.add_middleware(
    SessionMiddleware,
    secret_key=bootstrap.app_secret_key or "development-only-secret",
    same_site="strict",
    https_only=bootstrap.public_url.startswith("https://"),
    max_age=8 * 60 * 60,
)
if bootstrap.trusted_hosts:
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(bootstrap.trusted_hosts))

app.mount("/static", StaticFiles(directory="app/static"), name="static")
app.include_router(health.router)
app.include_router(setup.router)
app.include_router(public.router)
app.include_router(admin.router)

templates = Jinja2Templates(directory="app/templates")


@app.exception_handler(403)
async def forbidden(request: Request, exc: Exception):
    return templates.TemplateResponse(
        request,
        "error.html",
        {
            "request": request,
            "portal_name": "pfBlocker Portal",
            "status_code": 403,
            "message": getattr(exc, "detail", "Access denied."),
        },
        status_code=403,
    )


@app.exception_handler(404)
async def not_found(request: Request, exc: Exception):
    return templates.TemplateResponse(
        request,
        "error.html",
        {
            "request": request,
            "portal_name": "pfBlocker Portal",
            "status_code": 404,
            "message": getattr(exc, "detail", "Page not found."),
        },
        status_code=404,
    )
