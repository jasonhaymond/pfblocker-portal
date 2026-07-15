#!/bin/sh
# Initialize a local deployment without committing any site-specific values.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT"
PFSENSE_HOST=${1:-192.168.1.1}

command -v docker >/dev/null 2>&1 || { echo "Docker is required." >&2; exit 1; }
command -v ssh-keygen >/dev/null 2>&1 || { echo "OpenSSH client tools are required." >&2; exit 1; }

[ -f .env ] || cp .env.example .env
mkdir -p data secrets
chmod 700 secrets

python3 - "$PFSENSE_HOST" <<'PY'
from pathlib import Path
import secrets
import sys
root = Path('.')
host = sys.argv[1]
env = root.joinpath('.env').read_text()
env = env.replace('PFSENSE_HOSTS=192.168.1.1', f'PFSENSE_HOSTS={host}')
root.joinpath('.env').write_text(env)
values = {
    'app_secret_key': secrets.token_urlsafe(64),
    'blacklist_feed_token': secrets.token_urlsafe(48),
    'webhook_secret': secrets.token_urlsafe(48),
    'smtp_password': '',
}
for name, value in values.items():
    path = root / 'secrets' / name
    if not path.exists():
        path.write_text(value + ('\n' if value else ''))
        path.chmod(0o600)
PY

if [ ! -f secrets/pfsense_ssh_key ]; then
  ssh-keygen -q -t ed25519 -N '' -C 'pfblocker-portal' -f secrets/pfsense_ssh_key
fi
if command -v ssh-keyscan >/dev/null 2>&1; then
  ssh-keyscan -H "$PFSENSE_HOST" > secrets/pfsense_known_hosts 2>/dev/null || :
fi
: > /dev/null
chmod 600 secrets/* 2>/dev/null || true

cat <<EOF2
Deployment files created.

1. Edit .env, especially APP_PUBLIC_URL, APP_TRUSTED_HOSTS, and notification values.
2. Install the pfSense helper from pfsense/ and authorize this public key:

$(cat secrets/pfsense_ssh_key.pub)

3. Run: docker compose up -d --build
4. Open APP_PUBLIC_URL/setup from 192.168.1.0/24.

The repository ignores .env, data/, config/, and secrets/. Civilization retains a chance.
EOF2
