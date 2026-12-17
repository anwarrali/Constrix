#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

dest=/var/backups/constrix
keep_days=14
stamp=$(date +%Y%m%d-%H%M%S)
mkdir -p "$dest"

set -a
# shellcheck disable=SC1091
. deploy/production.env
set +a

compose=(docker compose -f docker-compose.prod.yml --env-file deploy/production.env)

"${compose[@]}" exec -T db pg_dump -U "${POSTGRES_USER:-constrix}" -d "${POSTGRES_DB:-constrix}" \
  --no-owner --clean --if-exists | gzip > "$dest/db-$stamp.sql.gz"

for volume in uploads_data private_uploads_data; do
  docker run --rm -v "constrix_${volume}:/data:ro" -v "$dest:/b" alpine \
    tar czf "/b/${volume%_data}-$stamp.tar.gz" -C /data .
done

find "$dest" -name '*.gz' -mtime +"$keep_days" -delete
echo "$(date -Is) backup ok: $stamp ($(du -sh "$dest" | cut -f1) total)"
