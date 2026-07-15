"""Protected administrator dashboard and workflow actions."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, datetime
from urllib.parse import quote_plus

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import current_admin, require_full_admin, require_staff_network
from app.models import (
    AccessGrant,
    AccessRequest,
    AdminUser,
    AuditEvent,
    GrantKind,
    IntegrationState,
    NetworkClass,
    RequestStatus,
)
from app.security import (
    cipher,
    ensure_csrf_token,
    login_admin,
    logout_admin,
    validate_csrf,
    verify_password,
    verify_totp,
)
from app.services.access import AccessService, AccessWorkflowError
from app.services.audit import audit
from app.services.integration import probe, synchronize
from app.services.notifications import NotificationService
from app.services.settings import SettingsService

router = APIRouter(prefix="/admin")
templates = Jinja2Templates(directory="app/templates")


def _ctx(
    request: Request,
    db: Session,
    admin: AdminUser | None = None,
    **extra: object,
) -> dict[str, object]:
    settings = SettingsService(db)
    return {
        "request": request,
        "portal_name": settings.get("portal_name", "pfBlocker Portal"),
        "csrf_token": ensure_csrf_token(request),
        "admin": admin,
        **extra,
    }


def _request_or_404(db: Session, request_id: str) -> AccessRequest:
    item = db.get(AccessRequest, request_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Request not found.")
    return item


@router.get("/login", response_class=HTMLResponse)
def login_form(
    request: Request,
    db: Session = Depends(get_db),
    _context: tuple[str, NetworkClass] = Depends(require_staff_network),
):
    if db.query(AdminUser).count() == 0:
        return RedirectResponse("/setup", status_code=status.HTTP_303_SEE_OTHER)
    return templates.TemplateResponse(
        request,
        "login.html",
        _ctx(request, db, error=None),
    )


@router.post("/login", response_class=HTMLResponse)
def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    totp_code: str = Form(...),
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
    context: tuple[str, NetworkClass] = Depends(require_staff_network),
):
    validate_csrf(request, csrf_token)
    admin = db.query(AdminUser).filter(AdminUser.username == username.strip()).one_or_none()
    valid = (
        admin is not None
        and admin.active
        and verify_password(admin.password_hash, password)
        and verify_totp(cipher.decrypt(admin.totp_secret_encrypted), totp_code)
    )
    if not valid or admin is None:
        audit(
            db,
            "admin_login_failed",
            actor_type="anonymous",
            actor_identifier=username.strip(),
            source_ip=context[0],
        )
        return templates.TemplateResponse(
            request,
            "login.html",
            _ctx(request, db, error="Invalid username, password, or authenticator code."),
            status_code=401,
        )
    admin.last_login_at = datetime.now(UTC)
    db.commit()
    login_admin(request, admin.id)
    audit(
        db,
        "admin_login_succeeded",
        actor_type="admin",
        actor_identifier=admin.username,
        source_ip=context[0],
    )
    return RedirectResponse("/admin", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/logout")
def logout(
    request: Request,
    csrf_token: str = Form(...),
    admin: AdminUser = Depends(current_admin),
    db: Session = Depends(get_db),
):
    validate_csrf(request, csrf_token)
    audit(db, "admin_logout", actor_type="admin", actor_identifier=admin.username)
    logout_admin(request)
    return RedirectResponse("/admin/login", status_code=status.HTTP_303_SEE_OTHER)


@router.get("", response_class=HTMLResponse)
def dashboard(
    request: Request,
    admin: AdminUser = Depends(current_admin),
    db: Session = Depends(get_db),
):
    pending = (
        db.query(AccessRequest)
        .filter(
            AccessRequest.status.in_(
                [RequestStatus.PENDING.value, RequestStatus.NEEDS_INFORMATION.value]
            )
        )
        .count()
    )
    temporary = (
        db.query(AccessGrant)
        .filter(
            AccessGrant.active.is_(True),
            AccessGrant.kind == GrantKind.TEMPORARY_ALLOW.value,
            or_(AccessGrant.expires_at.is_(None), AccessGrant.expires_at > datetime.now(UTC)),
        )
        .count()
    )
    permanent = (
        db.query(AccessGrant)
        .filter(
            AccessGrant.active.is_(True),
            AccessGrant.kind.in_([GrantKind.PERMANENT_ALLOW.value, GrantKind.MANUAL_ALLOW.value]),
        )
        .count()
    )
    blocked = (
        db.query(AccessGrant)
        .filter(AccessGrant.active.is_(True), AccessGrant.kind == GrantKind.MANUAL_BLOCK.value)
        .count()
    )
    recent = db.query(AccessRequest).order_by(AccessRequest.created_at.desc()).limit(10).all()
    integrations = db.query(IntegrationState).order_by(IntegrationState.target).all()
    return templates.TemplateResponse(
        request,
        "admin/dashboard.html",
        _ctx(
            request,
            db,
            admin,
            counts={
                "pending": pending,
                "temporary": temporary,
                "permanent": permanent,
                "blocked": blocked,
            },
            recent=recent,
            integrations=integrations,
        ),
    )


@router.get("/requests", response_class=HTMLResponse)
def list_requests(
    request: Request,
    status_filter: str = "",
    admin: AdminUser = Depends(current_admin),
    db: Session = Depends(get_db),
):
    query = db.query(AccessRequest)
    if status_filter:
        query = query.filter(AccessRequest.status == status_filter)
    items = query.order_by(AccessRequest.created_at.desc()).limit(500).all()
    return templates.TemplateResponse(
        request,
        "admin/requests.html",
        _ctx(request, db, admin, items=items, status_filter=status_filter),
    )


@router.get("/requests/{request_id}", response_class=HTMLResponse)
def request_detail(
    request_id: str,
    request: Request,
    admin: AdminUser = Depends(current_admin),
    db: Session = Depends(get_db),
):
    item = _request_or_404(db, request_id)
    return templates.TemplateResponse(
        request,
        "admin/request_detail.html",
        _ctx(request, db, admin, item=item),
    )


@router.post("/requests/{request_id}/approve")
def approve_request(
    request_id: str,
    request: Request,
    note: str = Form(""),
    csrf_token: str = Form(...),
    admin: AdminUser = Depends(current_admin),
    db: Session = Depends(get_db),
):
    validate_csrf(request, csrf_token)
    item = _request_or_404(db, request_id)
    return _action_redirect(
        request_id, lambda: AccessService(db).approve_permanent(item, admin, note)
    )


@router.post("/requests/{request_id}/reject")
def reject_request(
    request_id: str,
    request: Request,
    reason: str = Form(...),
    security_rejection: str = Form(""),
    csrf_token: str = Form(...),
    admin: AdminUser = Depends(current_admin),
    db: Session = Depends(get_db),
):
    validate_csrf(request, csrf_token)
    item = _request_or_404(db, request_id)
    return _action_redirect(
        request_id,
        lambda: AccessService(db).reject(item, admin, reason, security_rejection == "on"),
    )


@router.post("/requests/{request_id}/needs-information")
def needs_information(
    request_id: str,
    request: Request,
    message: str = Form(...),
    csrf_token: str = Form(...),
    admin: AdminUser = Depends(current_admin),
    db: Session = Depends(get_db),
):
    validate_csrf(request, csrf_token)
    item = _request_or_404(db, request_id)
    return _action_redirect(
        request_id,
        lambda: AccessService(db).needs_information(item, admin, message),
    )


@router.post("/requests/{request_id}/extend")
def extend_request(
    request_id: str,
    request: Request,
    hours: int = Form(...),
    note: str = Form(""),
    csrf_token: str = Form(...),
    admin: AdminUser = Depends(current_admin),
    db: Session = Depends(get_db),
):
    validate_csrf(request, csrf_token)
    item = _request_or_404(db, request_id)
    return _action_redirect(
        request_id,
        lambda: AccessService(db).extend_temporary(item, admin, hours, note),
    )


def _action_redirect(request_id: str, action: Callable[[], object]) -> RedirectResponse:
    try:
        action()
    except AccessWorkflowError as exc:
        return RedirectResponse(
            f"/admin/requests/{request_id}?error={str(exc)}",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    return RedirectResponse(f"/admin/requests/{request_id}", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/domains", response_class=HTMLResponse)
def domains(
    request: Request,
    admin: AdminUser = Depends(current_admin),
    db: Session = Depends(get_db),
):
    grants = db.query(AccessGrant).order_by(AccessGrant.created_at.desc()).limit(1000).all()
    return templates.TemplateResponse(
        request,
        "admin/domains.html",
        _ctx(request, db, admin, grants=grants, error=request.query_params.get("error")),
    )


@router.post("/domains/add")
def add_domain(
    request: Request,
    hostname: str = Form(...),
    action: str = Form(...),
    notes: str = Form(""),
    expires_hours: str = Form(""),
    csrf_token: str = Form(...),
    admin: AdminUser = Depends(require_full_admin),
    db: Session = Depends(get_db),
):
    validate_csrf(request, csrf_token)
    kind = GrantKind.MANUAL_ALLOW if action == "allow" else GrantKind.MANUAL_BLOCK
    hours = int(expires_hours) if expires_hours.strip() else None
    try:
        AccessService(db).manual_grant(
            hostname_raw=hostname,
            kind=kind,
            admin=admin,
            notes=notes,
            expires_hours=hours,
        )
    except (AccessWorkflowError, ValueError) as exc:
        return RedirectResponse(
            f"/admin/domains?error={str(exc)}", status_code=status.HTTP_303_SEE_OTHER
        )
    return RedirectResponse("/admin/domains", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/domains/{grant_id}/revoke")
def revoke_domain(
    grant_id: str,
    request: Request,
    reason: str = Form("Administrator revocation"),
    csrf_token: str = Form(...),
    admin: AdminUser = Depends(require_full_admin),
    db: Session = Depends(get_db),
):
    validate_csrf(request, csrf_token)
    grant = db.get(AccessGrant, grant_id)
    if grant is None:
        raise HTTPException(status_code=404, detail="Grant not found.")
    try:
        AccessService(db).revoke_hostname(grant.hostname, admin, reason)
    except AccessWorkflowError as exc:
        return RedirectResponse(
            f"/admin/domains?error={str(exc)}", status_code=status.HTTP_303_SEE_OTHER
        )
    return RedirectResponse("/admin/domains", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/settings", response_class=HTMLResponse)
def settings_form(
    request: Request,
    admin: AdminUser = Depends(require_full_admin),
    db: Session = Depends(get_db),
):
    service = SettingsService(db)
    values = service.all_public()
    return templates.TemplateResponse(
        request,
        "admin/settings.html",
        _ctx(request, db, admin, values=values, saved=request.query_params.get("saved")),
    )


@router.post("/settings")
def update_settings(
    request: Request,
    portal_name: str = Form(...),
    public_url: str = Form(...),
    staff_subnets: str = Form(...),
    guest_subnets: str = Form(...),
    temporary_access_hours: int = Form(...),
    rate_limit_per_ip_hour: int = Form(...),
    duplicate_cooldown_minutes: int = Form(...),
    notification_recipients: str = Form(""),
    daily_summary_enabled: str = Form(""),
    daily_summary_hour: int = Form(8),
    smtp_enabled: str = Form(""),
    smtp_host: str = Form(""),
    smtp_port: int = Form(587),
    smtp_username: str = Form(""),
    smtp_password: str = Form(""),
    smtp_from_address: str = Form(""),
    smtp_reply_to: str = Form(""),
    smtp_use_starttls: str = Form(""),
    webhook_enabled: str = Form(""),
    webhook_url: str = Form(""),
    webhook_secret: str = Form(""),
    integration_mode: str = Form("mock"),
    pfsense_hosts: str = Form(""),
    compatibility_override: str = Form(""),
    blacklist_feed_token: str = Form(""),
    csrf_token: str = Form(...),
    admin: AdminUser = Depends(require_full_admin),
    db: Session = Depends(get_db),
):
    validate_csrf(request, csrf_token)
    service = SettingsService(db)
    updates = {
        "portal_name": portal_name.strip(),
        "public_url": public_url.rstrip("/"),
        "staff_subnets": [item.strip() for item in staff_subnets.split(",") if item.strip()],
        "guest_subnets": [item.strip() for item in guest_subnets.split(",") if item.strip()],
        "temporary_access_hours": max(1, min(168, temporary_access_hours)),
        "rate_limit_per_ip_hour": max(1, min(1000, rate_limit_per_ip_hour)),
        "duplicate_cooldown_minutes": max(0, min(1440, duplicate_cooldown_minutes)),
        "notification_recipients": notification_recipients.strip(),
        "daily_summary_enabled": daily_summary_enabled == "on",
        "daily_summary_hour": max(0, min(23, daily_summary_hour)),
        "smtp_enabled": smtp_enabled == "on",
        "smtp_host": smtp_host.strip(),
        "smtp_port": smtp_port,
        "smtp_username": smtp_username.strip(),
        "smtp_from_address": smtp_from_address.strip(),
        "smtp_reply_to": smtp_reply_to.strip(),
        "smtp_use_starttls": smtp_use_starttls == "on",
        "webhook_enabled": webhook_enabled == "on",
        "webhook_url": webhook_url.strip(),
        "integration_mode": integration_mode if integration_mode in {"mock", "ssh"} else "mock",
        "pfsense_hosts": [item.strip() for item in pfsense_hosts.split(",") if item.strip()],
        "compatibility_override": compatibility_override == "on",
    }
    for key, value in updates.items():
        service.set(key, value, admin.id)
    if smtp_password:
        service.set("smtp_password", smtp_password, admin.id, encrypted=True)
    if webhook_secret:
        service.set("webhook_secret", webhook_secret, admin.id, encrypted=True)
    if blacklist_feed_token:
        service.set("blacklist_feed_token", blacklist_feed_token, admin.id, encrypted=True)
    audit(
        db,
        "settings_updated",
        actor_type="admin",
        actor_identifier=admin.username,
        details={"keys": sorted(updates)},
    )
    return RedirectResponse("/admin/settings?saved=1", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/settings/test-notifications")
def test_notifications(
    request: Request,
    csrf_token: str = Form(...),
    admin: AdminUser = Depends(require_full_admin),
    db: Session = Depends(get_db),
):
    validate_csrf(request, csrf_token)
    NotificationService(db).send_admin_event(
        "pfBlocker Portal notification test",
        "This is a test notification from the administrator portal.",
        {"test": True, "admin": admin.username},
    )
    return RedirectResponse("/admin/settings?saved=test", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/integration/probe")
def integration_probe(
    request: Request,
    csrf_token: str = Form(...),
    admin: AdminUser = Depends(require_full_admin),
    db: Session = Depends(get_db),
):
    validate_csrf(request, csrf_token)
    results = probe(db)
    audit(
        db,
        "integration_probe",
        actor_type="admin",
        actor_identifier=admin.username,
        details={"results": [asdict(result) for result in results]},
    )
    message = " | ".join(f"{r.target}: {r.message}" for r in results)
    return RedirectResponse(
        f"/admin/settings?saved={quote_plus(message)}", status_code=status.HTTP_303_SEE_OTHER
    )


@router.post("/integration/sync")
def integration_sync(
    request: Request,
    csrf_token: str = Form(...),
    admin: AdminUser = Depends(require_full_admin),
    db: Session = Depends(get_db),
):
    validate_csrf(request, csrf_token)
    results = synchronize(db)
    audit(
        db,
        "integration_manual_sync",
        actor_type="admin",
        actor_identifier=admin.username,
        details={"results": [asdict(result) for result in results]},
    )
    return RedirectResponse("/admin", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/audit", response_class=HTMLResponse)
def audit_log(
    request: Request,
    admin: AdminUser = Depends(require_full_admin),
    db: Session = Depends(get_db),
):
    events = db.query(AuditEvent).order_by(AuditEvent.created_at.desc()).limit(1000).all()
    parsed = [(event, json.loads(event.details_json or "{}")) for event in events]
    return templates.TemplateResponse(
        request,
        "admin/audit.html",
        _ctx(request, db, admin, events=parsed),
    )
