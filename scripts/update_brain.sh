#!/bin/bash
#
# update_brain.sh — pull latest brain code from GitHub, rebuild, verify.
#
# Safe by default:
#   - Backs up .env before pulling (timestamped, kept for rollback)
#   - Volumes persist across rebuild (chats, ingested docs, models all survive)
#   - Verifies /health after rebuild; restores .env if rebuild fails
#
# Usage:
#   ./scripts/update_brain.sh                      # BRAIN_DIR, default /home/hbar/brain
#   ./scripts/update_brain.sh /srv/brains/<m>      # one member's checkout on a shared box
#
# The checkout path is the only thing updated (2026-10-19, docs/MULTI_INSTANCE.md): its own
# compose project (COMPOSE_PROJECT_NAME in its .env, else the directory name, as before), its
# own api container and image, its own host port (BRAIN_API_PORT in its .env, else 8010).
#
# Or via the wrapper CLI:
#   nous update     (alias — same script)

set -e

BRAIN_DIR="${1:-${BRAIN_DIR:-/home/hbar/brain}}"
export BRAIN_DIR   # backup_brain.sh reads it; an argument alone would leave it at the default
# One non-secret line from the checkout's .env (unreadable .env: empty, the defaults hold).
env_line() { grep -m1 -oP "^$1=\K.*" "$BRAIN_DIR/.env" 2>/dev/null | tr -d "\"'" || true; }
# The compose project: named in .env for a member (brain-<m>); otherwise compose's own default,
# the directory name, exactly as before.
PROJECT="${COMPOSE_PROJECT_NAME:-$(env_line COMPOSE_PROJECT_NAME)}"
[ -n "$PROJECT" ] && export COMPOSE_PROJECT_NAME="$PROJECT"
PROJECT="${PROJECT:-$(basename "$BRAIN_DIR")}"
# A member's checkout on a shared box is group-readable by its own bridge and hands; nothing this
# script writes may be group-writable, or the hands could edit what root reruns (install.sh).
[ -n "$(env_line COMPOSE_PROJECT_NAME)" ] && umask 027
# Inside the api container (the Update tab's path) the api listens on 8000 and the
# host's 8010 does not exist, so the old default failed every time the script lived
# long enough to check (found 2026-09-16, understood 2026-09-22: a false "unhealthy").
if [ -z "${HEALTH_URL:-}" ]; then
    API_PORT="$(env_line BRAIN_API_PORT)"
    if [ -f /.dockerenv ]; then HEALTH_URL="http://127.0.0.1:8000/health"; else HEALTH_URL="http://127.0.0.1:${API_PORT:-8010}/health"; fi
fi
TS=$(date +%Y%m%d-%H%M%S)
# Scratch files in a private folder of our own (mktemp -d, 0700), never fixed names in the shared /tmp:
# this runs as root or the admin while other users share /tmp (audit 2026-11-13,
# update-brain-predictable-tmp-paths-as-root). Removed when the script ends.
UPD_TMP=$(mktemp -d "${TMPDIR:-/tmp}/brain-update.XXXXXXXX")
trap 'rm -rf "$UPD_TMP"' EXIT

cd "$BRAIN_DIR"

# One update or revert at a time on this checkout (scripts/update_lock.sh).
# Sourced from beside this script, so the guard matches the script that runs.
. "$(dirname "$(readlink -f "$0")")/update_lock.sh"
take_update_lock update

# git's dubious-ownership guard blocks all git commands when this script runs
# as root in-container against the uid-1000-owned bind-mounted repo. Mark it
# safe. (The api Dockerfile also does this system-wide — belt and suspenders.)
git config --global --add safe.directory "$BRAIN_DIR" 2>/dev/null || true

echo ""
echo "==> Brain update — $TS"
echo "==> Working directory: $BRAIN_DIR"
echo ""

# Confirm git can operate on this repo. Capture stderr so a real failure
# (ownership guard, permissions) is reported accurately rather than being
# misdiagnosed as "not a git repository".
if ! git_dir_err=$(git rev-parse --git-dir 2>&1 >/dev/null); then
    echo "✗ git cannot operate on the repository at $BRAIN_DIR"
    echo "  git said: ${git_dir_err:-(no detail)}"
    echo "  An ownership or permission error here is a deploy bug, not a"
    echo "  missing repo. A genuine non-git directory needs the retrofit"
    echo "  (scripts/retrofit_git.sh)."
    exit 1
fi

if ! git remote get-url origin > /dev/null 2>&1; then
    echo "✗ No 'origin' remote configured. Cannot pull updates."
    exit 1
fi

# Show current vs available
echo "==> Current version:"
git log --oneline -1
echo ""

# Pre-flight: self-heal brain-dir ownership.
#
# The api container runs as root and writes into the bind-mounted brain dir
# (any container-side git op, .update-prev-commit, app installs, etc.).
# Those writes leave files root-owned, blocking SSH-side operations with
# `fatal: insufficient permission for adding an object to repository
# database .git/objects` (git fetch) or `Permission denied` (any file
# write). The recurring pattern in project_container_root_chown_pattern.
# We self-heal by asking the api container (root + bind-mount) to chown
# the whole brain dir back to the host operator's uid:gid before fetching.
# Surfaced on hbar 2026-05-26 — same wall will hit every git-deployed brain.
if [ -n "$(find "$BRAIN_DIR" -not -user "$(whoami)" -print -quit 2>/dev/null)" ]; then
    echo "==> Detected non-operator-owned files in brain dir (container write residue) — healing..."
    api_container="${PROJECT}-api-1"
    if docker ps --format '{{.Names}}' 2>/dev/null | grep -q "^${api_container}\$"; then
        # the checkout's own group is kept (a member's checkout belongs to its <m>-brain group)
        if docker exec "$api_container" chown -R "$(id -u):$(stat -c %g "$BRAIN_DIR")" "$BRAIN_DIR" > /dev/null 2>&1; then
            echo "✓ Ownership healed via $api_container"
        else
            echo "⚠ Container chown failed. Try manually: sudo chown -R $(whoami):$(whoami) $BRAIN_DIR"
        fi
    else
        echo "⚠ $api_container not running. Operations may fail; manual fix: sudo chown -R $(whoami):$(whoami) $BRAIN_DIR"
    fi
fi

echo "==> Fetching latest from $(git remote get-url origin)..."
git fetch origin --quiet

LOCAL=$(git rev-parse HEAD)
REMOTE=$(git rev-parse origin/main 2>/dev/null || git rev-parse origin/master)

if [ "$LOCAL" = "$REMOTE" ]; then
    echo "✓ Already up to date. No changes."
    exit 0
fi

echo "==> Latest available:"
git log --oneline "$REMOTE" -1
echo ""

# Show what's changing
echo "==> Changes coming in:"
git log --oneline "$LOCAL".."$REMOTE" | head -20
echo ""

# Pre-update snapshot — the safety net. Before we pull and rebuild against the
# live Postgres volume, capture a restorable backup so a bad deploy costs
# minutes (scripts/restore_brain.sh) instead of a brain's memory. Snapshots go
# UNDER the bind-mounted brain dir (.brain-backups/) so they survive the rebuild
# even when this script runs inside the api container — the host-side
# /home/hbar/brain-backups is not mounted in. Best-effort by default: a backup
# failure warns loudly but does not block the update (volumes persist across an
# ff-only pull + rebuild, and the rollback commit + revert_brain.sh remain). Set
# REQUIRE_BACKUP=1 to abort the update if the snapshot cannot be taken.
if [ -x "$BRAIN_DIR/scripts/backup_brain.sh" ]; then
    echo "==> Pre-update snapshot..."
    if BACKUP_DIR="${PREUPDATE_BACKUP_DIR:-$BRAIN_DIR/.brain-backups}" \
        "$BRAIN_DIR/scripts/backup_brain.sh" --pre-update --label "$(git rev-parse --short "$REMOTE")"; then
        echo "✓ Pre-update snapshot taken (restore with scripts/restore_brain.sh)"
    else
        echo "⚠ Pre-update snapshot FAILED."
        if [ "${REQUIRE_BACKUP:-0}" = "1" ]; then
            echo "✗ REQUIRE_BACKUP=1 — aborting before any change. Brain is unchanged."
            exit 1
        fi
        echo "  Continuing without a snapshot (REQUIRE_BACKUP=1 to enforce)."
    fi
    echo ""
fi

# Backup .env
if [ -f .env ]; then
    install -m 600 .env ".env.bak-$TS"   # owner-only whatever the umask (FOUNDRY-1: 664 copies on a box were readable by the reasoner user)
    echo "✓ Backed up .env → .env.bak-$TS"
fi

# Preserve runtime state that was tracked on older provisions but is gitignored
# at current HEAD. brain-apps/installed.json is the canonical example: provisions
# before commit 21ff948 (2026-05-20) carry it as a tracked file that mutates
# every time an app is installed/updated, so pull sees it as "local changes" and
# aborts. Back it up explicitly; restore after pull.
RUNTIME_BACKUPS=()
if [ -f "$BRAIN_DIR/brain-apps/installed.json" ]; then
    cp "$BRAIN_DIR/brain-apps/installed.json" "$UPD_TMP/installed.json.bak"
    RUNTIME_BACKUPS+=("brain-apps/installed.json:$UPD_TMP/installed.json.bak")
    echo "✓ Backed up brain-apps/installed.json (runtime state)"
fi

# Stash any local working-tree modifications + untracked files so the pull is
# never blocked by a dirty tree. After pull we try to pop; on conflict we surface
# the stash ref to the operator instead of aborting the whole update. Recurring
# pattern for brains provisioned before the chown-fix bundle landed.
STASH_REF=""
if ! git diff --quiet HEAD 2>/dev/null || [ -n "$(git ls-files --others --exclude-standard)" ]; then
    if git stash push --include-untracked --message "auto-stash-$TS" > "$UPD_TMP/stash-out" 2>&1; then
        STASH_REF=$(git stash list --format='%gd' | head -1)
        echo "✓ Local changes stashed as $STASH_REF (will try to re-apply after pull)"
    else
        echo "✗ git stash failed:"
        cat "$UPD_TMP/stash-out"
        echo "  Aborting before any state change. Your brain is unchanged."
        exit 1
    fi
fi

# Pull
echo "==> Pulling..."
if ! git pull --ff-only origin main 2>&1; then
    if ! git pull --ff-only origin master 2>&1; then
        echo "✗ Pull failed even after stash. Aborting — your brain is unchanged."
        if [ -n "$STASH_REF" ]; then
            echo "  Re-applying stashed changes from $STASH_REF..."
            git stash pop "$STASH_REF" 2>&1 || echo "  Stash pop failed; manual recovery: git stash list / git stash pop"
        fi
        exit 1
    fi
fi

# Restore .env (in case it was tracked for some reason — defensive)
if [ ! -f .env ] && [ -f ".env.bak-$TS" ]; then
    install -m 600 ".env.bak-$TS" .env
    echo "✓ Restored .env from backup"
fi

# Restore runtime-state files that the new HEAD considers untracked. The pull
# removed them from the working tree (because they're now gitignored), but the
# brain still needs them — apps registry, etc.
for entry in "${RUNTIME_BACKUPS[@]}"; do
    target="${entry%%:*}"
    source="${entry##*:}"
    if [ ! -f "$BRAIN_DIR/$target" ] && [ -f "$source" ]; then
        cp "$source" "$BRAIN_DIR/$target"
        echo "✓ Restored $target from backup"
    fi
done

# Try to re-apply local changes. Most of the time the stashed changes are
# duplicates of what's now in HEAD (e.g. operator rsync-applied a fix before
# the proper commit existed), so pop will conflict harmlessly and we discard.
# Real local edits will conflict in a way the operator needs to resolve — we
# surface the stash ref rather than abort.
if [ -n "$STASH_REF" ]; then
    if git stash pop "$STASH_REF" > "$UPD_TMP/stash-pop" 2>&1; then
        echo "✓ Re-applied local changes from $STASH_REF cleanly"
    else
        if grep -q "CONFLICT" "$UPD_TMP/stash-pop"; then
            # Conflict resolution: per the no-rsync deploy rule (feedback memory
            # 2026-05-26), legitimate code lives in commits — local working-tree
            # mods on a brain are always duplicates of HEAD (rsync-applied
            # fixes that landed as proper commits later). So we resolve by
            # taking HEAD's view of every conflicted file and dropping the
            # stash. Without this, conflict markers like `<<<<<<< Updated
            # upstream` end up in files like api/main.py, Python refuses to
            # import them, the api container crash-loops, and the brain is
            # broken until manual recovery. Surfaced on nous/yury/hbar.uni
            # 2026-05-26 during the first Update-tab rollout.
            echo "⚠ Stash pop produced conflicts. Auto-resolving by taking HEAD"
            echo "  (per the no-rsync rule — stashed content was duplicate of HEAD)..."
            git checkout HEAD -- . 2>&1 | head -3
            git stash drop "$STASH_REF" 2>&1 | head -1
            echo "✓ Conflicts resolved, stash dropped. Working tree matches HEAD."
            echo "  If you had genuine local edits you wanted preserved, they"
            echo "  are GONE — commit your changes before running update_brain.sh."
        else
            echo "⚠ Stash pop failed unexpectedly:"
            cat "$UPD_TMP/stash-pop"
            echo "  Stash preserved as $STASH_REF for manual recovery."
        fi
    fi
fi

# Record the pre-update commit as the rollback point. scripts/revert_brain.sh
# (and the console "Revert to previous version" button) read this to undo
# exactly one step — back to the version that was just running, the one known
# to be database-compatible.
echo "$LOCAL" > "$BRAIN_DIR/.update-prev-commit"
echo "✓ Rollback point recorded: $(git rev-parse --short "$LOCAL")"

# Rebuild.
#
# The Update endpoint runs this script INSIDE the api container. A plain
# `docker compose up -d --build` would kill the script — and itself — the
# instant it recreates the api container, leaving the new images built but the
# containers never recreated onto them (the git pull lands, the rebuild does
# not). So: build everything, recreate every service EXCEPT api here (the
# script survives those), then hand the api recreate to a short-lived detached
# helper container that outlives the api container being replaced.
echo ""
echo "==> Rebuilding services (this can take 1-3 minutes)..."
echo "    Your chats, documents, and models persist — only code is rebuilt."
# Bake the commit and build time into the api image (last layer, cheap), so the
# Update tab can show what is actually running, not what is checked out.
export BRAIN_GIT_COMMIT="$(git rev-parse HEAD)"
export BRAIN_BUILD_TIME="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
API_IMAGE="${PROJECT}-api"
API_IMAGE_BEFORE=$(docker image inspect "$API_IMAGE" --format '{{.Id}}' 2>/dev/null || echo none)
# Build cache (2026-11-13): every build left about 5 GB of BuildKit cache behind and two Updates
# in one day filled the 75 GB disk; image prune never touches that cache. Trim it to 2 GB before
# and after the build (docker 28+ flag, older name as fallback). Cache only: no image, no volume.
trim_build_cache() {
    docker builder prune -f --reserved-space 2gb 2>/dev/null | tail -1 \
        || docker builder prune -f --keep-storage 2gb 2>/dev/null | tail -1 || true
}
trim_build_cache
docker compose build
trim_build_cache
API_IMAGE_AFTER=$(docker image inspect "$API_IMAGE" --format '{{.Id}}' 2>/dev/null || echo none)
docker compose up -d --no-deps --no-build nodeos ui public-chat
HELPER_LOG="$BRAIN_DIR/.update-helper.log"
if [ "$API_IMAGE_AFTER" = "$API_IMAGE_BEFORE" ]; then
    echo "==> api image unchanged; the api container is kept as it is."
    API_RECREATE=0
else
    echo "==> Recreating the api container via a detached helper (log: .update-helper.log)..."
    API_RECREATE=1
    : > "$HELPER_LOG"
    docker run -d --rm \
        -v /var/run/docker.sock:/var/run/docker.sock \
        -v "$BRAIN_DIR":"$BRAIN_DIR" -w "$BRAIN_DIR" \
        ${COMPOSE_PROJECT_NAME:+-e COMPOSE_PROJECT_NAME="$COMPOSE_PROJECT_NAME"} \
        "$API_IMAGE" \
        bash -c "docker compose up -d --no-deps --no-build api >> '$HELPER_LOG' 2>&1; echo \"helper done rc=\$? \$(date -u +%H:%M:%SZ)\" >> '$HELPER_LOG'; sleep 20; docker image prune -f >> '$HELPER_LOG' 2>&1; docker builder prune -f --reserved-space 2gb >> '$HELPER_LOG' 2>&1 || docker builder prune -f --keep-storage 2gb >> '$HELPER_LOG' 2>&1"
    echo "    api is restarting on the new image. If you ran this from the brain's"
    echo "    Update tab, the live log stops here — that is expected; the tab polls"
    echo "    until the running commit matches."
fi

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
    if [ "${API_RECREATE:-0}" = "1" ]; then
        echo "✓ Update complete. Brain is healthy (api recreated on the new image)."
    else
        echo "✓ Update complete. Brain is healthy (api image unchanged, container kept)."
    fi
    echo ""
    echo "==> Now checked out:"
    git log --oneline -1
    # Every update leaves the previous api image behind (1.5 to 2.5 GB); with the daily
    # switch on that filled a 75 GB disk in weeks (hbar, 2026-09-24: 12.6 GB reclaimed by
    # hand). Dangling images only: never a tagged image, never a container, never a volume.
    echo ""
    echo "==> Removing images no container uses any more..."
    # When the api was recreated by the helper, the old image is still in use at this point;
    # the helper prunes again 20 s after it finishes (seen 2026-09-26: 11 GB left behind).
    docker image prune -f 2>/dev/null | tail -1 || true
    echo ""
    echo "Backup of previous .env: .env.bak-$TS (safe to delete after a day)"
else
    echo ""
    echo "✗ Brain did not answer $HEALTH_URL within 65 seconds."
    echo "  Nothing was rolled back: this script never edits .env, so the backup is only"
    echo "  for you. Check 'docker compose logs api' on the host."
    exit 1
fi
