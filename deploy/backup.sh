#!/usr/bin/env bash
# Back up the SQLite DB + uploaded files into a timestamped zip.
# Keeps the last 14 days of backups, then prunes.
set -euo pipefail

APP_DIR="/opt/inbox"
DATA_DIR="$APP_DIR/data"
BACKUP_DIR="$APP_DIR/data/backups"
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
OUT="$BACKUP_DIR/inbox-$STAMP.zip"

mkdir -p "$BACKUP_DIR"

if [[ ! -f "$DATA_DIR/dev.db" ]]; then
  echo "[backup] no dev.db at $DATA_DIR/dev.db; nothing to do" >&2
  exit 0
fi

# Use sqlite3 .backup for a consistent snapshot even while uvicorn is running.
# Falls back to a plain copy if sqlite3 CLI is missing.
TMPDIR=$(mktemp -d)
trap 'rm -rf "$TMPDIR"' EXIT
if command -v sqlite3 >/dev/null 2>&1; then
  sqlite3 "$DATA_DIR/dev.db" ".backup '$TMPDIR/dev.db'"
else
  cp "$DATA_DIR/dev.db" "$TMPDIR/dev.db"
fi

if [[ -d "$DATA_DIR/uploads" ]]; then
  cp -a "$DATA_DIR/uploads" "$TMPDIR/uploads"
fi

(cd "$TMPDIR" && zip -qr "$OUT" .)
chmod 600 "$OUT"

# Prune anything older than 14 days.
find "$BACKUP_DIR" -maxdepth 1 -type f -name 'inbox-*.zip' -mtime +14 -delete

echo "[backup] wrote $OUT"
ls -la "$BACKUP_DIR" | tail -20
