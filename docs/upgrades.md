# Backup, update, and rollback

## Backup

Run:

```bash
./scripts/backup.sh
```

By default the archive contains `data/` and `.env`, but not secret files. To include
secrets in the local tar archive:

```bash
INCLUDE_SECRETS=1 ./scripts/backup.sh
```

That archive is **not encrypted**. Store it only in protected encrypted backup storage.
Also back up:

- `secrets/` through an encrypted secret-management process,
- pfSense configuration,
- `/usr/local/etc/pfblocker-portal.conf`,
- `/var/db/pfblocker-portal/managed-state.json` for diagnostics.

Do not place production backups inside the public Git repository.

## Update

For GHCR deployment:

```bash
./scripts/backup.sh
docker compose pull
docker compose up -d
docker compose logs --tail=200 portal
```

For local builds:

```bash
./scripts/backup.sh
git pull --ff-only
docker compose build --pull
docker compose up -d
```

Alembic migrations run automatically at container start.

## Verification checklist

- `/health/live` succeeds.
- `/health/ready` succeeds.
- administrator login/TOTP works.
- pending requests and grants are present.
- compatibility probe succeeds.
- manual sync reports expected checksum.
- custom block page still exists after pfBlockerNG upgrades.
- blacklist feed downloads.
- SMTP/webhook test succeeds.

## Rollback

1. Stop the new container.
2. Restore the prior database backup.
3. Pin the prior image tag/digest.
4. Start the prior image.
5. Run a manual integration sync so pfSense desired state matches the restored database.
6. Verify DNSBL behavior.

Database migrations are not guaranteed to be backward-compatible. Restore the matching pre-upgrade database instead of pointing old code at a newly migrated database and hoping schema evolution has developed empathy.
