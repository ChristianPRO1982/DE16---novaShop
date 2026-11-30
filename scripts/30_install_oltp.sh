#!/usr/bin/env bash
docker compose exec -T oltp psql -U postgres -d novashop_oltp -v ON_ERROR_STOP=1 < sql/oltp/schema.sql
