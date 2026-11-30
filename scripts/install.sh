#!/usr/bin/env bash
set -eu

cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."

if [[ ! -f .env ]]; then
    printf '%s\n' 'Copier .env.example vers .env, puis renseigner OLTP_PASSWORD et OLAP_PASSWORD.' >&2
    exit 1
fi

for step in 10_start_postgres.sh 20_check_connections.sh 30_install_oltp.sh; do
    printf '\n%s\n' "$step"
    bash "scripts/$step"
done
