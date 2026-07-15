# Detailed deployment guide

## Supported deployment shape

- Docker Engine with Compose v2 or Docker Desktop.
- AMD64 or ARM64 host.
- Persistent local directories for `data/` and `secrets/`.
- Direct private-network access for the MVP.
- One application container and SQLite database.
- One or more pfSense targets configured for identical desired state.

The application itself is cross-platform because its runtime is containerized. The included shell convenience scripts target Linux/macOS; PowerShell initialization is included for Windows.

## Host prerequisites

- Docker Engine 24+ with Compose v2, or current Docker Desktop.
- Static address or DHCP reservation for the portal host.
- Network path from portal host to pfSense SSH.
- Network path from clients to portal HTTP/HTTPS.
- Reliable time synchronization on portal, pfSense, and administrator phone. TOTP becomes petulant when clocks disagree.
- Backups for the deployment directory.

## Initialize

```bash
cp .env.example .env
./scripts/init-deployment.sh
```

PowerShell:

```powershell
Copy-Item .env.example .env
./scripts/init-deployment.ps1
```

The script creates:

```text
data/
secrets/app_secret_key
secrets/pfsense_ssh_key
secrets/pfsense_known_hosts
secrets/smtp_password
secrets/webhook_secret
secrets/blacklist_feed_token
```

Replace the placeholder SSH files before live integration. Keep permissions restricted on Unix hosts:

```bash
chmod 700 secrets data
chmod 600 secrets/*
```

## Configure `.env`

At minimum:

```dotenv
APP_PUBLIC_URL=http://192.168.1.50:8080
APP_TRUSTED_HOSTS=192.168.1.50,localhost,127.0.0.1
APP_STAFF_SUBNETS=192.168.1.0/24
APP_GUEST_SUBNETS=192.168.3.0/24
APP_INTEGRATION_MODE=mock
PFSENSE_HOSTS=192.168.1.1
PFSENSE_SSH_USER=admin
PORTAL_IMAGE=ghcr.io/YOUR_ACCOUNT/pfblocker-portal:latest
```

Do not quote comma-separated values unless your shell requires it. Do not place private keys, SMTP passwords, TOTP seeds, or the application secret directly in `.env` for production.

## First boot

```bash
docker compose up -d --build
docker compose ps
docker compose logs -f portal
```

Migrations run automatically before Uvicorn starts. The container is read-only except `/data` and `/tmp`, drops all Linux capabilities, and enables `no-new-privileges`.

Run diagnostics:

```bash
docker compose exec portal python scripts/doctor.py
```

The image does not include the repository’s host-side scripts except the entrypoint, so the host-side doctor may instead be run with a local Python environment. Health endpoints are always available:

```text
/health/live
/health/ready
```

## Administrator bootstrap

From `192.168.1.0/24`, open `/setup`. The route is unavailable to guests and redirects after the first administrator exists.

- Username: at least 3 characters.
- Password: at least 12 characters and subject to the password validator.
- TOTP: mandatory during creation.

Save the TOTP seed/recovery information in your password manager. There is intentionally no unauthenticated “forgot everything, please become admin” button.

## HTTPS options

### Recommended default: public certificate, internal resolution

Use a hostname under a domain you control, such as `unblock.example.org`:

1. Internal DNS resolves it to the portal host.
2. Obtain a publicly trusted certificate using DNS-01 validation.
3. Terminate TLS on the same Docker host or an existing reverse proxy.
4. Forward the real client address.
5. Configure the app to trust forwarded headers only from that exact proxy address.

Example values for the included proxy example:

```dotenv
APP_PUBLIC_URL=https://unblock.example.org
APP_TRUSTED_HOSTS=unblock.example.org,localhost,127.0.0.1
APP_TRUST_PROXY_HEADERS=true
APP_TRUSTED_PROXY_SUBNETS=172.30.91.2/32
```

See `examples/tls-proxy/README.md`. The example expects certificate files obtained separately through DNS-01 and avoids pretending a private service can complete a public HTTP challenge through telepathy.

### Existing reverse proxy

Add the portal as an internal upstream and set the same trusted-proxy values. Ensure the proxy overwrites, rather than appends blindly to, client-IP headers from untrusted clients.

### Internal CA

Suitable when every client trusts the organization’s root CA. Guest devices usually do not, which makes this less convenient for the guest request form.

### Temporary HTTP deployment

Acceptable for isolated initial testing. Credentials, TOTP codes, and status tokens travel without transport encryption, so do not leave this as the production arrangement.

## Docker image choices

By default Compose can build locally. After GitHub Actions publishes GHCR images:

```dotenv
PORTAL_IMAGE=ghcr.io/YOUR_ACCOUNT/pfblocker-portal:latest
```

Then:

```bash
docker compose pull
docker compose up -d
```

For immutable production deployments, pin a release tag or digest instead of `latest`.

## Firewall rules

Recommended portal-host policy:

- Staff subnet -> portal TCP 443: allow.
- Guest subnet -> portal TCP 443: allow.
- Other internal networks -> portal: deny unless explicitly needed.
- Staff subnet -> portal TCP 8080: only during direct HTTP testing.
- Portal host -> pfSense TCP 22: allow.
- pfSense -> portal TCP 443: allow if using the blacklist feed.
- Internet -> portal: deny for the MVP.

Application subnet checks are a second layer, not a replacement for firewall rules.

## Move from mock to SSH

1. Complete [pfsense-setup.md](pfsense-setup.md).
2. In Admin -> Settings, keep `mock` selected.
3. Run **Probe pfSense compatibility**.
4. Verify all configured targets pass.
5. Back up pfSense again.
6. Change integration mode to `ssh`.
7. Manually sync with no grants and verify no unexpected whitelist changes.
8. Add a harmless temporary hostname and verify add, resolution, expiration, and removal.

## Windows host notes

- Use Docker Desktop with Linux containers.
- Keep the project under a normal NTFS path, not a synchronized cloud folder that aggressively rewrites permissions.
- The secret files can be plain files mounted by Compose; protect their ACLs.
- Run PowerShell scripts with a policy that permits local scripts.
- SSH keys generated by Windows OpenSSH work normally.

## Raspberry Pi / ARM64 notes

- Use a 64-bit OS.
- Store `data/` on reliable storage, not a weary microSD card already carrying every other church automation.
- GHCR release workflow builds both `linux/amd64` and `linux/arm64` images.
