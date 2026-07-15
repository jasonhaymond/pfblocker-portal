# Notifications reference

> Initial SMTP and webhook setup is included in [DEPLOYMENT.md](../DEPLOYMENT.md). This page documents the notification behavior in more detail.

## SMTP

Bootstrap values come from `.env`; the password comes from `secrets/smtp_password`. Full administrators can later edit SMTP settings in the portal. A blank password field preserves the stored encrypted value.

Typical submission configuration:

```dotenv
SMTP_ENABLED=true
SMTP_HOST=smtp.example.org
SMTP_PORT=587
SMTP_USERNAME=pfblocker-portal@example.org
SMTP_USE_STARTTLS=true
SMTP_FROM_ADDRESS=pfblocker-portal@example.org
SMTP_REPLY_TO=it@example.org
NOTIFICATION_RECIPIENTS=admin1@example.org,admin2@example.org
```

Use a dedicated service account or relay permission with the narrowest practical sending rights.

## Generic webhook

When enabled, the portal sends JSON POST requests. The body includes event title, message, metadata, and timestamp. If a webhook secret exists, the request includes an HMAC-SHA256 signature header so the receiver can verify authenticity.

Example receiver checks should:

1. read the raw request bytes,
2. compute HMAC-SHA256 with the shared secret,
3. compare signatures using constant-time comparison,
4. reject stale timestamps and replayed identifiers where practical.

The generic adapter can feed Google Chat, Slack, Teams, automation platforms, or a custom relay, but vendor-specific card formatting is intentionally deferred.

## Immediate events

- new temporary/permanent/guest request,
- approval,
- rejection,
- information requested,
- temporary extension,
- manual allow/block,
- revocation,
- integration failure,
- test notification.

## Requester email

Email is optional. Staff who provide one receive status and decision messages with their private token URL. Guest users can receive decision messages but no portal status access.

Do not place sensitive URL query strings in notifications; the portal stores only normalized hostnames and redacted submitted URLs.

## Daily summary

The in-process scheduler sends one summary during the configured local hour when enabled. Settings:

- `DAILY_SUMMARY_ENABLED`
- `DAILY_SUMMARY_HOUR` using 0–23 local time
- `APP_TIMEZONE`

The scheduler records that a summary was sent to avoid repeated delivery during the hour. Changing the timezone or clock can affect this logic; use NTP.

## Troubleshooting

Use **Send test notification** from Admin Settings, then inspect:

```bash
docker compose logs portal
```

Common causes:

- SMTP relay rejects sender address.
- STARTTLS setting mismatches server behavior.
- container cannot resolve/reach SMTP host.
- webhook endpoint rejects unsigned or unexpected JSON.
- recipient list uses an invalid separator.
- secret file is empty because initialization was skipped.
