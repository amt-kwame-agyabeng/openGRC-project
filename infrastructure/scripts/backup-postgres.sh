#!/usr/bin/env bash

set -Eeuo pipefail

umask 077

CONTAINER_NAME="${CONTAINER_NAME:-opengrc-db}"
DB_USER="${DB_USER:-opengrc_user}"
DB_NAME="${DB_NAME:-opengrc_db}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
BACKUP_DIR="$PROJECT_ROOT/infrastructure/backups"

TIMESTAMP="$(date -u +%Y%m%d_%H%M%S)"
BACKUP_FILE="$BACKUP_DIR/${DB_NAME}_${TIMESTAMP}.dump"
TEMP_FILE="${BACKUP_FILE}.tmp"

cleanup() {
    rm -f "$TEMP_FILE"
}
trap cleanup EXIT

mkdir -p "$BACKUP_DIR"

if ! docker inspect "$CONTAINER_NAME" >/dev/null 2>&1; then
    echo "ERROR: Container '$CONTAINER_NAME' does not exist."
    exit 1
fi

if [ "$(docker inspect -f '{{.State.Running}}' "$CONTAINER_NAME")" != "true" ]; then
    echo "ERROR: Container '$CONTAINER_NAME' is not running."
    exit 1
fi

echo "Creating PostgreSQL backup..."

docker exec "$CONTAINER_NAME" \
    pg_dump -U "$DB_USER" -d "$DB_NAME" -Fc > "$TEMP_FILE"

if [ ! -s "$TEMP_FILE" ]; then
    echo "ERROR: Backup file is empty."
    exit 1
fi

echo "Validating backup archive..."

docker exec -i "$CONTAINER_NAME" \
    pg_restore --list < "$TEMP_FILE" > /dev/null

mv "$TEMP_FILE" "$BACKUP_FILE"

echo "Backup completed successfully."
echo "File: $BACKUP_FILE"
echo "Size: $(du -h "$BACKUP_FILE" | cut -f1)"
