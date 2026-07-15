"""First-run administrator bootstrap."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_staff_network
from app.models import AdminRole, AdminUser, NetworkClass
from app.security import (
    cipher,
    ensure_csrf_token,
    generate_totp_secret,
    hash_password,
    login_admin,
    totp_uri,
    validate_csrf,
    verify_totp,
)
from app.services.audit import audit
from app.services.settings import SettingsService

router = APIRouter(prefix="/setup")
templates = Jinja2Templates(directory="app/templates")


def _has_admin(db: Session) -> bool:
    return db.query(AdminUser).count() > 0


@router.get("", response_class=HTMLResponse)
def setup_form(
    request: Request,
    db: Session = Depends(get_db),
    context: tuple[str, NetworkClass] = Depends(require_staff_network),
):
    if _has_admin(db):
        return RedirectResponse("/admin/login", status_code=status.HTTP_303_SEE_OTHER)
    secret = request.session.get("setup_totp_secret") or generate_totp_secret()
    request.session["setup_totp_secret"] = secret
    portal_name = SettingsService(db).get("portal_name", "pfBlocker Portal")
    return templates.TemplateResponse(
        request,
        "setup.html",
        {
            "request": request,
            "portal_name": portal_name,
            "csrf_token": ensure_csrf_token(request),
            "totp_secret": secret,
            "totp_uri": totp_uri(secret, "admin", portal_name),
            "client_ip": context[0],
            "error": None,
        },
    )


@router.post("", response_class=HTMLResponse)
def create_admin(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    password_confirm: str = Form(...),
    totp_code: str = Form(...),
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
    context: tuple[str, NetworkClass] = Depends(require_staff_network),
):
    validate_csrf(request, csrf_token)
    if _has_admin(db):
        return RedirectResponse("/admin/login", status_code=status.HTTP_303_SEE_OTHER)
    secret = request.session.get("setup_totp_secret")
    error: str | None = None
    if not secret:
        error = "The setup session expired. Reload the page and try again."
    elif len(username.strip()) < 3:
        error = "Administrator username must contain at least three characters."
    elif password != password_confirm:
        error = "Passwords do not match."
    elif not verify_totp(secret, totp_code):
        error = "The authenticator code is invalid. Check the device clock and try again."

    try:
        password_hash = hash_password(password) if error is None else ""
    except ValueError as exc:
        error = str(exc)
        password_hash = ""

    if error:
        portal_name = SettingsService(db).get("portal_name", "pfBlocker Portal")
        return templates.TemplateResponse(
            request,
            "setup.html",
            {
                "request": request,
                "portal_name": portal_name,
                "csrf_token": ensure_csrf_token(request),
                "totp_secret": secret or "",
                "totp_uri": totp_uri(secret or "", username or "admin", portal_name),
                "client_ip": context[0],
                "error": error,
            },
            status_code=400,
        )

    assert isinstance(secret, str)
    admin = AdminUser(
        username=username.strip(),
        password_hash=password_hash,
        totp_secret_encrypted=cipher.encrypt(secret),
        role=AdminRole.FULL_ADMIN.value,
    )
    db.add(admin)
    db.commit()
    db.refresh(admin)
    audit(
        db,
        "administrator_bootstrapped",
        actor_type="admin",
        actor_identifier=admin.username,
        source_ip=context[0],
    )
    request.session.pop("setup_totp_secret", None)
    login_admin(request, admin.id)
    return RedirectResponse("/admin", status_code=status.HTTP_303_SEE_OTHER)
