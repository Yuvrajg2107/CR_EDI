#!/usr/bin/env bash
set -euo pipefail

BACKUP_FILE="${1:?Usage: restore.sh <backup_db_path> [target_db_path]}"
TARGET_DB="${2:-/var/lib/chainreaction/database/chainreaction_restored.db}"

if [ -f "${BACKUP_FILE}.sha256" ]; then
  sha256sum -c "${BACKUP_FILE}.sha256"
fi

INTEGRITY="$(sqlite3 "$BACKUP_FILE" 'PRAGMA integrity_check;')"
if [ "$INTEGRITY" != "ok" ]; then
  echo "Refusing restore; integrity check failed: $INTEGRITY" >&2
  exit 1
fi

cp "$BACKUP_FILE" "$TARGET_DB"
echo "Verified restore completed to $TARGET_DB"

