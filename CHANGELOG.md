# Changelog

## Unreleased

- Replaced overlapping installation paths with one authoritative, end-to-end `DEPLOYMENT.md` guide.
- Updated initialization and pfSense installer messages to follow the same deployment order.
- Reclassified the remaining documentation pages as post-install reference material.

## 0.1.0

Initial modular MVP:

- Anonymous staff and guest request workflows with subnet-aware permissions.
- Five-hour exact-hostname temporary access grants for staff.
- Permanent requests that immediately create a temporary staff grant.
- Guest request-only workflow without status or administrator access.
- Local administrator authentication with mandatory TOTP.
- Approval, rejection, needs-information, extension, revocation, manual allow, and manual block actions.
- SMTP and generic webhook notifications with configurable daily summaries.
- SQLite persistence, audit history, expiration processing, rate limiting, and duplicate merging.
- Mock and restricted-SSH pfSense integration adapters.
- pfSense helper, custom block-page example, Docker Compose deployment, CI, GHCR release workflow, and detailed documentation.
