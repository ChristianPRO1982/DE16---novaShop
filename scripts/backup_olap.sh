#!/usr/bin/env bash
set -eu
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
exec docker compose -f compose.yaml -f compose.backup.yaml \
    exec -T -u postgres backup /usr/local/bin/backup_olap "$@"
