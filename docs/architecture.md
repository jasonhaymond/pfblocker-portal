# Architecture

## Goals

The MVP must be easy to deploy, narrow in authority, auditable, and replaceable in pieces. Its job is not to become a second firewall interface. Its job is to collect requests, create exact-hostname desired state, and ask a tightly restricted pfSense helper to apply that state.

## Components

```text
Browser
  |
  | HTTP/HTTPS
  v
FastAPI portal
  |-- request policy and workflow service
  |-- administrator authentication and TOTP
  |-- SQLAlchemy repository / SQLite
  |-- scheduler for expiration and daily summaries
  |-- SMTP notifier
  |-- signed generic webhook notifier
  |-- mock integration adapter
  `-- restricted SSH integration adapter
            |
            | JSON desired state over stdin
            v
      pfSense forced-command helper
            |-- compatibility probe
            |-- preserve non-portal suppression entries
            |-- update portal-managed exact allow entries
            |-- trigger DNSBL reload
            `-- report checksum/result

pfBlockerNG additionally downloads:
  /feeds/blacklist.txt?token=...
for portal-managed exact block entries.
```

## Desired-state synchronization

The portal does not send fragile commands such as “add this row, maybe, unless the previous attempt worked.” It computes the complete active state:

```json
{
  "schema_version": 1,
  "allow_domains": ["example.org"],
  "block_domains": ["bad.example"],
  "blacklist_feed_url": "https://portal.example/feeds/blacklist.txt?token=...",
  "checksum": "sha256...",
  "metadata": {
    "compatibility_override": false
  }
}
```

Each configured firewall target receives the same payload. The helper validates every hostname, preserves whitelist entries not previously managed by the portal, writes the new suppression value using pfSense configuration functions, reloads DNSBL, and stores the applied checksum atomically.

This makes expiration, retries, duplicate requests, manual revocation, and eventual HA synchronization deterministic.

## Request and grant separation

An `AccessRequest` records human intent and workflow state. An `AccessGrant` records active policy.

Examples:

- A staff temporary request creates one request and one expiring temporary grant.
- A staff permanent request creates one pending request and one five-hour temporary grant.
- Approval creates a permanent grant. The expiring temporary grant may remain until the next state calculation, but duplicate hostname state is collapsed.
- Two people requesting the same hostname create separate logical grants where needed; the hostname remains active until the latest valid grant expires.
- Guest requests create no grant.

The separation prevents workflow records from becoming the policy engine and makes later role, per-network, and approval modules possible.

## Network policy

The portal classifies source addresses as:

- `staff`: may request temporary or permanent access, view tokenized status, and reach administrator routes.
- `guest`: may only submit a review request and sees a generic receipt page.
- `unknown`: rejected.

The default deployment reads the socket peer address directly. Forwarded headers are ignored unless explicitly enabled and the immediate proxy address belongs to a configured trusted proxy subnet.

## Integration adapters

`app/integrations/base.py` defines the contract. Current adapters:

- `mock`: stores/checks desired state without changing pfSense. This is the mandatory first-deployment mode.
- `ssh`: calls a forced command on every configured pfSense host, supplies JSON on stdin, verifies the pinned host key, and accepts structured JSON results.

Future adapters can implement:

- per-client Unbound views/tags,
- a supported pfSense API if one becomes available,
- HA transaction coordination,
- alternate DNS filtering products,
- PostgreSQL-backed multi-instance application state.

## Scheduler

An in-process scheduler runs once per minute to:

1. expire grants whose timestamps passed,
2. synchronize changed desired state,
3. send the daily summary once during the configured local hour.

This is sufficient for a single application container. A future multi-replica deployment must replace the in-process scheduler with a distributed job runner or database advisory lock.

## Data protection

- Passwords use Argon2.
- TOTP secrets and editable SMTP/webhook/feed secrets use Fernet encryption derived from the deployment application secret.
- Session and CSRF state use the same deployment secret.
- The SQLite database, secret files, SSH key, and known-hosts file live outside the image in ignored deployment paths.
- Full URLs are redacted before storage; query strings and fragments are not retained.

## Extension points

The code is arranged around services rather than route handlers so the following can be added without replacing the application:

- requester authentication,
- guest status access,
- approver/full-admin role split,
- multiple approvals,
- per-network or per-client domain scope,
- IP reputation exception workflow,
- domain reputation integrations,
- automatic dependency suggestions,
- PostgreSQL and multiple application replicas,
- event queues and richer chat providers.
