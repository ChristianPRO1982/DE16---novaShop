#!/usr/bin/env bash
set -euo pipefail
umask 077

kind=${1:-}
case "$kind" in
    full) options=() ;;
    snapshots) options=(--schema=snapshots --strict-names) ;;
    *) printf '%s\n' 'Usage : backup_olap {full|snapshots}' >&2; exit 2 ;;
esac

directory=/var/lib/novashop/backups
export PGPASSFILE=/run/novashop/.pgpass
log() {
    printf '%s %s %s\n' "$(date -u +%FT%TZ)" "$kind" "$*" | tee -a "$directory/backup.log"
}

exec 9>"$directory/.backup.lock"
flock 9
prefix="novashop_olap_${kind}"
archive="${prefix}_$(date -u +%Y%m%dT%H%M%S%NZ).dump"
temporary=$(mktemp "$directory/.$prefix.XXXXXXXX")
trap 'rm -f -- "$temporary"' EXIT

if pg_dump --no-password --host=olap --port=5432 --username=backup_novashop \
    --dbname=novashop_olap --format=custom --lock-wait-timeout=60s "${options[@]}" \
    --file="$temporary" 2>> "$directory/backup.log" \
    && pg_restore --list "$temporary" >/dev/null 2>> "$directory/backup.log" \
    && mv -- "$temporary" "$directory/$archive"
then
    log "ok $archive"
else
    log 'error archive non publiée' >&2
    exit 1
fi

find "$directory" -maxdepth 1 -type f -name "${prefix}_*.dump" -mmin +43200 -delete
