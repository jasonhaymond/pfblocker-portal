"""Small in-process scheduler suitable for the single-worker SQLite MVP.

Only one application worker should run this scheduler. Future PostgreSQL/HA deployments
can replace it with a distributed job queue without changing the workflow services.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import AccessRequest, RequestStatus
from app.services.access import AccessService
from app.services.notifications import NotificationService
from app.services.settings import SettingsService

logger = logging.getLogger(__name__)


class PortalScheduler:
    def __init__(self) -> None:
        self._task: asyncio.Task[None] | None = None
        self._stopping = asyncio.Event()
        self._last_digest_date: str | None = None

    async def start(self) -> None:
        if self._task is None or self._task.done():
            self._stopping = asyncio.Event()
            self._task = asyncio.create_task(self._run(), name="portal-scheduler")

    async def stop(self) -> None:
        self._stopping.set()
        if self._task:
            await self._task
            self._task = None

    async def _run(self) -> None:
        while not self._stopping.is_set():
            try:
                await asyncio.to_thread(self._tick)
            except Exception:  # noqa: BLE001
                logger.exception("Background scheduler tick failed")
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._stopping.wait(), timeout=60)

    def _tick(self) -> None:
        db: Session = SessionLocal()
        try:
            AccessService(db).expire_grants()
            settings = SettingsService(db)
            if not settings.get("daily_summary_enabled", True):
                return
            zone = ZoneInfo(settings.get("timezone", "America/Los_Angeles"))
            local_now = datetime.now(zone)
            digest_hour = int(settings.get("daily_summary_hour", 8))
            today = local_now.date().isoformat()
            if local_now.hour == digest_hour and self._last_digest_date != today:
                self._send_digest(db)
                self._last_digest_date = today
        finally:
            db.close()

    def _send_digest(self, db: Session) -> None:
        pending = (
            db.query(AccessRequest)
            .filter(
                AccessRequest.status.in_(
                    [RequestStatus.PENDING.value, RequestStatus.NEEDS_INFORMATION.value]
                )
            )
            .order_by(AccessRequest.created_at)
            .all()
        )
        if not pending:
            return
        lines = ["Pending website access requests:", ""]
        for request in pending:
            lines.append(
                f"- {request.hostname} | {request.requester_name} | "
                f"{request.source_network} | {request.status}"
            )
        NotificationService(db).send_admin_event(
            f"Daily access request summary ({len(pending)} pending)",
            "\n".join(lines),
            {"pending_count": len(pending)},
        )


scheduler = PortalScheduler()
