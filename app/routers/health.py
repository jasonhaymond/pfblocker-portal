"""Container and orchestration health endpoints."""

from fastapi import APIRouter
from sqlalchemy import text

from app.database import SessionLocal
from app.version import __version__

router = APIRouter(tags=["health"])


@router.get("/health/live")
def live() -> dict[str, object]:
    return {"status": "ok", "version": __version__}


@router.get("/health/ready")
def ready() -> dict[str, object]:
    with SessionLocal() as db:
        db.execute(text("SELECT 1"))
    return {"status": "ready", "version": __version__}
