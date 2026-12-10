#!/bin/sh
# Prepare persistent directories and drop root privileges.
set -e
PUID="${PUID:-1000}"
PGID="${PGID:-1000}"
DATA="${JENGA_DATA_DIR:-/data}"

mkdir -p "$DATA/database" "$DATA/manuals" "$DATA/images" "$DATA/backups" "$DATA/logs" "$DATA/tmp"

if [ "$(id -u)" = "0" ]; then
  chown -R "$PUID:$PGID" "$DATA"
  exec setpriv --reuid="$PUID" --regid="$PGID" --clear-groups "$@"
fi
exec "$@"
