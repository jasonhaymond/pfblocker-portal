"""Append-only audit logging helpers."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy.orm import Session

from app.models import AuditEvent


def audit(
    db: Session,
    event_type: str,
    *,
    actor_type: str,
    actor_identifier: str | None = None,
    source_ip: str | None = None,
    request_id: str | None = None,
    hostname: str | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    db.add(
        AuditEvent(
            event_type=event_type,
            actor_type=actor_type,
            actor_identifier=actor_identifier,
            source_ip=source_ip,
            request_id=request_id,
            hostname=hostname,
            details_json=json.dumps(details or {}, separators=(",", ":"), default=str),
        )
    )
    db.commit()
