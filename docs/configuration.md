# Configuration reference

## Configuration layers

1. `.env` and Docker secret files provide bootstrap configuration.
2. On first startup, editable operational values are seeded into the database.
3. Full administrators may change supported values in the portal.
4. Secret values edited in the portal are encrypted with a key derived from `APP_SECRET_KEY`.
5. SSH connection file paths and low-level timeouts remain deployment configuration.

Changing a seeded `.env` value after first boot does not automatically overwrite its database setting. Use the administrator page or intentionally reset that database row.

## Application

| Variable | Default | Purpose |
|---|---:|---|
| `APP_ENV` | `production` | Runtime mode; production enforces a strong application secret. |
| `APP_DATABASE_URL` | SQLite under `/data` | SQLAlchemy database URL. |
| `PORTAL_BIND_IP` | `0.0.0.0` | Host address used for the published HTTP port. Set to `127.0.0.1` after enabling the same-host TLS proxy. |
| `APP_TIMEZONE` | `America/Los_Angeles` | Daily summaries and displayed local times. |
| `APP_PUBLIC_URL` | example HTTPS URL | Canonical links in emails, block page, and feeds. |
| `APP_TRUSTED_HOSTS` | localhost values | Host-header allowlist. Add the production hostname/IP. |
| `APP_TRUST_PROXY_HEADERS` | `false` | Trust forwarded client IP only when a proxy is deployed. |
| `APP_TRUSTED_PROXY_SUBNETS` | empty | Exact proxy IP/CIDR allowlist. |

## Network policy

| Variable | Default |
|---|---|
| `APP_STAFF_SUBNETS` | `192.168.1.0/24` |
| `APP_GUEST_SUBNETS` | `192.168.3.0/24` |
| `APP_TEMPORARY_ACCESS_HOURS` | `5` |
| `APP_RATE_LIMIT_PER_IP_HOUR` | `20` |
| `APP_DUPLICATE_COOLDOWN_MINUTES` | `10` |

IPv6 is not configured by default. Add IPv6 prefixes before enabling IPv6 access; otherwise clients will be classified as unknown.

## pfSense integration

| Variable | Default | Purpose |
|---|---:|---|
| `APP_INTEGRATION_MODE` | `mock` | `mock` or `ssh`. |
| `PFSENSE_HOSTS` | `192.168.1.1` | Comma-separated single or HA targets. |
| `PFSENSE_SSH_PORT` | `22` | SSH port. |
| `PFSENSE_SSH_USER` | `admin` | Privileged account containing the forced-command key. |
| `PFSENSE_SSH_KEY_FILE` | Docker secret path | Dedicated private key. |
| `PFSENSE_KNOWN_HOSTS_FILE` | Docker secret path | Pinned host keys. |
| `PFSENSE_SSH_CONNECT_TIMEOUT_SECONDS` | `10` | Connection timeout. |
| `PFSENSE_SSH_COMMAND_TIMEOUT_SECONDS` | `180` | Helper/reload timeout. |
| `PFSENSE_ALLOW_COMPATIBILITY_OVERRIDE` | `false` | Seed advanced override setting. |

## Notifications

See `.env.example` and [notifications.md](notifications.md). SMTP and webhook passwords are secret-file values. Recipient addresses, hosts, ports, enabled flags, and daily schedule are editable in the portal.

## Secret files

| File | Required | Notes |
|---|---|---|
| `secrets/app_secret_key` | yes in production | At least 32 random characters; changing it invalidates sessions and makes encrypted DB secrets unreadable. |
| `secrets/pfsense_ssh_key` | for SSH mode | Dedicated private key, no passphrase for unattended container use, protected by filesystem ACLs. |
| `secrets/pfsense_known_hosts` | for SSH mode | Verified pinned pfSense host key. |
| `secrets/smtp_password` | when SMTP auth used | May be empty otherwise. |
| `secrets/webhook_secret` | recommended for webhook | HMAC signing secret. |
| `secrets/blacklist_feed_token` | for manual blocks | Long random bearer token embedded in feed URL. |

## Trusted proxy warning

Never enable forwarded headers without a populated trusted proxy subnet. An untrusted client can forge `X-Forwarded-For` and attempt to classify itself as staff. The app only accepts forwarded identity when the direct socket peer is trusted, but the configuration must identify that peer correctly.
