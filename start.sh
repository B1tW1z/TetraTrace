#!/usr/bin/env bash
# TetraTrace — b1tw1z:3
# Start all of TetraTrace: server, UI, database, the eleven TetraTrace workers, the local
# AI model and the optional upstream workers (Plaso, Extraction, Hayabusa, ...). On first
# run it also generates secrets, creates the admin user and adds the ready-made workflows.
#
# Usage: ./start.sh              Everything.
#        ./start.sh --minimal    Without the upstream workers (smaller download).
#        ./start.sh --rebuild    Rebuild images after changing ui/, server/ or workers/.
#        ./start.sh --no-ai      Without the local AI model (Ollama + Qwen2.5 3B, ~7 GB).
#
# The admin password is printed on first run; set it with TETRATRACE_ADMIN_PASSWORD=...
# Missing dependencies? ./install.sh checks and installs them.
set -euo pipefail
cd "$(dirname "$0")"

args=(--extras)
for arg in "$@"; do
  case "$arg" in
    --minimal) args=() ;;
    --rebuild) args+=(--rebuild) ;;
    --no-ai) args+=(--no-ai) ;;
    -h|--help) sed -n '2,13p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "Unknown option: $arg (see --help)" >&2; exit 2 ;;
  esac
done

if ! bash ./install.sh --check >/dev/null 2>&1; then
  echo "Some dependencies are missing:"
  bash ./install.sh --check || true
  read -r -p "Run the installer now? [y/N] " answer </dev/tty || answer=n
  if [[ "$answer" =~ ^[Yy] ]]; then
    bash ./install.sh || exit 1
  else
    exit 1
  fi
fi

exec bash deployment/Dockerfile/start.sh ${args[@]+"${args[@]}"}
