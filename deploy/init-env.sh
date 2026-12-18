#!/usr/bin/env bash
# Creates deploy/production.env from the example with fresh secrets.
#
#   bash deploy/init-env.sh api.example.com [https://app.example.com]
#
# First argument: the hostname the API will answer on (its DNS A record must
# point at this server). Without it, a free <ip-dashed>.sslip.io name is used.
# Second argument: the frontend's public URL (custom domain or *.pages.dev).
set -euo pipefail
cd "$(dirname "$0")/.."

target=deploy/production.env
if [[ -f $target ]]; then
  echo "$target already exists; not overwriting it." >&2
  exit 1
fi

api_host=${1:-}
frontend_url=${2:-https://CHANGE_ME.pages.dev}
frontend_url=${frontend_url%/}

umask 077
db_password=$(openssl rand -hex 24)
secret_key=$(openssl rand -hex 48)

if [[ -z $api_host ]]; then
  server_ip=$(curl -4fsS https://api.ipify.org || true)
  if [[ $server_ip =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
    api_host="${server_ip//./-}.sslip.io"
  else
    api_host=CHANGE_ME
    echo "Could not find the server's public IP; set API_HOST and BACKEND_URL by hand." >&2
  fi
fi

sed -e "s/^POSTGRES_PASSWORD=CHANGE_ME$/POSTGRES_PASSWORD=${db_password}/" \
    -e "s/^SECRET_KEY=CHANGE_ME$/SECRET_KEY=${secret_key}/" \
    -e "s/^API_HOST=CHANGE_ME$/API_HOST=${api_host}/" \
    -e "s|^BACKEND_URL=https://CHANGE_ME$|BACKEND_URL=https://${api_host}|" \
    -e "s|^FRONTEND_URL=.*$|FRONTEND_URL=${frontend_url}|" \
    -e "s|^CORS_ORIGINS=.*$|CORS_ORIGINS=${frontend_url}|" \
    deploy/production.env.example > "$target"

mkdir -p backend/secrets
echo "Created $target (readable by you only)."
echo "API address: https://${api_host}"
echo "Still to fill in:"
grep -n "CHANGE_ME" "$target" || true
