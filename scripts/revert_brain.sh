#!/bin/bash
#
# revert_brain.sh — roll the brain back to the version it was running before
# the last update. The one-step undo for scripts/update_brain.sh.
#
# WHY ONE STEP ONLY
#   The previous version is the one version known to be database-compatible —
#   the brain was just running it. Reverting further back can cross a schema
#   migration (new tables, embedding-dimension changes) and leave old code
#   against a newer database. So this script reverts only to the commit
#   update_brain.sh recorded in .update-prev-commit — no arbitrary version
#   picking.
#
# Safe by default:
#   - Backs up .env (timestamped) before touching anything
#   - Volumes persist across the rebuild (chats, documents, models survive)
#   - Verifies /health after rebuild
#
# Usage:
#   ./scripts/revert_brain.sh
#
# Invoked by the console "Revert to previous version" button via /admin/revert.

set -e

BRAIN_DIR="${1:-${BRAIN_DIR:-/home/hbar/brain}}"   # a member's checkout as the argument (docs/MULTI_INSTANCE.md)
env_line() { grep -m1 -oP "^$1=\K.*" "$BRAIN_DIR/.env" 2>/dev/null | tr -d "\"'" || true; }
PROJECT="${COMPOSE_PROJECT_NAME:-$(env_line COMPOSE_PROJECT_NAME)}"
[ -n "$PROJECT" ] && export COMPOSE_PROJECT_NAME="$PROJECT"
PROJECT="${PROJECT:-$(basename "$BRAIN_DIR")}"
# A member's checkout on a shared box is group-readable by its own bridge and hands; nothing this
# script writes may be group-writable, or the hands could edit what root reruns (install.sh).
[ -n "$(env_line COMPOSE_PROJECT_NAME)" ] && umask 027
API_PORT="$(env_line BRAIN_API_PORT)"
HEALTH_URL="${HEALTH_URL:-http://127.0.0.1:${API_PORT:-8010}/health}"
STAMP="$BRAIN_DIR/.update-prev-commit"
TS=$(date +%Y%m%d-%H%M%S)

cd "$BRAIN_DIR"

# One update or revert at a time on this checkout (scripts/update_lock.sh).
. "$(dirname "$(readlink -f "$0")")/update_lock.sh"
take_update_lock revert

# git's dubious-ownership guard blocks all git commands when this runs as root
# in-container against the uid-1000-owned bind-mounted repo. Mark it safe.
git config --global --add safe.directory "$BRAIN_DIR" 2>/dev/null || true

echo ""
echo "==> Brain revert — $TS"
echo "==> Working directory: $BRAIN_DIR"
echo ""

# Confirm git can operate here. Capture stderr so a real failure is reported
# accurately rather than misdiagnosed.
if ! git_dir_err=$(git rev-parse --git-dir 2>&1 >/dev/null); then
    echo "✗ git cannot operate on the repository at $BRAIN_DIR"
    echo "  git said: ${git_dir_err:-(no detail)}"
    exit 1
fi

# Need a recorded rollback point.
if [ ! -s "$STAMP" ]; then
    echo "✗ No previous version recorded — nothing to revert to."
    echo "  A rollback point is created the next time you run an update."
    exit 1
fi
PREV=$(tr -d '[:space:]' < "$STAMP")

if ! git cat-file -e "${PREV}^{commit}" 2>/dev/null; then
    echo "✗ Recorded previous commit $PREV is not present in this repo."
    echo "  Cannot revert."
    exit 1
fi

CURRENT=$(git rev-parse HEAD)
if [ "$CURRENT" = "$PREV" ]; then
    echo "✓ Already on the previous version ($(git rev-parse --short "$PREV")). Nothing to do."
    exit 0
fi

echo "==> Currently running:"
git log --oneline -1 "$CURRENT"
echo "==> Reverting to:"
git log --oneline -1 "$PREV"
echo ""

# Backup .env
if [ -f .env ]; then
    install -m 600 .env ".env.bak-revert-$TS"   # owner-only (FOUNDRY-1)
    echo "✓ Backed up .env → .env.bak-revert-$TS"
fi

echo "==> Resetting code to $(git rev-parse --short "$PREV")..."
git reset --hard "$PREV"

# Rebuild. Same constraint as update_brain.sh: this script runs inside the api
# container, so `docker compose up -d --build` would kill itself when it
# recreates api. Build everything, recreate non-api here, hand the api recreate
# to a detached helper container that outlives the api container being replaced.
echo ""
echo "==> Rebuilding services (this can take 1-3 minutes)..."
echo "    Your chats, documents, and models persist — only code is rebuilt."
docker compose build
docker compose up -d --no-deps --no-build nodeos ui public-chat
echo "==> Recreating the api container via a detached helper..."
docker run -d --rm \
    -v /var/run/docker.sock:/var/run/docker.sock \
    -v "$BRAIN_DIR":"$BRAIN_DIR" -w "$BRAIN_DIR" \
    ${COMPOSE_PROJECT_NAME:+-e COMPOSE_PROJECT_NAME="$COMPOSE_PROJECT_NAME"} \
    "${PROJECT}-api" \
    docker compose up -d --no-deps --no-build api
echo "    api is restarting on the new image — the live log stops here if you"
echo "    ran this from the Update tab; that is expected."

# Health check
echo ""
echo "==> Waiting for brain to come back online..."
sleep 5
HEALTHY=0
for i in {1..30}; do
    if curl -fsS "$HEALTH_URL" > /dev/null 2>&1; then
        HEALTHY=1
        break
    fi
    sleep 2
done

if [ $HEALTHY -eq 1 ]; then
    echo ""
    echo "✓ Revert complete. Brain is healthy."
    echo "==> Now running:"
    git log --oneline -1
else
    echo ""
    echo "✗ Brain did not return to a healthy state after the revert."
    echo "  Check 'docker compose logs' for errors."
    exit 1
fi
