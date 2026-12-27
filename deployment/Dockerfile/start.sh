#!/usr/bin/env bash
# TetraTrace — b1tw1z:3
# Start TetraTrace, run database migrations and ensure an admin user exists.
#
# Usage: ./start.sh            Start the stack. Builds images only if they are missing;
#                              running containers are left alone, stopped ones are started.
#        ./start.sh --rebuild  Rebuild the UI and worker images and recreate all
#                              containers. Use this after changing ui/ or workers/ code.
#        ./start.sh --extras   Also start the optional upstream OpenRelik workers (Plaso,
#                              Extraction, Hayabusa, EZ Tools, capa, FLOSS, bulk_extractor,
#                              strings, grep). Combine with --rebuild if needed.
#        ./start.sh --no-ai    Without the local AI model (Ollama + Qwen2.5 3B, ~7 GB download).
#                              The assistant then answers greetings, its FAQ and summaries
#                              from the findings, without the model's briefing.
#
# The admin password is generated and printed on first run, or set it with:
#        TETRATRACE_ADMIN_PASSWORD=... ./start.sh
# Setting it on a later run changes the existing admin's password.
#
# Secrets (database password, session and JWT keys) are generated on first run into
# secrets.env and config/settings.toml. Both are git-ignored; keep them private.
set -euo pipefail
cd "$(dirname "$0")"

rebuild=false
ai=true
profile_args=()
for arg in "$@"; do
  case "$arg" in
    --rebuild) rebuild=true ;;
    --extras) profile_args+=(--profile extra) ;;
    --no-ai) ai=false ;;
    -h|--help) sed -n '2,21p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "Unknown option: $arg (see --help)" >&2; exit 2 ;;
  esac
done

# Docker Compose v2, else podman-compose, else legacy docker-compose.
if docker compose version >/dev/null 2>&1; then
  COMPOSE_BIN=(docker compose)
elif command -v podman-compose >/dev/null 2>&1; then
  COMPOSE_BIN=(podman-compose)
elif command -v docker-compose >/dev/null 2>&1; then
  COMPOSE_BIN=(docker-compose)
else
  echo "Need Docker with Compose v2, or Podman with podman-compose." >&2
  exit 1
fi
# Local AI: the server only reports a model when these are set (empty = AI off).
if $ai; then
  profile_args+=(--profile ai)
  export TETRATRACE_OLLAMA_URL=http://tetratrace-ollama:11434
  export TETRATRACE_AI_MODEL="${TETRATRACE_AI_MODEL:-$(sed -n 's/^TETRATRACE_AI_MODEL=//p' config_latest.env)}"
else
  export TETRATRACE_OLLAMA_URL="" TETRATRACE_AI_MODEL=""
fi

# Evidence analysed in place (README: "Analyse evidence in place"): mount the share
# read-only into the server and workers when TETRATRACE_EVIDENCE_DIR is set or
# ./evidence-ro exists.
compose_files=(-f docker-compose_latest.yml)
evidence=false
if [[ -n "${TETRATRACE_EVIDENCE_DIR:-}" || -d evidence-ro ]]; then
  evidence=true
  export TETRATRACE_EVIDENCE_DIR="${TETRATRACE_EVIDENCE_DIR:-./evidence-ro}"
  compose_files+=(-f docker-compose.evidence.yml)
fi

COMPOSE=("${COMPOSE_BIN[@]}" --env-file config_latest.env "${compose_files[@]}" ${profile_args[@]+"${profile_args[@]}"})

# Read a fixed number of bytes first: tr | head would die of SIGPIPE under pipefail.
random() { local s; s=$(head -c 1024 /dev/urandom | LC_ALL=C tr -dc "A-Za-z0-9"); printf "%s" "${s:0:$1}"; }

mkdir -p data/postgresql config/prometheus

# --- Secrets -------------------------------------------------------------------
if [[ ! -f secrets.env ]]; then
  if [[ -n "$(ls -A data/postgresql 2>/dev/null)" ]]; then
    # Existing database from before secrets.env: Postgres only reads the password on
    # first init, so keep the old default and warn instead of breaking the login.
    pg_password=openrelik
    echo "WARNING: existing database uses the old default password 'openrelik'." >&2
    echo "         Change it in Postgres, then update POSTGRES_PASSWORD in secrets.env." >&2
  else
    pg_password="$(random 32)"
  fi
  umask 077
  printf 'POSTGRES_PASSWORD=%s\n' "$pg_password" > secrets.env
  umask 022
  echo "Generated secrets.env"
fi
set -a
# shellcheck source=/dev/null
. ./secrets.env
set +a

# The session/JWT keys that used to be committed to git are public: rotate them.
# Only their SHA-256 hashes are kept here.
LEAKED_KEY_HASHES='4e384d2636ae716e3c338d75aaadf71ce5257fee7cd66b6a203fd13b014174c0 3ebf7d751558162753e30df769d4a49993e45b5c5fc71973aba6d1e6c762e25b'
has_leaked_key() {
  local key
  for key in $(sed -nE 's/^secret_(session|jwt)_key = "([^"]*)"/\2/p' config/settings.toml); do
    [[ " $LEAKED_KEY_HASHES " == *" $(printf '%s' "$key" | sha256sum | cut -d' ' -f1) "* ]] && return 0
  done
  return 1
}
if [[ ! -f config/settings.toml ]]; then
  sed -e "s/__SECRET_SESSION_KEY__/$(random 64)/" \
      -e "s/__SECRET_JWT_KEY__/$(random 64)/" \
      -e "s/__POSTGRES_PASSWORD__/${POSTGRES_PASSWORD}/" \
      config/settings.toml.template > config/settings.toml
  chmod 600 config/settings.toml
  echo "Generated config/settings.toml with new session and JWT keys"
elif has_leaked_key; then
  sed -i -e "s/^secret_session_key = .*/secret_session_key = \"$(random 64)\"/" \
         -e "s/^secret_jwt_key = .*/secret_jwt_key = \"$(random 64)\"/" config/settings.toml
  echo "Rotated the session and JWT keys in config/settings.toml (everyone must sign in again)"
fi
# Installs from before self-registration existed: add the (enabled) section.
if ! grep -q '^\[auth\.registration\]' config/settings.toml; then
  printf '\n[auth.registration]\nenabled = true\nrequire_approval = true\ndefault_role = "viewer"\n' >> config/settings.toml
  echo "Enabled self-registration (new accounts need admin approval) in config/settings.toml"
fi
# The evidence share needs a storage provider whose path is the mount point.
if $evidence && ! grep -q '^\[server\.storage\.providers\.evidence\]' config/settings.toml; then
  # Insert after the default provider so it stays inside [server.storage.providers].
  sed -i '/^\[server\.storage\.providers\.server_default\]/,/^mode = /{
/^mode = /a\
\
[server.storage.providers.evidence]\
display_name = "Evidence share (read-only)"\
description = "Files analysed in place; never copied or changed"\
path = "/mnt/evidence"\
mode = "ro"
}' config/settings.toml
  echo "Added the read-only evidence storage provider to config/settings.toml"
fi
# The Hayabusa HTML report's data type is "openrelik:hayabusa:html"; older configs named a
# type no worker writes, so the report was never previewed.
if grep -q '"openrelik:hayabusa:html_report"' config/settings.toml; then
  sed -i 's/"openrelik:hayabusa:html_report"/"openrelik:hayabusa:html"/' config/settings.toml
  echo "Enabled the Hayabusa HTML report preview in config/settings.toml"
fi

# --- Containers ----------------------------------------------------------------
if $rebuild; then
  echo "[1/5] Rebuilding images and recreating containers..."
  # --force-recreate is needed for podman-compose, which otherwise keeps running
  # containers on the old image after a rebuild.
  "${COMPOSE[@]}" up -d --build --force-recreate
else
  echo "[1/4] Starting containers..."
  "${COMPOSE[@]}" up -d
fi

echo "[2/5] Waiting for the server on http://localhost:8710 ..."
for _ in $(seq 1 60); do
  curl -s -o /dev/null http://localhost:8710 && break
  sleep 2
done
curl -s -o /dev/null http://localhost:8710 || { echo "Server did not come up; check: docker logs tetratrace-server"; exit 1; }

echo "[3/5] Running database migrations..."
"${COMPOSE[@]}" exec -T tetratrace-server bash -c "cd /app/openrelik/datastores/sql && alembic upgrade head"

echo "[4/5] Ensuring admin user exists..."
if "${COMPOSE[@]}" exec -T tetratrace-server python admin.py user-details admin >/dev/null 2>&1; then
  if [[ -n "${TETRATRACE_ADMIN_PASSWORD:-}" ]]; then
    "${COMPOSE[@]}" exec -T tetratrace-server python admin.py change-password admin --password "$TETRATRACE_ADMIN_PASSWORD" >/dev/null
    echo "Updated the password of user 'admin'."
  else
    echo "User 'admin' already exists (change its password with: TETRATRACE_ADMIN_PASSWORD=... ./start.sh)."
  fi
else
  password="${TETRATRACE_ADMIN_PASSWORD:-$(random 16)}"
  "${COMPOSE[@]}" exec -T tetratrace-server python admin.py create-user admin --password "$password" --admin >/dev/null
  echo "Created user 'admin' with password: $password"
fi

echo "[5/5] Adding ready-made workflow templates..."
# Templates are built from the tasks the workers register, so give them time to start.
for _ in $(seq 1 20); do
  seed_output="$("${COMPOSE[@]}" exec -T tetratrace-server python admin.py seed-templates 2>&1 || true)"
  echo "$seed_output" | grep -q "skipped: worker tetratrace-" || break
  sleep 6
done
echo "$seed_output" | grep -E "^TetraTrace:|template\(s\) created" | sed 's/^/  /'

echo
if $ai; then
  echo "Local AI: making sure the model ${TETRATRACE_AI_MODEL} is downloaded..."
  "${COMPOSE[@]}" exec -T tetratrace-ollama ollama pull "$TETRATRACE_AI_MODEL" >/dev/null \
    && echo "  ${TETRATRACE_AI_MODEL} ready (offline, CPU)" \
    || echo "  Could not download the model; the assistant works without it. Retry: ./start.sh"
fi

echo "TetraTrace is running: http://localhost:8711"
