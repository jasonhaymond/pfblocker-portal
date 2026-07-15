# Security model

## Threat boundaries

The portal is reachable by anonymous private-network users. Treat every form field, URL, forwarded header, and request frequency as hostile input.

The most sensitive boundary is the portal-to-pfSense integration. The design limits it through:

- a dedicated SSH key,
- a forced command,
- no PTY,
- no port/agent/X11 forwarding,
- pinned host keys,
- JSON on stdin rather than shell interpolation,
- strict hostname validation on both portal and helper,
- schema and checksum validation,
- compatibility probe before writes,
- atomic helper state files,
- pfSense configuration APIs rather than raw XML editing.

The helper still runs with privileged pfSense authority. Compromise of the portal container plus private key can invoke every helper action. Keep the helper tiny, the portal private, and the key dedicated.

## Authentication

- Requesters are anonymous by requirement.
- Administrator routes are limited to staff subnets.
- Administrator passwords use Argon2.
- TOTP is mandatory.
- Sessions are signed and HTTP-only.
- State-changing forms use CSRF tokens.
- The first-admin route works only when no administrator exists and only from staff networks.

Use HTTPS before entering production credentials.

## Input controls

Accepted website values normalize to exact DNS hostnames. The validator rejects:

- raw IPv4/IPv6 literals,
- embedded credentials,
- unsupported URL schemes,
- single-label names,
- invalid label characters/length,
- shell syntax as hostname content,
- overlong domains.

The helper repeats validation independently.

## Abuse controls

Defaults:

- 20 attempts per source IP per hour,
- ten-minute duplicate cooldown,
- duplicate merging,
- no CAPTCHA,
- guest request-only access,
- no guest status enumeration.

Rate limits are application-local and database-backed. A distributed deployment needs shared storage and coordinated limiting.

## Secret management

Sensitive deployment values should be mounted as files. The repository ignores `.env`, `data/`, `secrets/`, keys, certificates, databases, and logs.

Do not commit:

- application secret,
- SSH private key,
- known-host changes that were not verified,
- SMTP/webhook credentials,
- blacklist token,
- database backups,
- production `.env`,
- real subnet/host documentation if it reveals sensitive deployment details.

Run a secret scanner before every public push.

## Logging and privacy

Audit events record actor, action, source IP, target, and structured details. Submitted URLs are redacted to scheme/hostname/path as applicable; query strings and fragments are discarded. Requester names and optional emails remain personal data. Establish retention and backup access policies appropriate to the church.

## Recommended external controls

- Firewall the portal to intended private networks.
- Keep management and portal host patched.
- Block direct external DNS and review DoH controls.
- Monitor failed admin logins and integration failures.
- Back up SQLite and pfSense configuration.
- Review permanent exceptions periodically.
- Use a separate normal SSH key for pfSense administration.
- Pin container release tags/digests.
- Enable GitHub branch protection and secret scanning.

## Responsible disclosure

See [SECURITY.md](../SECURITY.md). Do not file real deployment secrets or exploitable firewall details in a public issue.
