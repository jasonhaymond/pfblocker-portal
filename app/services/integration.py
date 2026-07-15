"""Desired-state calculation and integration synchronization."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.integrations.base import DesiredState, IntegrationResult, PfSenseAdapter
from app.integrations.mock import MockPfSenseAdapter
from app.integrations.ssh import SshPfSenseAdapter
from app.models import AccessGrant, GrantKind, IntegrationState
from app.services.settings import SettingsService


def _active_clause(now: datetime):
    return (
        AccessGrant.active.is_(True),
        or_(AccessGrant.expires_at.is_(None), AccessGrant.expires_at > now),
    )


def build_desired_state(db: Session) -> DesiredState:
    now = datetime.now(UTC)
    settings = SettingsService(db)
    grants = db.query(AccessGrant).filter(*_active_clause(now)).all()
    allow_kinds = {
        GrantKind.TEMPORARY_ALLOW.value,
        GrantKind.PERMANENT_ALLOW.value,
        GrantKind.MANUAL_ALLOW.value,
    }
    allows = sorted({grant.hostname for grant in grants if grant.kind in allow_kinds})
    blocks = sorted(
        {grant.hostname for grant in grants if grant.kind == GrantKind.MANUAL_BLOCK.value}
    )

    # A manually blocked hostname wins over an allow. The administrator UI prevents most
    # conflicts, but desired-state generation remains deterministic if one slips through.
    allows = [hostname for hostname in allows if hostname not in set(blocks)]
    public_url = str(settings.get("public_url", "")).rstrip("/")
    token = settings.get("blacklist_feed_token", "")
    feed_url = f"{public_url}/feeds/blacklist.txt?token={token}" if token else ""
    canonical = json.dumps(
        {"allow_domains": allows, "block_domains": blocks, "feed_url": feed_url},
        sort_keys=True,
        separators=(",", ":"),
    )
    checksum = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return DesiredState(
        allow_domains=allows,
        block_domains=blocks,
        portal_url=public_url,
        blacklist_feed_url=feed_url,
        checksum=checksum,
        metadata={
            "generated_at": now.isoformat(),
            "allow_count": len(allows),
            "block_count": len(blocks),
            "compatibility_override": bool(settings.get("compatibility_override", False)),
        },
    )


def adapter_for(db: Session) -> PfSenseAdapter:
    settings = SettingsService(db)
    mode = str(settings.get("integration_mode", "mock")).lower()
    if mode == "ssh":
        return SshPfSenseAdapter(list(settings.get("pfsense_hosts", [])))
    return MockPfSenseAdapter()


def synchronize(db: Session) -> list[IntegrationResult]:
    desired = build_desired_state(db)
    results = adapter_for(db).apply_state(desired)
    now = datetime.now(UTC)
    for result in results:
        state = (
            db.query(IntegrationState)
            .filter(IntegrationState.target == result.target)
            .one_or_none()
        )
        if state is None:
            state = IntegrationState(target=result.target)
            db.add(state)
        state.desired_checksum = desired.checksum
        state.last_attempt_at = now
        state.healthy = result.success
        state.compatibility_ok = result.compatibility_ok
        state.message = result.message
        if result.success:
            state.applied_checksum = result.applied_checksum or desired.checksum
            state.last_success_at = now
    db.commit()
    return results


def probe(db: Session) -> list[IntegrationResult]:
    return adapter_for(db).probe()
