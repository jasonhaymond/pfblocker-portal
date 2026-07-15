# pfSense helper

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

Read `docs/pfsense-setup.md` before installation.
