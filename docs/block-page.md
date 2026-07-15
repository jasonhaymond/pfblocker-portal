# pfBlockerNG block-page reference

> For installation and testing, follow the block-page steps in [DEPLOYMENT.md](../DEPLOYMENT.md). This page explains behavior and limitations after deployment.

The custom PHP page is installed at:

```text
/usr/local/www/pfblockerng/www/pfblocker-portal-blockpage.php
```

It reads `/usr/local/etc/pfblocker-portal.conf`, classifies the client source address, and renders consistent actions.

## Staff wording

- **Temporary access for 5 hours**
- **Request permanent access**
- Link to the standalone portal/status workflow where applicable

Both actions prefill the blocked hostname and send the staff member to the portal. The permanent action receives the normal immediate five-hour exact-hostname grant.

## Guest wording

- **Request access**

Guest users are sent to the request-only form. They cannot view status pages or administrator routes.

## Configuration

```ini
PORTAL_URL=https://unblock.example.org
STAFF_SUBNETS=192.168.1.0/24
GUEST_SUBNETS=192.168.3.0/24
TEMPORARY_HOURS=5
```

Keep these subnets aligned with portal settings. The application remains authoritative and rechecks source policy; the block page merely selects wording and links.

## Why it will not always appear

A DNSBL web page can be shown when the browser requests a blocked hostname in a way that reaches the sinkhole web service. It may not appear for:

- HTTPS sites with certificate validation,
- HSTS domains,
- null-blocked responses,
- embedded page resources,
- applications that do not render HTML,
- IP firewall blocks rather than DNSBL blocks.

Publish the standalone portal address in staff documentation and bookmarks.

## Updating after package changes

pfBlockerNG upgrades may change or replace its web directory. Re-run `pfsense/install-helper.sh`, confirm the custom page selection, and test staff and guest source classification after package upgrades.
