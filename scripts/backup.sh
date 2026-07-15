#!/bin/sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
DEST=${1:-"$ROOT/backups"}
mkdir -p "$DEST"
STAMP=$(date +%Y%m%d-%H%M%S)
ARCHIVE="$DEST/pfblocker-portal-backup-$STAMP.tar.gz"
ITEMS="data .env"
if [ "${INCLUDE_SECRETS:-0}" = "1" ]; then
  ITEMS="$ITEMS secrets"
  printf '%s\n' "WARNING: This archive contains unencrypted secret files. Protect it accordingly." >&2
fi
# shellcheck disable=SC2086
tar -czf "$ARCHIVE" -C "$ROOT" $ITEMS
chmod 600 "$ARCHIVE" 2>/dev/null || true
printf '%s\n' "$ARCHIVE"
