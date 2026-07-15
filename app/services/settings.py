"""Database-backed operational settings with encrypted secret support."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy.orm import Session

from app.config import bootstrap
from app.models import AppSetting
from app.security import cipher

DEFAULT_SETTINGS: dict[str, Any] = {
    "portal_name": bootstrap.portal_name,
    "public_url": bootstrap.public_url,
    "staff_subnets": list(bootstrap.staff_subnets),
    "guest_subnets": list(bootstrap.guest_subnets),
    "temporary_access_hours": bootstrap.temporary_access_hours,
    "rate_limit_per_ip_hour": bootstrap.rate_limit_per_ip_hour,
    "duplicate_cooldown_minutes": bootstrap.duplicate_cooldown_minutes,
    "daily_summary_enabled": bootstrap.daily_summary_enabled,
    "daily_summary_hour": bootstrap.daily_summary_hour,
    "timezone": bootstrap.timezone,
    "notification_recipients": bootstrap.notification_recipients,
    "smtp_enabled": bootstrap.smtp_enabled,
    "smtp_host": bootstrap.smtp_host,
    "smtp_port": bootstrap.smtp_port,
    "smtp_username": bootstrap.smtp_username,
    "smtp_use_starttls": bootstrap.smtp_use_starttls,
    "smtp_from_address": bootstrap.smtp_from_address,
    "smtp_reply_to": bootstrap.smtp_reply_to,
    "webhook_enabled": bootstrap.webhook_enabled,
    "webhook_url": bootstrap.webhook_url,
    "integration_mode": bootstrap.integration_mode,
    "pfsense_hosts": list(bootstrap.pfsense_hosts),
    "compatibility_override": bootstrap.compatibility_override,
    "block_page_enabled": True,
    "blacklist_feed_enabled": True,
}

SECRET_DEFAULTS: dict[str, str] = {
    "smtp_password": bootstrap.smtp_password,
    "webhook_secret": bootstrap.webhook_secret,
    "blacklist_feed_token": bootstrap.blacklist_feed_token,
}


def _serialize(value: Any) -> str:
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


def _deserialize(value: str) -> Any:
    return json.loads(value)


def seed_settings(db: Session) -> None:
    for key, value in DEFAULT_SETTINGS.items():
        if db.get(AppSetting, key) is None:
            db.add(AppSetting(key=key, value=_serialize(value), encrypted=False))
    for key, value in SECRET_DEFAULTS.items():
        if db.get(AppSetting, key) is None:
            db.add(
                AppSetting(
                    key=key,
                    value=cipher.encrypt(value) if value else "",
                    encrypted=True,
                )
            )
    db.commit()


class SettingsService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, key: str, default: Any = None) -> Any:
        row = self.db.get(AppSetting, key)
        if row is None:
            return default
        if row.encrypted:
            return cipher.decrypt(row.value) if row.value else ""
        return _deserialize(row.value)

    def set(
        self, key: str, value: Any, admin_id: int | None = None, encrypted: bool = False
    ) -> None:
        row = self.db.get(AppSetting, key)
        stored = (
            cipher.encrypt(str(value))
            if encrypted and value
            else ("" if encrypted else _serialize(value))
        )
        if row is None:
            row = AppSetting(key=key, value=stored, encrypted=encrypted)
            self.db.add(row)
        else:
            row.value = stored
            row.encrypted = encrypted
        row.updated_by_admin_id = admin_id
        self.db.commit()

    def all_public(self) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for row in self.db.query(AppSetting).order_by(AppSetting.key).all():
            if row.encrypted:
                result[row.key] = bool(row.value)
            else:
                result[row.key] = _deserialize(row.value)
        return result

    def staff_subnets(self) -> tuple[str, ...]:
        return tuple(self.get("staff_subnets", list(bootstrap.staff_subnets)))

    def guest_subnets(self) -> tuple[str, ...]:
        return tuple(self.get("guest_subnets", list(bootstrap.guest_subnets)))
