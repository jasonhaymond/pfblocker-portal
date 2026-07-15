"""Reusable FastAPI authorization and network-policy dependencies."""

from __future__ import annotations

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AdminRole, AdminUser, NetworkClass
from app.networks import classify_ip, get_client_ip
from app.services.settings import SettingsService


def client_context(request: Request, db: Session = Depends(get_db)) -> tuple[str, NetworkClass]:
    ip = get_client_ip(request)
    settings = SettingsService(db)
    network = classify_ip(ip, settings.staff_subnets(), settings.guest_subnets())
    return ip, network


def require_private_network(
    context: tuple[str, NetworkClass] = Depends(client_context),
) -> tuple[str, NetworkClass]:
    if context[1] == NetworkClass.UNKNOWN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Private network access required."
        )
    return context


def require_staff_network(
    context: tuple[str, NetworkClass] = Depends(client_context),
) -> tuple[str, NetworkClass]:
    if context[1] != NetworkClass.STAFF:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Staff network access required."
        )
    return context


def current_admin(
    request: Request,
    db: Session = Depends(get_db),
    _context: tuple[str, NetworkClass] = Depends(require_staff_network),
) -> AdminUser:
    admin_id = request.session.get("admin_id")
    admin = db.get(AdminUser, admin_id) if admin_id else None
    if admin is None or not admin.active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Administrator login required."
        )
    return admin


def require_full_admin(admin: AdminUser = Depends(current_admin)) -> AdminUser:
    if admin.role != AdminRole.FULL_ADMIN.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Full administrator access required."
        )
    return admin
