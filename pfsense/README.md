# pfSense helper

> Install this helper by following **Part 4** of [DEPLOYMENT.md](../DEPLOYMENT.md). Do not treat this short component note as a complete installation guide.

The helper is the deliberately small boundary between the portal and the firewall. It supports only:

- `probe`
- `apply-state`

The portal sends complete desired allow/block state as validated JSON. The helper:

- repeats exact-hostname validation,
- preserves whitelist entries it did not insert,
- saves through pfSense configuration APIs,
- writes a configuration-history entry,
- runs a DNSBL reload,
- stores an atomic checksum/state record.

Install it through a **dedicated forced-command SSH key** added to the privileged pfSense `admin` account. The key cannot open a shell, PTY, forwarding session, user RC, or X11 session. A privileged account is required because the helper changes pfSense configuration and reloads pfBlockerNG.

For deeper post-install details, see [the pfSense integration reference](../docs/pfsense-setup.md).
