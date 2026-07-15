# pfBlocker Portal v0.1.0

A self-service exact-hostname access-request portal for **pfSense CE 2.7.2+** and **pfBlockerNG DNSBL**.

## Start here

For a new installation, follow one document from beginning to end:

# **[Step-by-step deployment guide](DEPLOYMENT.md)**

It covers repository creation, Docker setup, mock-mode testing, administrator enrollment, the restricted pfSense SSH helper, live integration, notifications, the custom block page, blacklist feed, HTTPS, acceptance testing, backups, updates, and recovery.

The documents under `docs/` are reference material, not alternative installation paths. You should not need to wander through them during initial deployment like an underfunded explorer with no map.

> **Project status:** functional modular MVP intended for controlled deployment and validation against the exact pfSense and pfBlockerNG build in use. Begin in `mock` mode and complete the compatibility checks in the deployment guide before enabling live writes.

## What it does

### Staff network

The default staff subnet is `192.168.1.0/24`.

- **Temporary access for 5 hours** immediately adds an exact-hostname temporary allow.
- **Request permanent access** creates a pending approval request and immediately adds the same five-hour temporary allow.
- Staff receive a private status URL and optional email updates.
- Staff can submit another exact dependency hostname through **site still blocked**.

### Guest network

The default guest subnet is `192.168.3.0/24`.

- Guests may submit **Request access**.
- Guests receive no immediate allow.
- Guests cannot access status pages, administrator pages, or first-run setup.
- Requester name is required; email and reason are optional.

### Administration

- Local administrator account with Argon2 password hashing and mandatory TOTP.
- Protected dashboard for approving, rejecting, requesting information, extending, revoking, manually allowing, and manually blocking exact hostnames.
- SMTP and signed generic-webhook notifications.
- Immediate administrator alerts and configurable daily pending-request summary.
- Audit history, automatic expirations, duplicate merging, and configurable rate limits.

### pfSense integration

- Restricted forced-command SSH key.
- Complete desired-state synchronization rather than fragile one-off commands.
- Existing non-portal whitelist entries are preserved.
- Compatibility probe before live use.
- Single-firewall deployment with a modular path for multiple targets and later HA improvements.
- Custom staff/guest-aware pfBlockerNG block page.
- Protected exact-hostname blacklist feed for administrator-created blocks.

## Deliberate MVP limitations

- Temporary exact-hostname allows are **network-wide** for clients using the same pfSense DNS resolver.
- The portal manages DNSBL exceptions, not pfBlockerNG IP firewall aliases.
- Modern sites may require multiple supporting hostnames.
- TLD/wildcard blocking can prevent an exact subdomain allow from overriding its parent.
- HTTPS, HSTS, null blocking, embedded resources, and IP blocks may prevent the custom block page from appearing.
- The in-process scheduler and SQLite storage are intended for one active application container.

Read [Known limitations](docs/limitations.md) before production use.

## Repository layout

```text
DEPLOYMENT.md           The one authoritative installation and acceptance guide
app/                    FastAPI application, services, adapters, templates, and static files
migrations/             Alembic migrations
pfsense/                Restricted helper, block page, installer, and configuration example
scripts/                Initialization, backup, update, recovery, and diagnostics utilities
tests/                  Unit and web tests
docs/                   Post-install reference documentation
examples/               Optional TLS reverse proxy and service examples
.github/                CI, release, CodeQL, Dependabot, and issue templates
compose.yml             Production-oriented Docker Compose deployment
compose.dev.yml         Local development overrides
.env.example            Non-secret deployment configuration template
```

Deployment-specific files are excluded by `.gitignore`, including:

```text
.env
secrets/
data/
backups/
certificates
private keys
database files
logs
```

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

Quality checks:

```bash
ruff check app tests scripts
ruff format --check .
mypy app
pytest --cov=app
```

## Reference documentation

Use these after, or when specifically directed by, [DEPLOYMENT.md](DEPLOYMENT.md):

- [Architecture](docs/architecture.md)
- [Configuration reference](docs/configuration.md)
- [pfSense integration reference](docs/pfsense-setup.md)
- [Block-page behavior](docs/block-page.md)
- [Requester and approval workflows](docs/workflows.md)
- [Notifications](docs/notifications.md)
- [Security model](docs/security.md)
- [Known limitations](docs/limitations.md)
- [Troubleshooting](docs/troubleshooting.md)
- [Backup and upgrades](docs/upgrades.md)
- [DNS-over-HTTPS checklist](docs/doh-checklist.md)
- [GitHub repository and releases](docs/github-repository.md)
- [HA roadmap](docs/ha.md)
- [Build validation record](docs/validation.md)

## License

MIT. See [LICENSE](LICENSE).
