#!/bin/sh
# Run on pfSense as root after copying this directory to a temporary working path.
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

Continue with DEPLOYMENT.md, Part 4, Step 15.

The next required actions are:
1. Add the already-generated portal public key to the built-in pfSense admin account
   with the exact forced-command prefix shown in DEPLOYMENT.md.
2. Verify the pinned pfSense host-key fingerprint.
3. Test the forced helper from the portal host.
4. Return to the portal and enable Restricted SSH only after the probe succeeds.
5. Configure the block page and optional blacklist feed later in the same guide.

Do not reuse the restricted portal key for interactive administration.

The helper deliberately requires a privileged pfSense account because it writes the
pfSense configuration and reloads pfBlockerNG. The forced-command key is the boundary:
no shell, no PTY, no forwarding, and only the helper's probe/apply-state actions.
MESSAGE
