"""Database models.

Access grants are intentionally separate from requests. Multiple people may request the
same hostname, and the hostname remains allowed while any active grant still requires
it. That avoids the wonderfully subtle bug where one request expiration revokes access
for everyone else.
"""

from __future__ import annotations

import enum
import uuid
from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class NetworkClass(enum.StrEnum):
    STAFF = "staff"
    GUEST = "guest"
    UNKNOWN = "unknown"


class RequestType(enum.StrEnum):
    TEMPORARY = "temporary"
    PERMANENT = "permanent"
    GUEST = "guest"


class RequestStatus(enum.StrEnum):
    PENDING = "pending"
    TEMPORARY_ACTIVE = "temporary_active"
    APPROVED = "approved"
    REJECTED = "rejected"
    NEEDS_INFORMATION = "needs_information"
    EXPIRED = "expired"
    CANCELLED = "cancelled"
    ERROR = "error"


class GrantKind(enum.StrEnum):
    TEMPORARY_ALLOW = "temporary_allow"
    PERMANENT_ALLOW = "permanent_allow"
    MANUAL_ALLOW = "manual_allow"
    MANUAL_BLOCK = "manual_block"


class AdminRole(enum.StrEnum):
    FULL_ADMIN = "full_admin"
    APPROVER = "approver"


class AdminUser(Base):
    __tablename__ = "admin_users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(Text)
    totp_secret_encrypted: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(String(32), default=AdminRole.FULL_ADMIN.value)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AccessRequest(Base):
    __tablename__ = "access_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    public_token: Mapped[str] = mapped_column(String(96), unique=True, index=True)
    requester_name: Mapped[str] = mapped_column(String(120))
    requester_email: Mapped[str | None] = mapped_column(String(320))
    reason: Mapped[str | None] = mapped_column(Text)
    original_url: Mapped[str | None] = mapped_column(Text)
    hostname: Mapped[str] = mapped_column(String(253), index=True)
    source_ip: Mapped[str] = mapped_column(String(64), index=True)
    source_network: Mapped[str] = mapped_column(String(24), index=True)
    request_type: Mapped[str] = mapped_column(String(24), index=True)
    status: Mapped[str] = mapped_column(String(32), default=RequestStatus.PENDING.value, index=True)
    temporary_granted: Mapped[bool] = mapped_column(Boolean, default=False)
    temporary_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duplicate_count: Mapped[int] = mapped_column(Integer, default=0)
    last_requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    decision_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_by_admin_id: Mapped[int | None] = mapped_column(ForeignKey("admin_users.id"))

    grants: Mapped[list[AccessGrant]] = relationship(
        back_populates="request", cascade="all, delete-orphan"
    )


class RequestAttempt(Base):
    __tablename__ = "request_attempts"

    id: Mapped[int] = mapped_column(primary_key=True)
    source_ip: Mapped[str] = mapped_column(String(64), index=True)
    hostname: Mapped[str] = mapped_column(String(253), index=True)
    request_id: Mapped[str | None] = mapped_column(String(36), index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True
    )


class AccessGrant(Base):
    __tablename__ = "access_grants"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    hostname: Mapped[str] = mapped_column(String(253), index=True)
    kind: Mapped[str] = mapped_column(String(32), index=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    request_id: Mapped[str | None] = mapped_column(ForeignKey("access_requests.id"))
    created_by_admin_id: Mapped[int | None] = mapped_column(ForeignKey("admin_users.id"))
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    request: Mapped[AccessRequest | None] = relationship(back_populates="grants")


class AppSetting(Base):
    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(120), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")
    encrypted: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
    updated_by_admin_id: Mapped[int | None] = mapped_column(ForeignKey("admin_users.id"))


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    event_type: Mapped[str] = mapped_column(String(80), index=True)
    actor_type: Mapped[str] = mapped_column(String(32))
    actor_identifier: Mapped[str | None] = mapped_column(String(160))
    source_ip: Mapped[str | None] = mapped_column(String(64))
    request_id: Mapped[str | None] = mapped_column(String(36), index=True)
    hostname: Mapped[str | None] = mapped_column(String(253), index=True)
    details_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class IntegrationState(Base):
    __tablename__ = "integration_state"
    __table_args__ = (UniqueConstraint("target", name="uq_integration_target"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    target: Mapped[str] = mapped_column(String(160), default="primary")
    desired_checksum: Mapped[str | None] = mapped_column(String(64))
    applied_checksum: Mapped[str | None] = mapped_column(String(64))
    last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    healthy: Mapped[bool] = mapped_column(Boolean, default=False)
    compatibility_ok: Mapped[bool] = mapped_column(Boolean, default=False)
    message: Mapped[str | None] = mapped_column(Text)
