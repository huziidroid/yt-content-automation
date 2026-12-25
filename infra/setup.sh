#!/bin/sh
set -eu
umask 077
if [ ! -f infra/.env ]; then
  for name in ADMIN_PASS STUDIO_PASS TEMPORAL_PASS; do
    echo "$name=$(openssl rand -hex 24)"
  done >infra/.env
fi
studio_compose() { docker compose -f infra/compose.yaml "$@"; }
studio_compose up -d --wait postgres
studio_compose exec -T postgres bash <infra/postgres/init.sh
studio_compose up -d --wait temporal
