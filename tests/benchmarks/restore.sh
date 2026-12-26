#!/bin/bash
# Restore on a disposable Postgres instance. Never overwrite an existing database.
set -euo pipefail
name="studio-restore-$$"
docker run --rm -d --name "$name" -e POSTGRES_HOST_AUTH_METHOD=trust --network none postgres:16-bookworm >/dev/null
trap 'docker stop "$name" >/dev/null' EXIT
until docker exec "$name" pg_isready -h localhost -U postgres >/dev/null 2>&1; do sleep 1; done
for database in studio temporal temporal_visibility; do
    docker exec "$name" createdb -U postgres "$database"
    set --
    if [ "$database" = studio ]; then
        set -- '--exclude-schema=analytics_test_*' --exclude-table-data=public.analytics_grants --exclude-table-data=public.analytics_observations --exclude-table-data=public.analytics_runs
    fi
    docker compose -f infra/compose.yaml exec -T postgres pg_dump -U postgres -Fc "$@" "$database" |
        docker exec -i "$name" pg_restore --exit-on-error --no-owner --no-acl -U postgres -d "$database"
    docker exec "$name" psql -U postgres -d "$database" -Atc "SELECT current_database(), count(*) FROM pg_tables WHERE schemaname='public'"
done
docker exec "$name" psql -U postgres -d studio -Atc 'select count(*) from jobs'

assert_clean() {
    test "$(docker exec "$name" psql -U postgres -d studio -Atc 'select (select count(*) from analytics_grants)+(select count(*) from analytics_observations)+(select count(*) from analytics_runs)')" = 0
}
assert_clean
docker exec -i "$name" psql -v ON_ERROR_STOP=1 -U postgres -d studio < infra/after-restore.sql
assert_clean
