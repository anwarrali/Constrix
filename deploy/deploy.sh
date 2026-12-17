#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

compose=(bash deploy/compose.sh)

if [[ ! -f deploy/production.env ]]; then
  echo "deploy/production.env is missing. Run: bash deploy/init-env.sh" >&2
  exit 1
fi
if grep -q "CHANGE_ME" deploy/production.env; then
  echo "deploy/production.env still has CHANGE_ME values:" >&2
  grep -n "CHANGE_ME" deploy/production.env >&2
  exit 1
fi

if [[ ${1:-} != "--no-pull" ]]; then
  echo "==> git pull"
  git pull --ff-only
fi

echo "==> Backup before deploying"
if "${compose[@]}" ps --status running db | grep -q db; then
  bash deploy/backup.sh || echo "Backup failed; continuing (first deploy?)" >&2
fi

echo "==> Build and start"
"${compose[@]}" up -d --build --remove-orphans

echo "==> Waiting for the API"
for _ in $(seq 1 60); do
  if curl -fsS http://127.0.0.1:8000/health >/dev/null 2>&1; then
    echo "API is healthy."
    "${compose[@]}" ps
    api_host=$(grep -E '^API_HOST=' deploy/production.env | tail -n 1 | cut -d= -f2- | tr -d "\"' \r")
    edge=$(grep -E '^PUBLIC_EDGE=' deploy/production.env | tail -n 1 | cut -d= -f2- | tr -d "\"' \r")
    if [[ ${edge:-caddy} == caddy && -n $api_host ]]; then
      echo "Public address: https://${api_host}/health"
      echo "(The first start takes up to a minute to get the HTTPS certificate.)"
    fi
    docker image prune -f >/dev/null
    exit 0
  fi
  sleep 5
done

echo "The API did not become healthy in 5 minutes. Last backend logs:" >&2
"${compose[@]}" logs --tail 80 backend >&2
exit 1
