#!/bin/bash
# Run from a newly unpacked release. Keep the existing database, uploads and HTTPS proxy.
set -euo pipefail
cd "$(dirname "$0")"
env_file=/opt/srdp/deploy/.env
test -s "$env_file"
compose() { docker compose -p srdp --env-file "$env_file" "$@"; }
test -n "$(compose ps -q db)"
old=$(docker inspect --format '{{.Image}}' "$(compose ps -q web)")
image=$(docker inspect --format '{{.Config.Image}}' "$(compose ps -q web)")
compose build web
healthy() {
  for _ in {1..25}; do
    if compose exec -T web python -c 'from urllib.request import urlopen; assert urlopen("http://localhost:8000/healthz", timeout=3).status == 200' 2>/dev/null; then return 0; fi
    sleep 2
  done
  return 1
}
if compose up -d --no-deps --no-build web && healthy; then
  echo "Service healthy"
else
  echo "Restoring previous application image" >&2
  docker tag "$old" "$image"
  compose up -d --no-deps --no-build web
  healthy
  exit 1
fi
