# pfBlocker Portal v0.1.0

A self-service access-request portal for **pfSense CE 2.7.2+** and **pfBlockerNG DNSBL**. It gives staff a narrow, exact-hostname temporary exception while allowing guests to submit review-only requests. Permanent decisions remain in a protected administrator workflow, where they belong, rather than in the hands of whoever most recently encountered a mildly inconvenient webpage.

> **Project status:** functional MVP intended for controlled deployment and validation against your exact pfSense/pfBlockerNG build. Start in `mock` integration mode, run the compatibility probe, back up pfSense, and test with harmless domains before enabling live writes.

## What it does

- Anonymous request form for private networks.
- Staff network defaults to `192.168.1.0/24`.
  - **Temporary access for 5 hours** grants an exact-hostname allow entry immediately.
  - **Request permanent access** creates a pending request and grants the same immediate five-hour exception.
  - Staff receive a private status URL and optional email updates.
- Guest network defaults to `192.168.3.0/24`.
  - Guests may only submit **Request access**.
  - Guests receive no immediate exception, portal status page, or administrator access.
- Required requester name; optional reason and email.
- Default limit of 20 submissions per client IP per hour.
- Ten-minute duplicate cooldown and duplicate request merging.
- Exact-hostname allow and block entries only in the MVP.
- Local administrator account with Argon2 password hashing and mandatory TOTP.
- Protected dashboard for approve, reject, request information, extend, revoke, manually allow, and manually block.
- SMTP and signed generic webhook notifications.
- Immediate administrator notifications and configurable daily pending-request digest.
- SQLite by default with SQLAlchemy/Alembic and a replaceable storage layer.
- Restricted, forced-command SSH integration with one or more pfSense targets.
- Custom pfBlockerNG block page.
- Docker Compose deployment for AMD64 and ARM64.
- GitHub Actions CI, CodeQL, Dependabot, and GHCR release publishing.

## Deliberate limitations

This release is restrictive by design, but “restrictive” still has consequences:

- A temporary exact hostname is allowed **network-wide** for all clients using that pfSense DNS resolver. Per-client/per-subnet DNS policy is reserved for a later adapter.
- The portal manages DNSBL exceptions, not pfBlockerNG IP firewall aliases. A site blocked by IP reputation may remain unavailable.
- Websites often require additional hostnames. The requester can use the **site still blocked** workflow to submit the next blocked dependency.
- pfBlockerNG TLD/wildcard blocking can prevent an exact subdomain allow from overriding a blocked parent. The helper detects TLD mode and warns rather than silently broadening access.
- HTTPS/HSTS and null blocking mean the custom block page cannot appear for every block. Keep a memorable direct portal address.
- Manual block entries require the portal’s protected text feed to be configured as a pfBlockerNG DNSBL source.

Read [docs/limitations.md](docs/limitations.md) before deployment. The future has enough surprises without volunteering for more.

## Repository layout

```text
app/                    FastAPI application, services, adapters, templates, static files
migrations/             Alembic migrations
pfsense/                Restricted helper, block page, installer, configuration example
scripts/                Deployment, backup, update, and diagnostics scripts
tests/                  Unit and web tests
docs/                   Architecture, deployment, workflow, security, and operations guides
examples/                Optional TLS reverse-proxy and service examples
.github/                CI, release, CodeQL, Dependabot, and issue templates
compose.yml             Production-oriented Docker Compose deployment
compose.dev.yml         Local development overrides
.env.example            Non-secret deployment configuration template
```

## Fast deployment path

### 1. Create the repository

Extract the ZIP and push the directory to a new public GitHub repository named `pfblocker-portal`.

```bash
git init
git add .
git commit -m "Initial pfBlocker Portal import"
git branch -M main
git remote add origin git@github.com:YOUR_ACCOUNT/pfblocker-portal.git
git push -u origin main
```

Replace `YOUR_ACCOUNT` in `compose.yml` or set `PORTAL_IMAGE` in `.env` after GHCR publishes the image.

### 2. Initialize a deployment

Linux/macOS:

```bash
cp .env.example .env
./scripts/init-deployment.sh
```

Windows PowerShell:

```powershell
Copy-Item .env.example .env
./scripts/init-deployment.ps1
```

Edit `.env`, especially:

- `APP_PUBLIC_URL`
- `APP_TRUSTED_HOSTS`
- staff/guest subnets
- pfSense address
- SMTP/webhook settings
- `PORTAL_IMAGE`

The initialization script creates local `data/` and `secrets/` files. Both are ignored by Git.

### 3. Start in mock mode

Keep:

```dotenv
APP_INTEGRATION_MODE=mock
```

Then run:

```bash
docker compose up -d --build
docker compose logs -f portal
```

From the staff subnet, open:

```text
http://PORTAL_HOST:8080/setup
```

Create the first full administrator and enroll the displayed TOTP secret.

### 4. Install and test the pfSense helper

Follow [docs/pfsense-setup.md](docs/pfsense-setup.md). In summary:

1. Back up pfSense.
2. Copy `pfsense/` to the firewall.
3. Run `pfsense/install-helper.sh` as root.
4. Add a **dedicated forced-command public key** to the pfSense `admin` account.
5. Store the private key and pinned host key in deployment `secrets/`.
6. Run the portal’s compatibility probe.
7. Switch integration mode from `mock` to `ssh` only after the probe passes.

### 5. Configure the custom block page and blacklist feed

Follow:

- [docs/block-page.md](docs/block-page.md)
- [docs/pfsense-setup.md#portal-managed-blacklist-feed](docs/pfsense-setup.md#portal-managed-blacklist-feed)

### 6. Add HTTPS

The default recommendation is a publicly trusted certificate on an internally resolved hostname, typically using DNS-01 validation. See [docs/deployment.md#https-options](docs/deployment.md#https-options) and the example under `examples/tls-proxy/`.

## Upgrade and backup

```bash
./scripts/backup.sh
./scripts/update.sh
```

The scripts back up the SQLite database and pull/recreate containers. Read [docs/upgrades.md](docs/upgrades.md) before trusting a script with anything important, a sentence that should not need writing but somehow does.

## Development

```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev]'
export APP_ENV=test
export APP_SECRET_KEY='development-only-secret-key-at-least-32-characters'
pytest
uvicorn app.main:app --reload
```

Windows PowerShell activation:

```powershell
.venv\Scripts\Activate.ps1
```

Quality commands:

```bash
ruff check .
ruff format --check .
mypy app
pytest --cov=app
```

## Documentation

- [Architecture](docs/architecture.md)
- [Detailed deployment](docs/deployment.md)
- [pfSense and pfBlockerNG setup](docs/pfsense-setup.md)
- [Block-page integration](docs/block-page.md)
- [Requester and approval workflows](docs/workflows.md)
- [Notifications](docs/notifications.md)
- [Configuration reference](docs/configuration.md)
- [Security model](docs/security.md)
- [Known limitations](docs/limitations.md)
- [Troubleshooting](docs/troubleshooting.md)
- [Backup and upgrades](docs/upgrades.md)
- [DNS-over-HTTPS checklist](docs/doh-checklist.md)
- [GitHub repository and release setup](docs/github-repository.md)
- [HA roadmap](docs/ha.md)
- [Build validation record](docs/validation.md)

Administrator recovery is available through `scripts/admin-recovery.py`; see the troubleshooting guide.

## License

MIT. See [LICENSE](LICENSE).
