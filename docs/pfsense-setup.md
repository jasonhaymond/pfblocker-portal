# pfSense and pfBlockerNG reference

> For a new installation, follow [DEPLOYMENT.md](../DEPLOYMENT.md). This page provides deeper operational detail and is not a separate deployment path.

## Safety first

Before live integration:

1. Export a pfSense configuration backup.
2. Confirm console or alternate administrative access.
3. Start the portal in mock mode.
4. Test on a maintenance window with harmless domains.
5. Confirm the installed pfBlockerNG package exposes the expected DNSBL settings and reload command through the portal compatibility probe.

The helper is intentionally version-aware but cannot make every future package change compatible through sheer confidence.

## Copy and install files

Copy `pfsense/` to pfSense, then run as root:

```sh
chmod +x ./install-helper.sh
./install-helper.sh
```

Files installed:

```text
/usr/local/sbin/pfblocker-portal-helper.php
/usr/local/www/pfblockerng/www/pfblocker-portal-blockpage.php
/usr/local/etc/pfblocker-portal.conf
/var/db/pfblocker-portal/
```

Package upgrades may replace web directories, so keep the repository and rerun the installer when necessary.

## Dedicated forced-command SSH key

Generate a key on the portal deployment host:

```bash
ssh-keygen -t ed25519 -a 100 -f secrets/pfsense_ssh_key -C pfblocker-portal
```

Capture the pfSense host key from a trusted network and verify its fingerprint through the pfSense console or an existing trusted session:

```bash
ssh-keyscan -H 192.168.1.1 > secrets/pfsense_known_hosts
ssh-keygen -lf secrets/pfsense_known_hosts
```

In **System > User Manager**, edit the built-in `admin` account. Add the portal public key as its own line in Authorized SSH Keys, prefixed exactly:

```text
command="/usr/local/sbin/pfblocker-portal-helper.php",no-agent-forwarding,no-port-forwarding,no-pty,no-user-rc,no-X11-forwarding ssh-ed25519 AAAA... pfblocker-portal
```

Use a separate key for normal administration. The portal key is privileged because the helper must write pfSense configuration and reload pfBlockerNG, but the SSH daemon forces it into one validating program with no interactive shell or forwarding.

Test from the deployment host:

```bash
printf '{}' | ssh \
  -i secrets/pfsense_ssh_key \
  -o IdentitiesOnly=yes \
  -o UserKnownHostsFile=secrets/pfsense_known_hosts \
  admin@192.168.1.1 probe
```

Expected JSON includes:

```json
{
  "success": true,
  "compatibility_ok": true,
  "pfsense_version": "2.7.2",
  "supports_updatednsbl": true,
  "dnsbl_settings_found": true
}
```

## What the helper changes

For allows, the helper:

1. reads pfBlockerNG DNSBL settings,
2. decodes the existing suppression/custom-domain whitelist,
3. removes only entries it managed in the previous synchronization,
4. preserves every other existing entry,
5. appends current portal-managed exact hostnames,
6. writes through pfSense configuration functions,
7. triggers a DNSBL update/reload,
8. stores its applied state and checksum under `/var/db/pfblocker-portal`.

It does not edit configuration XML as arbitrary text.

## Compatibility policy

The helper checks:

- a pfBlockerNG package is installed,
- the package script contains the DNSBL reload action,
- DNSBL settings exist.

The portal refuses live writes when checks fail. A full administrator can enable the compatibility override, but the helper still requires core settings and reload capabilities. The override exists for tested package naming/version changes, not to convert an absent package into one that exists.

## TLD/wildcard warning

When pfBlockerNG TLD/wildcard blocking is enabled, an exact subdomain allow may not override a wildcard-blocked parent. The helper returns a warning. The MVP does not automatically create a parent-domain or TLD exclusion. Review those manually in pfBlockerNG.

## Portal-managed blacklist feed

Manual portal blocks are served at:

```text
https://PORTAL_HOST/feeds/blacklist.txt?token=LONG_RANDOM_TOKEN
```

The initialization script creates the token in `secrets/blacklist_feed_token`; it is encrypted when copied into portal settings.

In pfBlockerNG DNSBL:

1. Create a dedicated DNSBL group named `pfBlocker_Portal`.
2. Add the protected feed URL.
3. Configure it for exact domain blocking without TLD aggregation.
4. Set an update frequency suitable for your needs.
5. Trigger a manual update and verify the feed is downloaded.

The helper warns when block entries exist but the feed URL does not appear in pfSense configuration. Manual blocks do not become active merely because a database row feels strongly about it.

## Custom block page

Edit `/usr/local/etc/pfblocker-portal.conf`:

```ini
PORTAL_URL=https://unblock.example.org
STAFF_SUBNETS=192.168.1.0/24
GUEST_SUBNETS=192.168.3.0/24
TEMPORARY_HOURS=5
```

Then select `pfblocker-portal-blockpage.php` as the DNSBL custom web page. See [block-page.md](block-page.md).

## HA preparation

Set multiple hosts in `.env` or Admin Settings:

```dotenv
PFSENSE_HOSTS=192.168.1.1,192.168.1.2
```

Install the helper and forced key on both. The current adapter applies identical desired state to each target and reports results independently. It is not a distributed transaction: one node can succeed while another fails. Review [ha.md](ha.md) before considering this production HA coordination.

## Recovery

If portal synchronization causes a problem:

1. Switch portal integration mode to `mock` or stop the container.
2. Remove the forced portal key from the admin account.
3. Restore pfSense configuration from history/backup if necessary.
4. Review the DNSBL Custom Domain Whitelist.
5. Run a normal pfBlockerNG DNSBL update.
6. Inspect `/var/db/pfblocker-portal/managed-state.json` for the last applied portal entries.
