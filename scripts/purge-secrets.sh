#!/usr/bin/env bash
# TetraTrace — b1tw1z:3
# Remove the session/JWT keys that were committed in early history from every
# commit, then force-push. Everyone with a clone must re-clone afterwards
# (commit ids change).
#
# Usage: scripts/purge-secrets.sh            rewrite history locally, show the result
#        scripts/purge-secrets.sh --push     ... and force-push main to origin
#
# Needs git-filter-repo (pip install git-filter-repo, or: nix-shell -p git-filter-repo).
set -euo pipefail
cd "$(dirname "$0")/.."

push=false
[[ "${1:-}" == "--push" ]] && push=true

if [[ -n "$(git status --porcelain --untracked-files=no)" ]]; then
  echo "Commit or stash your changes first." >&2
  exit 1
fi

remote_url="$(git remote get-url origin)"
expressions="$(mktemp)"
trap 'rm -f "$expressions"' EXIT
# Each line: <literal secret>==><replacement>
cat > "$expressions" <<'EOF'
***REMOVED***==>***REMOVED***
***REMOVED***==>***REMOVED***
POSTGRES_PASSWORD=***REMOVED***==>POSTGRES_PASSWORD=***REMOVED***
EOF

# start.sh and start.ps1 only keep SHA-256 hashes of these keys, so every plain-text
# copy in history can be replaced.
git filter-repo --force --replace-text "$expressions"

# filter-repo removes the origin remote as a safety measure; put it back.
git remote add origin "$remote_url" 2>/dev/null || git remote set-url origin "$remote_url"

echo "Remaining occurrences of the leaked keys (should be none):"
if git log --all -p | grep -qE '5d2f7d6ed8bb9640|50ae82b4903feb72'; then echo "  STILL FOUND"; exit 1; else echo "  none"; fi

if $push; then
  git push --force origin main
  echo "Force-pushed. Ask collaborators to re-clone."
else
  echo "History rewritten locally. Push with: git push --force origin main"
fi
