#!/bin/sh
# Run on pfSense as root after copying this directory to /root/pfblocker-portal.
set -eu
SOURCE_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
install -d -m 700 /var/db/pfblocker-portal
install -m 755 "$SOURCE_DIR/pfblocker-portal-helper.php" /usr/local/sbin/pfblocker-portal-helper.php
install -m 644 "$SOURCE_DIR/pfblocker-portal-blockpage.php" /usr/local/www/pfblockerng/www/pfblocker-portal-blockpage.php
if [ ! -f /usr/local/etc/pfblocker-portal.conf ]; then
  install -m 600 "$SOURCE_DIR/pfblocker-portal.conf.example" /usr/local/etc/pfblocker-portal.conf
  echo "Created /usr/local/etc/pfblocker-portal.conf. Edit it before enabling the block page."
fi
cat <<'MESSAGE'
Helper files installed.

Next steps:
1. Generate a dedicated SSH key pair for the portal. The key is dedicated even though
   pfSense runs the forced helper through its privileged admin/root SSH account.
2. In System > User Manager, edit the built-in admin account and add ONLY the portal
   public key to Authorized SSH Keys, prefixed with this forced command:
   command="/usr/local/sbin/pfblocker-portal-helper.php",no-agent-forwarding,no-port-forwarding,no-pty,no-user-rc,no-X11-forwarding
3. Do not reuse this restricted key for interactive administration. Keep your ordinary
   administrative key as a separate Authorized SSH Keys entry.
4. Test locally as root:
   echo '{}' | /usr/local/sbin/pfblocker-portal-helper.php probe
5. Test remotely from the portal host:
   ssh -i ./secrets/pfsense_ssh_key admin@PFSENSE_IP probe
6. Select pfblocker-portal-blockpage.php in pfBlockerNG DNSBL settings.
7. Configure the protected blacklist feed as documented in docs/pfsense-setup.md.

The helper deliberately requires a privileged pfSense account because it writes the
pfSense configuration and reloads pfBlockerNG. The forced-command key is the boundary:
no shell, no PTY, no forwarding, and only the helper's probe/apply-state actions.
MESSAGE
