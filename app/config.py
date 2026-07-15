"""Environment-backed bootstrap configuration.

Most operational settings are copied into the database on first launch and can then be
edited by a full administrator. Security-sensitive bootstrap material remains outside
the database unless an administrator explicitly stores an encrypted replacement.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _env_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return int(raw)


def _read_secret(value_name: str, file_name: str, default: str = "") -> str:
    """Read a secret from a mounted file first, then an environment variable.

    Docker secrets are files. Environment-variable fallback is retained for development
    and simpler platforms, but production documentation deliberately steers users toward
    mounted files so credentials do not wander into process listings and support dumps.
    """

    secret_path = os.getenv(file_name, "").strip()
    if secret_path:
        path = Path(secret_path)
        if path.exists():
            return path.read_text(encoding="utf-8").strip()
    return os.getenv(value_name, default).strip()


@dataclass(frozen=True, slots=True)
class BootstrapConfig:
    environment: str
    database_url: str
    timezone: str
    public_url: str
    trusted_hosts: tuple[str, ...]
    trust_proxy_headers: bool
    trusted_proxy_subnets: tuple[str, ...]
    staff_subnets: tuple[str, ...]
    guest_subnets: tuple[str, ...]
    temporary_access_hours: int
    rate_limit_per_ip_hour: int
    duplicate_cooldown_minutes: int
    integration_mode: str
    pfsense_hosts: tuple[str, ...]
    pfsense_ssh_port: int
    pfsense_ssh_user: str
    pfsense_ssh_key_file: str
    pfsense_known_hosts_file: str
    pfsense_connect_timeout_seconds: int
    pfsense_command_timeout_seconds: int
    compatibility_override: bool
    portal_name: str
    notification_recipients: str
    daily_summary_enabled: bool
    daily_summary_hour: int
    smtp_enabled: bool
    smtp_host: str
    smtp_port: int
    smtp_username: str
    smtp_use_starttls: bool
    smtp_from_address: str
    smtp_reply_to: str
    webhook_enabled: bool
    webhook_url: str
    app_secret_key: str
    smtp_password: str
    webhook_secret: str
    blacklist_feed_token: str

    @classmethod
    def from_env(cls) -> BootstrapConfig:
        return cls(
            environment=os.getenv("APP_ENV", "production").strip().lower(),
            database_url=os.getenv(
                "APP_DATABASE_URL", "sqlite:////data/pfblocker_portal.sqlite3"
            ).strip(),
            timezone=os.getenv("APP_TIMEZONE", "America/Los_Angeles").strip(),
            public_url=os.getenv("APP_PUBLIC_URL", "http://localhost:8080").rstrip("/"),
            trusted_hosts=tuple(
                item.strip()
                for item in os.getenv("APP_TRUSTED_HOSTS", "localhost,127.0.0.1").split(",")
                if item.strip()
            ),
            trust_proxy_headers=_env_bool("APP_TRUST_PROXY_HEADERS", False),
            trusted_proxy_subnets=tuple(
                item.strip()
                for item in os.getenv("APP_TRUSTED_PROXY_SUBNETS", "").split(",")
                if item.strip()
            ),
            staff_subnets=tuple(
                item.strip()
                for item in os.getenv("APP_STAFF_SUBNETS", "192.168.1.0/24").split(",")
                if item.strip()
            ),
            guest_subnets=tuple(
                item.strip()
                for item in os.getenv("APP_GUEST_SUBNETS", "192.168.3.0/24").split(",")
                if item.strip()
            ),
            temporary_access_hours=_env_int("APP_TEMPORARY_ACCESS_HOURS", 5),
            rate_limit_per_ip_hour=_env_int("APP_RATE_LIMIT_PER_IP_HOUR", 20),
            duplicate_cooldown_minutes=_env_int("APP_DUPLICATE_COOLDOWN_MINUTES", 10),
            integration_mode=os.getenv("APP_INTEGRATION_MODE", "mock").strip().lower(),
            pfsense_hosts=tuple(
                item.strip()
                for item in os.getenv("PFSENSE_HOSTS", "192.168.1.1").split(",")
                if item.strip()
            ),
            pfsense_ssh_port=_env_int("PFSENSE_SSH_PORT", 22),
            pfsense_ssh_user=os.getenv("PFSENSE_SSH_USER", "admin").strip(),
            pfsense_ssh_key_file=os.getenv(
                "PFSENSE_SSH_KEY_FILE", "/run/secrets/pfsense_ssh_key"
            ).strip(),
            pfsense_known_hosts_file=os.getenv(
                "PFSENSE_KNOWN_HOSTS_FILE", "/run/secrets/pfsense_known_hosts"
            ).strip(),
            pfsense_connect_timeout_seconds=_env_int("PFSENSE_SSH_CONNECT_TIMEOUT_SECONDS", 10),
            pfsense_command_timeout_seconds=_env_int("PFSENSE_SSH_COMMAND_TIMEOUT_SECONDS", 180),
            compatibility_override=_env_bool("PFSENSE_ALLOW_COMPATIBILITY_OVERRIDE", False),
            portal_name=os.getenv("PORTAL_NAME", "pfBlocker Portal").strip(),
            notification_recipients=os.getenv("NOTIFICATION_RECIPIENTS", "").strip(),
            daily_summary_enabled=_env_bool("DAILY_SUMMARY_ENABLED", True),
            daily_summary_hour=_env_int("DAILY_SUMMARY_HOUR", 8),
            smtp_enabled=_env_bool("SMTP_ENABLED", False),
            smtp_host=os.getenv("SMTP_HOST", "").strip(),
            smtp_port=_env_int("SMTP_PORT", 587),
            smtp_username=os.getenv("SMTP_USERNAME", "").strip(),
            smtp_use_starttls=_env_bool("SMTP_USE_STARTTLS", True),
            smtp_from_address=os.getenv("SMTP_FROM_ADDRESS", "").strip(),
            smtp_reply_to=os.getenv("SMTP_REPLY_TO", "").strip(),
            webhook_enabled=_env_bool("WEBHOOK_ENABLED", False),
            webhook_url=os.getenv("WEBHOOK_URL", "").strip(),
            app_secret_key=_read_secret("APP_SECRET_KEY", "APP_SECRET_KEY_FILE"),
            smtp_password=_read_secret("SMTP_PASSWORD", "SMTP_PASSWORD_FILE"),
            webhook_secret=_read_secret("WEBHOOK_SECRET", "WEBHOOK_SECRET_FILE"),
            blacklist_feed_token=_read_secret("BLACKLIST_FEED_TOKEN", "BLACKLIST_FEED_TOKEN_FILE"),
        )


bootstrap = BootstrapConfig.from_env()

if bootstrap.environment == "production" and len(bootstrap.app_secret_key) < 32:
    raise RuntimeError(
        "APP_SECRET_KEY must contain at least 32 characters in production. "
        "Create secrets/app_secret_key before starting the container."
    )
