#!/bin/bash
set -euo pipefail
umask 077
backup="${BACKUP_DIR:-$HOME/Movies/Reel Backups}/$(date +%Y%m%d-%H%M%S)"
media="${STUDIO_DATA:-$HOME/Movies/Reel Studio}"
studio_compose() { docker compose -f infra/compose.yaml "$@"; }
if curl -s --max-time 2 http://127.0.0.1:8310/api/v1/status >/dev/null || pgrep -f 'python.* -m app.entrypoints.worker.main$' >/dev/null; then
  echo "Stop the native API and worker before taking a consistent backup."
  exit 1
fi
mkdir -p "$backup"
studio_compose stop temporal
trap 'studio_compose start temporal' EXIT
for db in studio temporal temporal_visibility; do
  set --
  if [ "$db" = studio ]; then
    set -- '--exclude-schema=analytics_test_*' --exclude-table-data=public.analytics_observations \
      --exclude-table-data=public.analytics_grants --exclude-table-data=public.analytics_runs
  fi
  studio_compose exec -T postgres pg_dump -U postgres -Fc "$@" "$db" > "$backup/$db.dump"
done
cp -R "$media" "$backup/media"
cp infra/.env "$backup/credentials.env"
echo "Backup saved in $backup"
