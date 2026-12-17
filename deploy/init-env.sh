#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

target=deploy/production.env
if [[ -f $target ]]; then
  echo "$target already exists; not overwriting it." >&2
  exit 1
fi

umask 077
db_password=$(openssl rand -hex 24)
secret_key=$(openssl rand -hex 48)

server_ip=$(ip -4 route get 1.1.1.1 2>/dev/null | awk '{for (i = 1; i < NF; i++) if ($i == "src") print $(i + 1)}')
if [[ -z $server_ip ]]; then
  server_ip=$(curl -4fsS https://api.ipify.org || true)
fi
api_host=CHANGE_ME
if [[ $server_ip =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
  api_host="${server_ip//./-}.sslip.io"
else
  echo "Could not find the server's public IP; set API_HOST and BACKEND_URL by hand." >&2
fi

sed -e "s/^POSTGRES_PASSWORD=CHANGE_ME$/POSTGRES_PASSWORD=${db_password}/" \
    -e "s/^SECRET_KEY=CHANGE_ME$/SECRET_KEY=${secret_key}/" \
    -e "s/^API_HOST=CHANGE_ME$/API_HOST=${api_host}/" \
    -e "s|^BACKEND_URL=https://CHANGE_ME$|BACKEND_URL=https://${api_host}|" \
    deploy/production.env.example > "$target"

mkdir -p backend/secrets
echo "Created $target (readable by you only)."
echo "API address: https://${api_host}"
echo "Still to fill in:"
grep -n "CHANGE_ME" "$target" || true
