#!/usr/bin/env python3
"""Create or reset a full administrator through a local interactive console."""

from __future__ import annotations

import argparse
import getpass

from sqlalchemy.exc import OperationalError

from app.database import SessionLocal
from app.models import AdminRole, AdminUser
from app.security import cipher, generate_totp_secret, hash_password, totp_uri, verify_totp
from app.services.audit import audit
from app.services.settings import SettingsService


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create or reset a pfBlocker Portal full administrator."
    )
    parser.add_argument("--username", required=True, help="Administrator username")
    return parser.parse_args()


def prompt_password() -> str:
    password = getpass.getpass("New password: ")
    confirmation = getpass.getpass("Confirm password: ")
    if password != confirmation:
        raise SystemExit("Passwords do not match.")
    try:
        hash_password(password)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    return password


def main() -> None:
    args = parse_args()
    username = args.username.strip()
    if len(username) < 3:
        raise SystemExit("Username must contain at least three characters.")

    password = prompt_password()
    secret = generate_totp_secret()

    try:
        with SessionLocal() as db:
            portal_name = SettingsService(db).get("portal_name", "pfBlocker Portal")
            uri = totp_uri(secret, username, portal_name)
            print("\nAdd this account to an authenticator app before continuing.")
            print(f"Manual secret: {secret}")
            print(f"Authenticator URI: {uri}")
            code = input("Current six-digit authenticator code: ").strip()
            if not verify_totp(secret, code):
                raise SystemExit("Authenticator code was not valid. No account was changed.")

            admin = db.query(AdminUser).filter(AdminUser.username == username).one_or_none()
            created = admin is None
            if admin is None:
                admin = AdminUser(
                    username=username,
                    password_hash="",
                    totp_secret_encrypted="",
                )
                db.add(admin)
            admin.password_hash = hash_password(password)
            admin.totp_secret_encrypted = cipher.encrypt(secret)
            admin.role = AdminRole.FULL_ADMIN.value
            admin.active = True
            db.commit()
            db.refresh(admin)
            audit(
                db,
                "administrator_recovery_created" if created else "administrator_recovery_reset",
                actor_type="system",
                actor_identifier=username,
                details={"local_console_recovery": True},
            )
    except OperationalError as exc:
        raise SystemExit(
            "Database is unavailable or not initialized. Start the portal once so migrations run."
        ) from exc

    print(f"Administrator '{username}' is ready with mandatory TOTP.")


if __name__ == "__main__":
    main()
