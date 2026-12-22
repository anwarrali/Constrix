#!/usr/bin/env bash
# Creates deploy/production.env from the example with fresh secrets.
#
#   bash deploy/init-env.sh [api-host] [frontend-url] [pages-url]
#
# Defaults: api.constrix.app, https://constrix.app, https://constrix.pages.dev
# The API host's DNS A record must point at this server.
set -euo pipefail
cd "$(dirname "$0")/.."

target=deploy/production.env
if [[ -f $target ]]; then
  echo "$target already exists; not overwriting it." >&2
  exit 1
fi

api_host=${1:-api.constrix.app}
api_host=${api_host#https://}
api_host=${api_host%%/*}
frontend_url=${2:-https://constrix.app}
frontend_url=${frontend_url%/}
pages_url=${3:-https://constrix.pages.dev}
pages_url=${pages_url%/}
cors_origins=$frontend_url
if [[ -n $pages_url && $pages_url != "$frontend_url" ]]; then
  cors_origins="$frontend_url,$pages_url"
fi

umask 077
db_password=$(openssl rand -hex 24)
secret_key=$(openssl rand -hex 48)

sed -e "s/^POSTGRES_PASSWORD=CHANGE_ME$/POSTGRES_PASSWORD=${db_password}/" \
    -e "s/^SECRET_KEY=CHANGE_ME$/SECRET_KEY=${secret_key}/" \
    -e "s|^API_HOST=.*$|API_HOST=${api_host}|" \
    -e "s|^BACKEND_URL=.*$|BACKEND_URL=https://${api_host}|" \
    -e "s|^FRONTEND_URL=.*$|FRONTEND_URL=${frontend_url}|" \
    -e "s|^CORS_ORIGINS=.*$|CORS_ORIGINS=${cors_origins}|" \
    deploy/production.env.example > "$target"

mkdir -p backend/secrets
echo "Created $target (readable by you only)."
echo "API address: https://${api_host}"
echo "Frontend:    ${frontend_url}  (CORS: ${cors_origins})"
echo "Still to fill in:"
grep -n "CHANGE_ME" "$target" || true
