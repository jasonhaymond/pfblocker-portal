"""Core request and grant workflow service."""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.domain_utils import normalize_hostname, redact_url
from app.models import (
    AccessGrant,
    AccessRequest,
    AdminUser,
    GrantKind,
    NetworkClass,
    RequestAttempt,
    RequestStatus,
    RequestType,
)
from app.services.audit import audit
from app.services.integration import synchronize
from app.services.notifications import NotificationService
from app.services.settings import SettingsService


class AccessWorkflowError(RuntimeError):
    pass


class RateLimitExceeded(AccessWorkflowError):
    pass


class DuplicateCooldown(AccessWorkflowError):
    def __init__(self, request: AccessRequest) -> None:
        self.request = request
        super().__init__("A matching request was submitted recently.")


@dataclass(slots=True)
class RequestOutcome:
    request: AccessRequest
    merged: bool
    integration_success: bool
    integration_message: str


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=UTC)


class AccessService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.settings = SettingsService(db)
        self.notifications = NotificationService(db)

    def create_request(
        self,
        *,
        requester_name: str,
        requester_email: str | None,
        reason: str | None,
        raw_website: str,
        source_ip: str,
        source_network: NetworkClass,
        request_type: RequestType,
    ) -> RequestOutcome:
        requester_name = requester_name.strip()
        if not requester_name:
            raise AccessWorkflowError("Requester name is required.")
        if len(requester_name) > 120:
            raise AccessWorkflowError("Requester name is too long.")
        if source_network == NetworkClass.UNKNOWN:
            raise AccessWorkflowError("This network is not permitted to submit requests.")
        if source_network == NetworkClass.GUEST and request_type != RequestType.GUEST:
            raise AccessWorkflowError("Guest clients may only submit an access request.")
        if source_network == NetworkClass.STAFF and request_type == RequestType.GUEST:
            raise AccessWorkflowError("Staff clients must choose temporary or permanent access.")

        hostname = normalize_hostname(raw_website)
        now = datetime.now(UTC)
        self._enforce_rate_limit(source_ip, now)

        existing = self._find_merge_candidate(hostname, source_ip, now)
        if existing is not None:
            existing.duplicate_count += 1
            existing.last_requested_at = now
            if requester_email and not existing.requester_email:
                existing.requester_email = requester_email.strip()
            if reason and not existing.reason:
                existing.reason = reason.strip()
            # A permanent request is stronger than a temporary-only request. Merge the
            # duplicate but promote the workflow so the approval queue is not silently
            # skipped merely because the same person first clicked the other button.
            if (
                request_type == RequestType.PERMANENT
                and existing.request_type == RequestType.TEMPORARY.value
            ):
                existing.request_type = RequestType.PERMANENT.value
                existing.status = RequestStatus.PENDING.value
            self.db.add(
                RequestAttempt(source_ip=source_ip, hostname=hostname, request_id=existing.id)
            )
            self.db.commit()
            audit(
                self.db,
                "request_merged",
                actor_type="requester",
                actor_identifier=requester_name,
                source_ip=source_ip,
                request_id=existing.id,
                hostname=hostname,
                details={"duplicate_count": existing.duplicate_count},
            )
            return RequestOutcome(
                existing, True, existing.temporary_granted, "Merged with existing request."
            )

        request = AccessRequest(
            public_token=secrets.token_urlsafe(48),
            requester_name=requester_name,
            requester_email=requester_email.strip() if requester_email else None,
            reason=reason.strip() if reason else None,
            original_url=redact_url(raw_website),
            hostname=hostname,
            source_ip=source_ip,
            source_network=source_network.value,
            request_type=request_type.value,
            status=RequestStatus.PENDING.value,
            last_requested_at=now,
        )
        self.db.add(request)
        self.db.flush()
        self.db.add(RequestAttempt(source_ip=source_ip, hostname=hostname, request_id=request.id))

        temporary_requested = source_network == NetworkClass.STAFF and request_type in {
            RequestType.TEMPORARY,
            RequestType.PERMANENT,
        }
        integration_success = True
        integration_message = "No immediate firewall change was requested."
        if temporary_requested:
            hours = int(self.settings.get("temporary_access_hours", 5))
            expires = now + timedelta(hours=hours)
            grant = AccessGrant(
                hostname=hostname,
                kind=GrantKind.TEMPORARY_ALLOW.value,
                expires_at=expires,
                request_id=request.id,
                notes=f"Immediate temporary access for request {request.id}",
            )
            self.db.add(grant)
            request.temporary_expires_at = expires
            self.db.commit()
            results = synchronize(self.db)
            integration_success = bool(results) and all(result.success for result in results)
            integration_message = "; ".join(result.message for result in results)
            request.temporary_granted = integration_success
            request.status = (
                RequestStatus.TEMPORARY_ACTIVE.value
                if integration_success and request_type == RequestType.TEMPORARY
                else RequestStatus.PENDING.value
            )
            if not integration_success:
                grant.active = False
                request.temporary_expires_at = None
                request.status = (
                    RequestStatus.ERROR.value
                    if request_type == RequestType.TEMPORARY
                    else RequestStatus.PENDING.value
                )
                self.db.commit()
                # A multi-target apply can partially succeed. Re-synchronize the rolled-
                # back desired state so any target that accepted the temporary allow is
                # asked to remove it immediately rather than waiting for unrelated work.
                rollback_results = synchronize(self.db)
                rollback_message = "; ".join(result.message for result in rollback_results)
                if rollback_message:
                    integration_message += f"; rollback: {rollback_message}"
            else:
                self.db.commit()
        else:
            self.db.commit()

        audit(
            self.db,
            "request_created",
            actor_type="requester",
            actor_identifier=requester_name,
            source_ip=source_ip,
            request_id=request.id,
            hostname=hostname,
            details={
                "request_type": request_type.value,
                "network": source_network.value,
                "temporary_granted": request.temporary_granted,
                "integration_message": integration_message,
            },
        )
        self._notify_new_request(request, integration_message)
        return RequestOutcome(request, False, integration_success, integration_message)

    def approve_permanent(self, request: AccessRequest, admin: AdminUser, note: str) -> None:
        existing = (
            self.db.query(AccessGrant)
            .filter(
                AccessGrant.hostname == request.hostname,
                AccessGrant.active.is_(True),
                AccessGrant.kind.in_(
                    [GrantKind.PERMANENT_ALLOW.value, GrantKind.MANUAL_ALLOW.value]
                ),
            )
            .first()
        )
        if existing is None:
            self.db.add(
                AccessGrant(
                    hostname=request.hostname,
                    kind=GrantKind.PERMANENT_ALLOW.value,
                    request_id=request.id,
                    created_by_admin_id=admin.id,
                    notes=note.strip() or "Approved exact hostname",
                )
            )
        request.status = RequestStatus.APPROVED.value
        request.decision_reason = note.strip() or "Approved exact hostname"
        request.decided_at = datetime.now(UTC)
        request.decided_by_admin_id = admin.id
        self.db.commit()
        self._sync_or_raise("Permanent approval could not be applied.")
        self._finish_admin_action(request, admin, "request_approved")

    def reject(
        self, request: AccessRequest, admin: AdminUser, reason: str, security_rejection: bool
    ) -> None:
        if not reason.strip():
            raise AccessWorkflowError("A rejection reason is required.")
        request.status = RequestStatus.REJECTED.value
        request.decision_reason = reason.strip()
        request.decided_at = datetime.now(UTC)
        request.decided_by_admin_id = admin.id
        if security_rejection:
            self._deactivate_request_temporary_grants(request)
        self.db.commit()
        if security_rejection:
            self._sync_or_raise(
                "Security rejection was saved, but temporary access could not be revoked."
            )
        self._finish_admin_action(
            request,
            admin,
            "request_rejected",
            {"security_rejection": security_rejection},
        )

    def needs_information(self, request: AccessRequest, admin: AdminUser, message: str) -> None:
        if not message.strip():
            raise AccessWorkflowError("A message is required.")
        request.status = RequestStatus.NEEDS_INFORMATION.value
        request.decision_reason = message.strip()
        request.decided_by_admin_id = admin.id
        self.db.commit()
        self._finish_admin_action(request, admin, "request_needs_information")

    def extend_temporary(
        self, request: AccessRequest, admin: AdminUser, hours: int, note: str
    ) -> None:
        if hours < 1 or hours > 168:
            raise AccessWorkflowError("Extension must be between 1 and 168 hours.")
        now = datetime.now(UTC)
        grant = (
            self.db.query(AccessGrant)
            .filter(
                AccessGrant.request_id == request.id,
                AccessGrant.kind == GrantKind.TEMPORARY_ALLOW.value,
                AccessGrant.active.is_(True),
            )
            .order_by(AccessGrant.expires_at.desc())
            .first()
        )
        base = max(now, _aware(grant.expires_at) or now) if grant else now
        expires = base + timedelta(hours=hours)
        if grant:
            grant.expires_at = expires
            grant.notes = note.strip() or grant.notes
        else:
            self.db.add(
                AccessGrant(
                    hostname=request.hostname,
                    kind=GrantKind.TEMPORARY_ALLOW.value,
                    request_id=request.id,
                    expires_at=expires,
                    created_by_admin_id=admin.id,
                    notes=note.strip() or "Administrator extension",
                )
            )
        request.temporary_expires_at = expires
        request.temporary_granted = True
        self.db.commit()
        self._sync_or_raise("Temporary extension could not be applied.")
        self._finish_admin_action(request, admin, "temporary_access_extended", {"hours": hours})

    def revoke_hostname(self, hostname: str, admin: AdminUser, reason: str) -> None:
        grants = (
            self.db.query(AccessGrant)
            .filter(AccessGrant.hostname == hostname, AccessGrant.active.is_(True))
            .all()
        )
        now = datetime.now(UTC)
        for grant in grants:
            grant.active = False
            grant.revoked_at = now
            grant.notes = f"{grant.notes or ''}\nRevoked: {reason.strip()}".strip()
        self.db.commit()
        self._sync_or_raise("The revocation was saved, but firewall synchronization failed.")
        audit(
            self.db,
            "hostname_revoked",
            actor_type="admin",
            actor_identifier=admin.username,
            hostname=hostname,
            details={"reason": reason, "grant_count": len(grants)},
        )

    def manual_grant(
        self,
        *,
        hostname_raw: str,
        kind: GrantKind,
        admin: AdminUser,
        notes: str,
        expires_hours: int | None = None,
    ) -> AccessGrant:
        hostname = normalize_hostname(hostname_raw)
        if kind not in {GrantKind.MANUAL_ALLOW, GrantKind.MANUAL_BLOCK}:
            raise AccessWorkflowError("Unsupported manual grant type.")
        opposite = (
            GrantKind.MANUAL_BLOCK.value
            if kind == GrantKind.MANUAL_ALLOW
            else GrantKind.MANUAL_ALLOW.value
        )
        conflict = (
            self.db.query(AccessGrant)
            .filter(
                AccessGrant.hostname == hostname,
                AccessGrant.active.is_(True),
                AccessGrant.kind == opposite,
            )
            .first()
        )
        if conflict:
            raise AccessWorkflowError("An active conflicting manual entry already exists.")
        expires = datetime.now(UTC) + timedelta(hours=expires_hours) if expires_hours else None
        grant = AccessGrant(
            hostname=hostname,
            kind=kind.value,
            expires_at=expires,
            created_by_admin_id=admin.id,
            notes=notes.strip() or "Manual administrator entry",
        )
        self.db.add(grant)
        self.db.commit()
        self._sync_or_raise("The manual entry was saved, but firewall synchronization failed.")
        audit(
            self.db,
            "manual_domain_added",
            actor_type="admin",
            actor_identifier=admin.username,
            hostname=hostname,
            details={"kind": kind.value, "expires_at": expires},
        )
        return grant

    def cancel_request(self, request: AccessRequest, source_ip: str) -> None:
        if request.status in {RequestStatus.APPROVED.value, RequestStatus.REJECTED.value}:
            raise AccessWorkflowError("This request has already received a final decision.")
        self._deactivate_request_temporary_grants(request)
        request.status = RequestStatus.CANCELLED.value
        request.decision_reason = "Cancelled by requester using the private status link."
        self.db.commit()
        self._sync_or_raise("The request was cancelled, but temporary access could not be removed.")
        audit(
            self.db,
            "request_cancelled",
            actor_type="requester",
            actor_identifier=request.requester_name,
            source_ip=source_ip,
            request_id=request.id,
            hostname=request.hostname,
        )

    def expire_grants(self) -> int:
        now = datetime.now(UTC)
        grants = (
            self.db.query(AccessGrant)
            .filter(
                AccessGrant.active.is_(True),
                AccessGrant.expires_at.is_not(None),
                AccessGrant.expires_at <= now,
            )
            .all()
        )
        if not grants:
            return 0
        request_ids: set[str] = set()
        for grant in grants:
            grant.active = False
            grant.revoked_at = now
            if grant.request_id:
                request_ids.add(grant.request_id)
        for request_id in request_ids:
            request = self.db.get(AccessRequest, request_id)
            if request and request.status == RequestStatus.TEMPORARY_ACTIVE.value:
                request.status = RequestStatus.EXPIRED.value
                request.temporary_granted = False
        self.db.commit()
        synchronize(self.db)
        audit(
            self.db,
            "grants_expired",
            actor_type="system",
            details={"count": len(grants)},
        )
        return len(grants)

    def _enforce_rate_limit(self, source_ip: str, now: datetime) -> None:
        hour_ago = now - timedelta(hours=1)
        count = (
            self.db.query(RequestAttempt)
            .filter(
                RequestAttempt.source_ip == source_ip,
                RequestAttempt.created_at >= hour_ago,
            )
            .count()
        )
        limit = int(self.settings.get("rate_limit_per_ip_hour", 20))
        if count >= limit:
            raise RateLimitExceeded(f"Request limit reached ({limit} per hour).")

    def _find_merge_candidate(
        self, hostname: str, source_ip: str, now: datetime
    ) -> AccessRequest | None:
        cooldown = int(self.settings.get("duplicate_cooldown_minutes", 10))
        cutoff = now - timedelta(minutes=cooldown)
        statuses = [
            RequestStatus.PENDING.value,
            RequestStatus.NEEDS_INFORMATION.value,
            RequestStatus.TEMPORARY_ACTIVE.value,
        ]
        return (
            self.db.query(AccessRequest)
            .filter(
                AccessRequest.hostname == hostname,
                AccessRequest.source_ip == source_ip,
                AccessRequest.status.in_(statuses),
                AccessRequest.last_requested_at >= cutoff,
            )
            .order_by(AccessRequest.created_at.desc())
            .first()
        )

    def _deactivate_request_temporary_grants(self, request: AccessRequest) -> None:
        now = datetime.now(UTC)
        for grant in request.grants:
            if grant.kind == GrantKind.TEMPORARY_ALLOW.value and grant.active:
                grant.active = False
                grant.revoked_at = now
        request.temporary_granted = False

    def _sync_or_raise(self, prefix: str) -> None:
        results = synchronize(self.db)
        failures = [result.message for result in results if not result.success]
        if failures:
            raise AccessWorkflowError(f"{prefix} {'; '.join(failures)}")

    def _notify_new_request(self, request: AccessRequest, integration_message: str) -> None:
        status_url = f"{self.settings.get('public_url', '')}/status/{request.public_token}"
        admin_body = (
            f"Requester: {request.requester_name}\n"
            f"Hostname: {request.hostname}\n"
            f"Network: {request.source_network}\n"
            f"Type: {request.request_type}\n"
            f"Reason: {request.reason or '(not provided)'}\n"
            f"Temporary access: {'granted' if request.temporary_granted else 'not granted'}\n"
            f"Integration: {integration_message}\n"
            f"Admin portal: {self.settings.get('public_url', '')}/admin/requests/{request.id}\n"
        )
        self.notifications.send_admin_event(
            f"New access request: {request.hostname}",
            admin_body,
            {"request_id": request.id, "hostname": request.hostname},
        )
        requester_body = (
            f"Your request for {request.hostname} was received.\n"
            f"Temporary access: {'active' if request.temporary_granted else 'not active'}\n"
        )
        if request.source_network == NetworkClass.STAFF.value:
            requester_body += f"Status: {status_url}\n"
        self.notifications.send_requester(
            request, "Website access request received", requester_body
        )

    def _finish_admin_action(
        self,
        request: AccessRequest,
        admin: AdminUser,
        event_type: str,
        extra: dict[str, object] | None = None,
    ) -> None:
        audit(
            self.db,
            event_type,
            actor_type="admin",
            actor_identifier=admin.username,
            request_id=request.id,
            hostname=request.hostname,
            details={"status": request.status, **(extra or {})},
        )
        body = (
            f"Request for {request.hostname}: {request.status.replace('_', ' ')}.\n"
            f"Decision: {request.decision_reason or '(no additional note)'}\n"
        )
        self.notifications.send_requester(request, f"Access request {request.status}", body)
