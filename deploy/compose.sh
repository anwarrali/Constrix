#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ ! -f deploy/production.env ]]; then
  echo "deploy/production.env is missing. Run: bash deploy/init-env.sh" >&2
  exit 1
fi

edge=$(grep -E '^PUBLIC_EDGE=' deploy/production.env | tail -n 1 | cut -d= -f2- | tr -d "\"' \r")
edge=${edge:-caddy}
case $edge in
  caddy | tunnel) ;;
  *)
    echo "PUBLIC_EDGE must be caddy or tunnel, not '$edge'." >&2
    exit 1
    ;;
esac

exec docker compose -f docker-compose.prod.yml --env-file deploy/production.env --profile "$edge" "$@"
