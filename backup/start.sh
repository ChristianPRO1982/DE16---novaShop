#!/usr/bin/env bash
set -eu

password_file=/run/secrets/novashop-pgpass
if [[ ! -f "$password_file" || "$(stat -c %a "$password_file")" != 600 ]]; then
    printf '%s\n' 'Le fichier .pgpass doit être présent et protégé en mode 0600.' >&2
    exit 1
fi

install -d -m 0700 -o postgres -g postgres /run/novashop /var/lib/novashop/backups
install -m 0600 -o postgres -g postgres "$password_file" /run/novashop/.pgpass
exec cron -f
