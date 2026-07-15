#!/usr/bin/env python3
"""Deployment preflight checker that never prints secret values."""

from __future__ import annotations

import os
from pathlib import Path


def fail(message: str) -> None:
    print(f"ERROR: {message}")
    raise SystemExit(1)


def check_file(path: Path, label: str, allow_empty: bool = False) -> None:
    if not path.exists():
        fail(f"Missing {label}: {path}")
    if not allow_empty and path.stat().st_size == 0:
        fail(f"{label} is empty: {path}")


def container_check() -> None:
    secret_path = Path(os.getenv("APP_SECRET_KEY_FILE", "/run/secrets/app_secret_key"))
    check_file(secret_path, "application secret")
    if len(secret_path.read_text(encoding="utf-8").strip()) < 32:
        fail("Application secret contains fewer than 32 characters.")

    mode = os.getenv("APP_INTEGRATION_MODE", "mock").strip().lower()
    if mode == "ssh":
        check_file(
            Path(os.getenv("PFSENSE_SSH_KEY_FILE", "/run/secrets/pfsense_ssh_key")),
            "pfSense SSH private key",
        )
        check_file(
            Path(os.getenv("PFSENSE_KNOWN_HOSTS_FILE", "/run/secrets/pfsense_known_hosts")),
            "pfSense known-hosts file",
        )
        if not os.getenv("PFSENSE_HOSTS", "").strip():
            fail("PFSENSE_HOSTS is empty while SSH integration is enabled.")
    print(f"Container deployment check passed (integration mode: {mode}).")


def host_check(root: Path) -> None:
    check_file(root / ".env", ".env")
    check_file(root / "secrets/app_secret_key", "application secret")
    check_file(root / "secrets/pfsense_ssh_key", "pfSense SSH private key")
    check_file(
        root / "secrets/pfsense_known_hosts",
        "pfSense known-hosts file",
        allow_empty=True,
    )
    print("Host deployment file check passed.")


def main() -> None:
    if Path("/.dockerenv").exists():
        container_check()
    else:
        host_check(Path(__file__).resolve().parents[1])


if __name__ == "__main__":
    main()
