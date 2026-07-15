from datetime import UTC, datetime

import pytest

from app.database import SessionLocal
from app.models import (
    AccessGrant,
    GrantKind,
    NetworkClass,
    RequestStatus,
    RequestType,
)
from app.services.access import AccessService, RateLimitExceeded
from app.services.settings import SettingsService


def test_staff_permanent_request_gets_immediate_temporary_access():
    with SessionLocal() as db:
        outcome = AccessService(db).create_request(
            requester_name="Jason",
            requester_email=None,
            reason=None,
            raw_website="https://login.example.org/path",
            source_ip="192.168.1.50",
            source_network=NetworkClass.STAFF,
            request_type=RequestType.PERMANENT,
        )
        assert outcome.request.status == RequestStatus.PENDING.value
        assert outcome.request.temporary_granted is True
        assert outcome.request.temporary_expires_at > datetime.now(UTC)
        grant = db.query(AccessGrant).filter(AccessGrant.request_id == outcome.request.id).one()
        assert grant.kind == GrantKind.TEMPORARY_ALLOW.value


def test_guest_request_never_gets_immediate_access():
    with SessionLocal() as db:
        outcome = AccessService(db).create_request(
            requester_name="Guest",
            requester_email=None,
            reason="Event registration",
            raw_website="events.example.org",
            source_ip="192.168.3.20",
            source_network=NetworkClass.GUEST,
            request_type=RequestType.GUEST,
        )
        assert outcome.request.temporary_granted is False
        assert db.query(AccessGrant).count() == 0


def test_duplicate_temporary_request_promotes_to_permanent():
    with SessionLocal() as db:
        service = AccessService(db)
        first = service.create_request(
            requester_name="Staff",
            requester_email=None,
            reason=None,
            raw_website="service.example.org",
            source_ip="192.168.1.55",
            source_network=NetworkClass.STAFF,
            request_type=RequestType.TEMPORARY,
        )
        second = service.create_request(
            requester_name="Staff",
            requester_email=None,
            reason="Need regularly",
            raw_website="service.example.org",
            source_ip="192.168.1.55",
            source_network=NetworkClass.STAFF,
            request_type=RequestType.PERMANENT,
        )
        assert second.merged is True
        assert second.request.id == first.request.id
        assert second.request.request_type == RequestType.PERMANENT.value
        assert second.request.status == RequestStatus.PENDING.value
        assert second.request.duplicate_count == 1


def test_rate_limit_counts_merged_attempts():
    with SessionLocal() as db:
        settings = SettingsService(db)
        settings.set("rate_limit_per_ip_hour", 2)
        service = AccessService(db)
        for _ in range(2):
            service.create_request(
                requester_name="Staff",
                requester_email=None,
                reason=None,
                raw_website="same.example.org",
                source_ip="192.168.1.60",
                source_network=NetworkClass.STAFF,
                request_type=RequestType.TEMPORARY,
            )
        with pytest.raises(RateLimitExceeded):
            service.create_request(
                requester_name="Staff",
                requester_email=None,
                reason=None,
                raw_website="third.example.org",
                source_ip="192.168.1.60",
                source_network=NetworkClass.STAFF,
                request_type=RequestType.TEMPORARY,
            )


def _admin(db):
    from app.models import AdminRole, AdminUser

    admin = AdminUser(
        username="admin",
        password_hash="not-used-in-service-test",
        totp_secret_encrypted="not-used-in-service-test",
        role=AdminRole.FULL_ADMIN.value,
    )
    db.add(admin)
    db.commit()
    db.refresh(admin)
    return admin


def test_permanent_approval_adds_durable_exact_hostname_grant():
    with SessionLocal() as db:
        service = AccessService(db)
        outcome = service.create_request(
            requester_name="Staff",
            requester_email=None,
            reason=None,
            raw_website="approved.example.org",
            source_ip="192.168.1.70",
            source_network=NetworkClass.STAFF,
            request_type=RequestType.PERMANENT,
        )
        admin = _admin(db)
        service.approve_permanent(outcome.request, admin, "Approved for church work")
        db.refresh(outcome.request)
        assert outcome.request.status == RequestStatus.APPROVED.value
        assert (
            db.query(AccessGrant)
            .filter(
                AccessGrant.hostname == "approved.example.org",
                AccessGrant.kind == GrantKind.PERMANENT_ALLOW.value,
                AccessGrant.active.is_(True),
            )
            .count()
            == 1
        )


def test_security_rejection_revokes_temporary_but_normal_rejection_does_not():
    with SessionLocal() as db:
        service = AccessService(db)
        normal = service.create_request(
            requester_name="Staff",
            requester_email=None,
            reason=None,
            raw_website="normal-reject.example.org",
            source_ip="192.168.1.71",
            source_network=NetworkClass.STAFF,
            request_type=RequestType.PERMANENT,
        )
        security = service.create_request(
            requester_name="Staff",
            requester_email=None,
            reason=None,
            raw_website="security-reject.example.org",
            source_ip="192.168.1.72",
            source_network=NetworkClass.STAFF,
            request_type=RequestType.PERMANENT,
        )
        admin = _admin(db)
        service.reject(normal.request, admin, "Not required", False)
        service.reject(security.request, admin, "Unsafe", True)
        assert any(grant.active for grant in normal.request.grants)
        assert not any(grant.active for grant in security.request.grants)


def test_failed_immediate_sync_rolls_back_and_resynchronizes(monkeypatch):
    from app.integrations.base import IntegrationResult

    calls = []

    def fake_sync(_db):
        calls.append(len(calls))
        if len(calls) == 1:
            return [IntegrationResult(False, "primary", "simulated failure", False)]
        return [IntegrationResult(True, "primary", "rollback applied", True, "a" * 64)]

    monkeypatch.setattr("app.services.access.synchronize", fake_sync)
    with SessionLocal() as db:
        outcome = AccessService(db).create_request(
            requester_name="Staff",
            requester_email=None,
            reason=None,
            raw_website="rollback.example.org",
            source_ip="192.168.1.73",
            source_network=NetworkClass.STAFF,
            request_type=RequestType.TEMPORARY,
        )
        assert outcome.integration_success is False
        assert len(calls) == 2
        grant = db.query(AccessGrant).one()
        assert grant.active is False
        assert outcome.request.temporary_granted is False
        assert outcome.request.status == RequestStatus.ERROR.value
