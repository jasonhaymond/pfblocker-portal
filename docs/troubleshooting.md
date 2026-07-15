# Troubleshooting

## Portal will not start

```bash
docker compose ps
docker compose logs --tail=200 portal
```

Common causes:

- missing/short `secrets/app_secret_key`,
- `.env` missing,
- malformed database URL,
- unreadable `data/` permissions,
- missing README during a local image build from an incomplete copy,
- occupied host port.

## Staff appears as guest or unknown

- Verify the browser connects directly or configure trusted proxy mode correctly.
- Check source IP shown on the form.
- Confirm subnet values in Admin Settings, not only `.env` after first boot.
- Ensure IPv6 is not being preferred without configured IPv6 prefixes.
- Do not trust arbitrary forwarded headers.

## Guest can reach a status or admin page

The app should return forbidden because those routes require staff classification. Also enforce matching firewall rules. Inspect whether a proxy causes every user to appear as its staff-subnet address.

## Compatibility probe fails

Run the helper locally on pfSense:

```sh
/usr/local/sbin/pfblocker-portal-helper.php probe
```

Then remotely:

```bash
printf '{}' | ssh -i secrets/pfsense_ssh_key \
  -o IdentitiesOnly=yes \
  -o UserKnownHostsFile=secrets/pfsense_known_hosts \
  admin@PFSENSE_IP probe
```

Check:

- SSH enabled on pfSense,
- forced key line not wrapped/broken,
- private key permissions,
- known-host fingerprint,
- pfBlockerNG DNSBL installed and configured,
- helper path executable,
- package script contains the expected reload action.

## “Host key verification failed”

Do not disable host-key checking. Re-capture only after verifying the new fingerprint through an independent trusted channel. A changed key may be a reinstall, address reuse, or exactly the attack host-key verification exists to detect.

## Allow synchronizes but site remains blocked

1. Flush client/browser DNS cache and reload.
2. Test resolution against pfSense directly.
3. Check pfBlockerNG reports for parent-domain/TLD blocking.
4. Check pfSense firewall logs and pfBlockerNG IP aliases.
5. Look for a different login/API/CDN hostname and use the site-still-blocked workflow.
6. Confirm clients cannot bypass or split DNS unexpectedly.

## Temporary grant expired but hostname remains allowed

- Another active grant may exist for the same hostname.
- A permanent/manual allow may exist.
- The domain may be directly whitelisted outside the portal.
- Scheduler/integration logs may show a failed removal sync.
- Run a manual sync from Admin and inspect integration state.

## Manual blacklist does not block

- Confirm the protected feed URL is configured in a dedicated DNSBL group.
- Verify the token matches the encrypted portal setting.
- Fetch the URL from pfSense.
- Trigger pfBlockerNG update.
- Avoid TLD aggregation when exact-hostname behavior is required.

## TOTP always fails

Synchronize time on server and phone. TOTP is based on time; it is not impressed by the reason either device believes it is correct.

## Reset administrator access

Use the interactive recovery command from the staff-controlled Docker host:

```bash
docker compose exec portal python scripts/admin-recovery.py --username admin
```

It prompts for a new password, generates a new TOTP secret, requires a valid current
authenticator code before saving, creates the account when missing, restores full-admin
status, and writes an audit event. Run it only from a trusted local console.

