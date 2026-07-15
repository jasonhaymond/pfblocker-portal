"""SMTP and generic webhook notification delivery.

Notification failures are logged but never roll back firewall state. Access control and
message delivery are deliberately separate transactions because an unavailable mail
server should not prevent a legitimate temporary grant from being synchronized.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import smtplib
from email.message import EmailMessage
from typing import Any

import httpx
from sqlalchemy.orm import Session

from app.models import AccessRequest
from app.services.audit import audit
from app.services.settings import SettingsService


def _recipients(raw: str) -> list[str]:
    return [item.strip() for item in raw.replace(";", ",").split(",") if item.strip()]


class NotificationService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.settings = SettingsService(db)

    def send_admin_event(self, subject: str, body: str, payload: dict[str, Any]) -> None:
        errors: list[str] = []
        if self.settings.get("smtp_enabled", False):
            try:
                self._send_email(
                    _recipients(self.settings.get("notification_recipients", "")),
                    subject,
                    body,
                )
            except Exception as exc:  # noqa: BLE001 - delivery errors are audited
                errors.append(f"SMTP: {exc}")
        if self.settings.get("webhook_enabled", False):
            try:
                self._send_webhook({"subject": subject, "body": body, **payload})
            except Exception as exc:  # noqa: BLE001
                errors.append(f"Webhook: {exc}")
        audit(
            self.db,
            "notification_delivery",
            actor_type="system",
            details={"subject": subject, "errors": errors, "payload": payload},
        )

    def send_requester(self, request: AccessRequest, subject: str, body: str) -> None:
        if not request.requester_email or not self.settings.get("smtp_enabled", False):
            return
        try:
            self._send_email([request.requester_email], subject, body)
        except Exception as exc:  # noqa: BLE001
            audit(
                self.db,
                "requester_notification_failed",
                actor_type="system",
                request_id=request.id,
                hostname=request.hostname,
                details={"error": str(exc)},
            )

    def _send_email(self, recipients: list[str], subject: str, body: str) -> None:
        if not recipients:
            return
        host = self.settings.get("smtp_host", "")
        sender = self.settings.get("smtp_from_address", "")
        if not host or not sender:
            raise RuntimeError("SMTP host and from address must be configured.")

        message = EmailMessage()
        message["Subject"] = subject
        message["From"] = sender
        message["To"] = ", ".join(recipients)
        reply_to = self.settings.get("smtp_reply_to", "")
        if reply_to:
            message["Reply-To"] = reply_to
        message.set_content(body)

        port = int(self.settings.get("smtp_port", 587))
        with smtplib.SMTP(host, port, timeout=15) as client:
            client.ehlo()
            if self.settings.get("smtp_use_starttls", True):
                client.starttls()
                client.ehlo()
            username = self.settings.get("smtp_username", "")
            password = self.settings.get("smtp_password", "")
            if username:
                client.login(username, password)
            client.send_message(message)

    def _send_webhook(self, payload: dict[str, Any]) -> None:
        url = self.settings.get("webhook_url", "")
        if not url:
            raise RuntimeError("Webhook URL is not configured.")
        encoded = json.dumps(payload, separators=(",", ":"), default=str).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        secret = self.settings.get("webhook_secret", "")
        if secret:
            signature = hmac.new(secret.encode("utf-8"), encoded, hashlib.sha256).hexdigest()
            headers["X-PfBlocker-Portal-Signature"] = f"sha256={signature}"
        response = httpx.post(url, content=encoded, headers=headers, timeout=15)
        response.raise_for_status()
