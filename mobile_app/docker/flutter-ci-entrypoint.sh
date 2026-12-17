#!/usr/bin/env bash
set -euo pipefail

if [[ -f pubspec.yaml && "${1:-}" == "flutter" ]]; then
  case "${2:-}" in
    pub|--version|-h|help|doctor|config)
      ;;
    *)
      flutter pub get
      ;;
  esac
fi

exec "$@"
