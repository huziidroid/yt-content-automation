#!/bin/bash
# Restore on a disposable Postgres instance. Never overwrite an existing database.
set -euo pipefail
name="studio-restore-$$"
docker run --rm -d --name "$name" -e POSTGRES_HOST_AUTH_METHOD=trust --network none postgres:16-bookworm >/dev/null
trap 'docker stop "$name" >/dev/null' EXIT
until docker exec "$name" pg_isready -h localhost -U postgres >/dev/null 2>&1; do sleep 1; done
for database in studio temporal temporal_visibility; do
    docker exec "$name" createdb -U postgres "$database"
    docker compose -f infra/compose.yaml exec -T postgres pg_dump -U postgres -Fc "$database" |
        docker exec -i "$name" pg_restore --exit-on-error --no-owner --no-acl -U postgres -d "$database"
    docker exec "$name" psql -U postgres -d "$database" -Atc "SELECT current_database(), count(*) FROM pg_tables WHERE schemaname='public'"
done
docker exec "$name" psql -U postgres -d studio -Atc 'select count(*) from jobs'
