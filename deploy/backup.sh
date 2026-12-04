#!/usr/bin/env bash
set -euo pipefail

DB_PATH="${1:-/var/lib/chainreaction/database/chainreaction.db}"
BACKUP_DIR="${2:-/var/lib/chainreaction/backups}"
mkdir -p "$BACKUP_DIR"

TS="$(date -u +%Y%m%dT%H%M%SZ)"
OUT="$BACKUP_DIR/chainreaction_${TS}.db"

sqlite3 "$DB_PATH" ".backup '$OUT'"
INTEGRITY="$(sqlite3 "$OUT" 'PRAGMA integrity_check;')"
if [ "$INTEGRITY" != "ok" ]; then
  echo "Backup integrity check failed: $INTEGRITY" >&2
  exit 1
fi

sha256sum "$OUT" > "${OUT}.sha256"
echo "Consistent backup created & verified: $OUT"

