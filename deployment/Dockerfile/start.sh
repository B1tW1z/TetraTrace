#!/usr/bin/env bash
# Start TetraTrace, run database migrations and ensure an admin user exists.
#
# Usage: ./start.sh            Start the stack. Builds images only if they are missing;
#                              running containers are left alone, stopped ones are started.
#        ./start.sh --rebuild  Rebuild the UI and worker images and recreate all
#                              containers. Use this after changing ui/ or workers/ code.
#
# The admin password is generated and printed on first run, or set it with:
#        TETRATRACE_ADMIN_PASSWORD=... ./start.sh
set -euo pipefail
cd "$(dirname "$0")"

rebuild=false
case "${1:-}" in
  "") ;;
  --rebuild) rebuild=true ;;
  -h|--help) sed -n '2,11p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
  *) echo "Unknown option: $1 (see --help)" >&2; exit 2 ;;
esac

COMPOSE=(docker compose --env-file config_latest.env -f docker-compose_latest.yml)

mkdir -p data/postgresql config/prometheus

if $rebuild; then
  echo "[1/4] Rebuilding images and recreating containers..."
  # --force-recreate is needed for podman-compose, which otherwise keeps running
  # containers on the old image after a rebuild.
  "${COMPOSE[@]}" up -d --build --force-recreate
else
  echo "[1/4] Starting containers..."
  "${COMPOSE[@]}" up -d
fi

echo "[2/4] Waiting for the server on http://localhost:8710 ..."
for _ in $(seq 1 60); do
  curl -s -o /dev/null http://localhost:8710 && break
  sleep 2
done
curl -s -o /dev/null http://localhost:8710 || { echo "Server did not come up; check: docker logs tetratrace-server"; exit 1; }

echo "[3/4] Running database migrations..."
"${COMPOSE[@]}" exec -T tetratrace-server bash -c "cd /app/openrelik/datastores/sql && alembic upgrade head"

echo "[4/4] Ensuring admin user exists..."
if "${COMPOSE[@]}" exec -T tetratrace-server python admin.py user-details admin >/dev/null 2>&1; then
  echo "User 'admin' already exists (reset with: docker exec tetratrace-server python admin.py change-password admin)."
else
  password="${TETRATRACE_ADMIN_PASSWORD:-$(LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom | head -c 16)}"
  "${COMPOSE[@]}" exec -T tetratrace-server python admin.py create-user admin --password "$password" --admin >/dev/null
  echo "Created user 'admin' with password: $password"
fi

echo
echo "TetraTrace is running: http://localhost:8711"
