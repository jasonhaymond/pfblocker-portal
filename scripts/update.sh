#!/bin/sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT"
"$ROOT/scripts/backup.sh"
if docker compose pull portal; then
  docker compose up -d --remove-orphans
else
  echo "Image pull failed or no published image is configured; building locally." >&2
  docker compose build --pull portal
  docker compose up -d --remove-orphans
fi
docker compose ps
