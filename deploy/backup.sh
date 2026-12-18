#!/usr/bin/env bash
# Daily backup: a pg_dump of the database plus tarballs of the upload volumes.
# Keeps the newest $BACKUP_KEEP of each (default 7). Run by cron, see
# setup-server.sh, and by deploy.sh before every deploy.
#
# Restore the database (this replaces its contents):
#   gunzip -c /var/backups/constrix/db-<stamp>.sql.gz \
#     | bash deploy/compose.sh exec -T db psql -U constrix -d constrix
# Restore an upload volume:
#   docker run --rm -v constrix_uploads_data:/data -v /var/backups/constrix:/b alpine \
#     sh -c 'cd /data && tar xzf /b/uploads-<stamp>.tar.gz'
set -euo pipefail
cd "$(dirname "$0")/.."

dest=${BACKUP_DIR:-/var/backups/constrix}
keep=${BACKUP_KEEP:-7}
stamp=$(date +%Y%m%d-%H%M%S)
mkdir -p "$dest"

set -a
# shellcheck disable=SC1091
. deploy/production.env
set +a

compose=(docker compose -f docker-compose.prod.yml --env-file deploy/production.env)

tmp="$dest/.db-$stamp.sql.gz.partial"
"${compose[@]}" exec -T db pg_dump -U "${POSTGRES_USER:-constrix}" -d "${POSTGRES_DB:-constrix}" \
  --no-owner --clean --if-exists | gzip > "$tmp"
mv "$tmp" "$dest/db-$stamp.sql.gz"

for volume in uploads_data private_uploads_data; do
  docker run --rm -v "constrix_${volume}:/data:ro" -v "$dest:/b" alpine \
    tar czf "/b/${volume%_data}-$stamp.tar.gz" -C /data .
done

# Keep the newest $keep files of each kind. Stamps sort by time.
for prefix in db uploads private_uploads; do
  find "$dest" -maxdepth 1 -name "${prefix}-[0-9]*-[0-9]*.gz" -printf '%f\n' \
    | sort -r | tail -n +"$((keep + 1))" \
    | while read -r old; do rm -f -- "$dest/$old"; done
done

echo "$(date -Is) backup ok: $stamp ($(du -sh "$dest" | cut -f1) total)"
