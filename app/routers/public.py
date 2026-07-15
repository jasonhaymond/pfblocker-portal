"""Anonymous requester, status, block-page, and managed-feed routes."""

from __future__ import annotations

import secrets
from datetime import UTC, datetime

from email_validator import EmailNotValidError, validate_email
from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_private_network, require_staff_network
from app.models import AccessGrant, AccessRequest, GrantKind, NetworkClass, RequestType
from app.security import ensure_csrf_token, validate_csrf
from app.services.access import AccessService, AccessWorkflowError, RateLimitExceeded
from app.services.settings import SettingsService

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")


def _base_context(request: Request, db: Session, **extra: object) -> dict[str, object]:
    settings = SettingsService(db)
    return {
        "request": request,
        "portal_name": settings.get("portal_name", "pfBlocker Portal"),
        "csrf_token": ensure_csrf_token(request),
        **extra,
    }


@router.get("/", include_in_schema=False)
def index() -> RedirectResponse:
    return RedirectResponse("/request", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/request", response_class=HTMLResponse)
def request_form(
    request: Request,
    hostname: str = Query(""),
    intent: str = Query(""),
    db: Session = Depends(get_db),
    context: tuple[str, NetworkClass] = Depends(require_private_network),
):
    template = "guest_request.html" if context[1] == NetworkClass.GUEST else "request.html"
    return templates.TemplateResponse(
        request,
        template,
        _base_context(
            request,
            db,
            hostname=hostname,
            client_ip=context[0],
            network=context[1].value,
            temporary_hours=int(SettingsService(db).get("temporary_access_hours", 5)),
            intent=intent if intent in {"temporary", "permanent"} else "",
            error=None,
        ),
    )


@router.post("/request", response_class=HTMLResponse)
def submit_request(
    request: Request,
    requester_name: str = Form(...),
    website: str = Form(...),
    action: str = Form("request"),
    requester_email: str = Form(""),
    reason: str = Form(""),
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
    context: tuple[str, NetworkClass] = Depends(require_private_network),
):
    validate_csrf(request, csrf_token)
    email: str | None = None
    if requester_email.strip():
        try:
            email = validate_email(requester_email.strip(), check_deliverability=False).normalized
        except EmailNotValidError as exc:
            return _render_form_error(
                request, db, context, website, f"Invalid email address: {exc}"
            )

    if context[1] == NetworkClass.GUEST:
        request_type = RequestType.GUEST
    elif action == "temporary":
        request_type = RequestType.TEMPORARY
    elif action == "permanent":
        request_type = RequestType.PERMANENT
    else:
        return _render_form_error(request, db, context, website, "Choose a valid request action.")

    try:
        outcome = AccessService(db).create_request(
            requester_name=requester_name,
            requester_email=email,
            reason=reason or None,
            raw_website=website,
            source_ip=context[0],
            source_network=context[1],
            request_type=request_type,
        )
    except (AccessWorkflowError, RateLimitExceeded) as exc:
        return _render_form_error(request, db, context, website, str(exc))

    if context[1] == NetworkClass.GUEST:
        return templates.TemplateResponse(
            request,
            "guest_success.html",
            _base_context(request, db, hostname=outcome.request.hostname),
        )
    return templates.TemplateResponse(
        request,
        "request_success.html",
        _base_context(
            request,
            db,
            access_request=outcome.request,
            merged=outcome.merged,
            integration_message=outcome.integration_message,
        ),
    )


def _render_form_error(
    request: Request,
    db: Session,
    context: tuple[str, NetworkClass],
    hostname: str,
    error: str,
):
    template = "guest_request.html" if context[1] == NetworkClass.GUEST else "request.html"
    return templates.TemplateResponse(
        request,
        template,
        _base_context(
            request,
            db,
            hostname=hostname,
            client_ip=context[0],
            network=context[1].value,
            temporary_hours=int(SettingsService(db).get("temporary_access_hours", 5)),
            error=error,
        ),
        status_code=status.HTTP_400_BAD_REQUEST,
    )


@router.get("/status/{public_token}", response_class=HTMLResponse)
def request_status(
    public_token: str,
    request: Request,
    db: Session = Depends(get_db),
    _context: tuple[str, NetworkClass] = Depends(require_staff_network),
):
    access_request = (
        db.query(AccessRequest).filter(AccessRequest.public_token == public_token).one_or_none()
    )
    if access_request is None:
        raise HTTPException(status_code=404, detail="Request not found.")
    return templates.TemplateResponse(
        request,
        "status.html",
        _base_context(request, db, access_request=access_request),
    )


@router.post("/status/{public_token}/still-blocked", response_class=HTMLResponse)
def still_blocked(
    public_token: str,
    request: Request,
    website: str = Form(...),
    reason: str = Form(""),
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
    context: tuple[str, NetworkClass] = Depends(require_staff_network),
):
    validate_csrf(request, csrf_token)
    original = (
        db.query(AccessRequest).filter(AccessRequest.public_token == public_token).one_or_none()
    )
    if original is None:
        raise HTTPException(status_code=404, detail="Request not found.")
    follow_up_reason = (
        f"Follow-up to {original.hostname}: site still blocked. {reason.strip()}".strip()
    )
    try:
        outcome = AccessService(db).create_request(
            requester_name=original.requester_name,
            requester_email=original.requester_email,
            reason=follow_up_reason,
            raw_website=website,
            source_ip=context[0],
            source_network=context[1],
            request_type=RequestType.PERMANENT,
        )
    except AccessWorkflowError as exc:
        return templates.TemplateResponse(
            request,
            "status.html",
            _base_context(request, db, access_request=original, error=str(exc)),
            status_code=400,
        )
    return RedirectResponse(
        f"/status/{outcome.request.public_token}", status_code=status.HTTP_303_SEE_OTHER
    )


@router.post("/status/{public_token}/cancel")
def cancel_request(
    public_token: str,
    request: Request,
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
    context: tuple[str, NetworkClass] = Depends(require_staff_network),
):
    validate_csrf(request, csrf_token)
    item = db.query(AccessRequest).filter(AccessRequest.public_token == public_token).one_or_none()
    if item is None:
        raise HTTPException(status_code=404, detail="Request not found.")
    try:
        AccessService(db).cancel_request(item, context[0])
    except AccessWorkflowError as exc:
        return templates.TemplateResponse(
            request,
            "status.html",
            _base_context(request, db, access_request=item, error=str(exc)),
            status_code=400,
        )
    return RedirectResponse(f"/status/{public_token}", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/feeds/blacklist.txt", response_class=PlainTextResponse)
def blacklist_feed(
    token: str,
    db: Session = Depends(get_db),
):
    settings = SettingsService(db)
    expected = settings.get("blacklist_feed_token", "")
    if not expected or not secrets.compare_digest(token, str(expected)):
        raise HTTPException(status_code=404, detail="Feed not found.")
    now = datetime.now(UTC)
    hostnames = sorted(
        {
            grant.hostname
            for grant in db.query(AccessGrant)
            .filter(
                AccessGrant.active.is_(True),
                AccessGrant.kind == GrantKind.MANUAL_BLOCK.value,
                or_(AccessGrant.expires_at.is_(None), AccessGrant.expires_at > now),
            )
            .all()
        }
    )
    return PlainTextResponse(
        "\n".join(hostnames) + ("\n" if hostnames else ""),
        headers={"Cache-Control": "no-store"},
    )
