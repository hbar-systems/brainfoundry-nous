#!/usr/bin/env bash
# scripts/member-pack.sh: install one pack's box part for one member, in one command (created 2026-11-29, VISIT-KIT-1).
#
#   bash scripts/member-pack.sh <member> <pack> --plan                 the steps, filled; touches nothing, needs nothing
#   bash scripts/member-pack.sh <member> <pack> --dry-run [--host IP] [--plugin DIR]   each step's own dry run
#   bash scripts/member-pack.sh <member> <pack> --apply   [--host IP] [--plugin DIR]   the real install
#
# Reads brain-apps/packs/<pack>.json: its `host` steps (template scripts under scripts/ or a named verb) run in order,
# as the box's admin; the first red stops the rest. Its `apps` install inside the brain through the api's own door
# (POST /apps/packs/<pack>/install, the owner's key from the member's .env, never printed); a pack with no apps skips it.
# Per-member content (the person's language, rooms on the start page) is not here: the operator's start page builder
# adds the pack's rooms. Values are checked before they are filled: member [a-z0-9-], host an address, plugin an
# existing checkout. Defaults: --host = this box's public IPv4 (hostname -I, first non-private); --plugin =
# MUSIC_PLUGIN. Writes one line per run to /srv/brains/<member>/packs.log (time, pack, version, mode, rc).
set -euo pipefail
usage() { sed -n '2,13p' "$0"; exit 2; }
[ $# -ge 3 ] || usage
M="$1"; PACK="$2"; shift 2
MODE=""; HOST=""; PLUGIN="${MUSIC_PLUGIN:-}"
while [ $# -gt 0 ]; do
  case "$1" in
    --plan|--dry-run|--apply) MODE="${1#--}" ;;
    --host) shift; HOST="$1" ;;
    --plugin) shift; PLUGIN="$1" ;;
    *) usage ;;
  esac
  shift
done
[ -n "$MODE" ] || usage
DIR="$(cd "$(dirname "$0")/.." && pwd)"
[[ "$M" =~ ^[a-z][a-z0-9-]{1,30}$ ]] || { echo "RED: bad member name"; exit 2; }
[[ "$PACK" =~ ^[a-z0-9][a-z0-9-]{0,30}[a-z0-9]$ ]] || { echo "RED: bad pack name"; exit 2; }
PJ="$DIR/brain-apps/packs/$PACK.json"
[ -f "$PJ" ] || { echo "RED: no pack $PACK ($PJ)"; exit 2; }

if [ "$MODE" != plan ] && [ -z "$HOST" ]; then
  HOST=$(hostname -I 2>/dev/null | tr ' ' '\n' | grep -E '^[0-9.]+$' \
         | grep -vE '^(10\.|127\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.|100\.(6[4-9]|[7-9][0-9]|1[01][0-9]|12[0-7])\.)' | head -1 || true)
fi
case "$MODE" in plan) STEP_MODE="--dry-run"; KIT_MODE="--dry-run" ;; dry-run) STEP_MODE="--dry-run"; KIT_MODE="--dry-run" ;;
                apply) STEP_MODE="--apply"; KIT_MODE="" ;; esac

# the steps, filled and checked (python: json + the same checks the schema makes)
STEPS=$(python3 - "$PJ" "$M" "${HOST:-<host>}" "${PLUGIN:-<plugin>}" "$STEP_MODE" "$KIT_MODE" "$MODE" <<'EOF'
import json, os, re, sys
pj, m, host, plugin, mode, kit_mode, run_mode = sys.argv[1:]
p = json.load(open(pj))
h = p.get("host")
if not h:
    print("#none"); sys.exit(0)
needs = set(h.get("needs", []))
if run_mode != "plan":
    if "host" in needs and not re.match(r"^[A-Za-z0-9.:-]+$", host or ""):
        sys.exit("RED: this pack needs --host (the box's public address); none found")
    if "plugin" in needs and not (os.path.isdir(plugin) and re.match(r"^/[A-Za-z0-9_./-]+$", plugin)):
        sys.exit("RED: this pack needs --plugin <ableton-systems checkout> (or MUSIC_PLUGIN); got %r" % plugin)
vals = {"member": m, "host": host, "plugin": plugin, "mode": mode, "kit_mode": kit_mode}
ok = re.compile(r"^(scripts/[a-z0-9_.-]+\.sh( [A-Za-z0-9{}_./=<>-]+)*|restart-bridge)$")
print("#pack %s %s" % (p["name"], p["version"]))
for s in h["steps"]:
    if not ok.match(s["run"]):
        sys.exit("RED: step %s: run %r is not a template script or a known verb" % (s["id"], s["run"]))
    cmd = s["run"].format(**vals)
    cmd = re.sub(r" +", " ", cmd).strip()
    purpose = s["purpose"].format(**vals)
    print("%s\t%s\t%s" % (s["id"], cmd, purpose))
EOF
) || { echo "$STEPS" | tail -1; exit 1; }

HEAD=$(head -1 <<<"$STEPS")
[ "$HEAD" = "#none" ] && { echo "== $PACK has no box part"; }
read -r _ PNAME PVER <<<"$HEAD" || true
echo "== $M: pack ${PNAME:-$PACK} ${PVER:-} ($MODE)${HOST:+, host $HOST}${PLUGIN:+, plugin $PLUGIN}"
T0=$(date +%s); RC=0; N=0
while IFS=$'\t' read -r ID CMD PURPOSE; do
  [ -n "$ID" ] || continue
  case "$ID" in \#*) continue ;; esac
  N=$((N+1))
  echo ""
  echo "== step $N $ID: $PURPOSE"
  if [ "$MODE" = plan ]; then echo "   $CMD"; continue; fi
  if [ "$CMD" = restart-bridge ]; then
    if [ "$MODE" = apply ]; then
      sudo systemctl restart "cc-bridge-$M" </dev/null; sleep 5
      [ "$(systemctl is-active "cc-bridge-$M")" = active ] || { echo "RED: cc-bridge-$M not active after the restart"; RC=1; break; }
      echo "   cc-bridge-$M active"
    else echo "   would: sudo systemctl restart cc-bridge-$M"; fi
    continue
  fi
  # shellcheck disable=SC2086
  set +e; ( cd "$DIR" && bash $CMD ) </dev/null; rc=$?; set -e
  [ "$rc" = 0 ] || { echo "RED: step $ID exit $rc (the steps after it did not run)"; RC=$rc; break; }
done <<<"$STEPS"

# the pack's apps inside the brain (none in music 0.1.0)
NAPPS=$(python3 -c 'import json,sys; print(len(json.load(open(sys.argv[1])).get("apps", [])))' "$PJ")
if [ "$RC" = 0 ] && [ "$NAPPS" -gt 0 ]; then
  echo ""; echo "== apps: $NAPPS through POST /apps/packs/$PACK/install"
  if [ "$MODE" = apply ]; then
    P=$(awk -v m="$M" '$1==m {print $3}' /srv/brains/members.tsv 2>/dev/null)
    [ -n "$P" ] || { echo "RED: no api port for $M in /srv/brains/members.tsv"; exit 1; }
    KEY=$(sudo awk -F= '$1=="BRAIN_API_KEY"{print substr($0, index($0,"=")+1)}' "/srv/brains/$M/.env")
    code=$(curl -s -o /dev/null -w '%{http_code}' -X POST -H "X-API-Key: $KEY" "http://127.0.0.1:$P/apps/packs/$PACK/install"); unset KEY
    [ "$code" = 200 ] || { echo "RED: pack install answered $code"; RC=1; }
  else echo "   would: POST /apps/packs/$PACK/install on $M's api"; fi
fi

if [ "$MODE" = apply ] && [ -d "/srv/brains/$M" ]; then
  printf '%s\t%s\t%s\t%s\trc=%s\t%ss\n' "$(date -u +%FT%TZ)" "$PACK" "${PVER:-}" "$MODE" "$RC" "$(( $(date +%s) - T0 ))" \
    | sudo tee -a "/srv/brains/$M/packs.log" >/dev/null || true
fi
echo ""
[ "$RC" = 0 ] && echo "== $M: $PACK $MODE done in $(( $(date +%s) - T0 )) s" || echo "== $M: $PACK $MODE RED (rc $RC)"
exit "$RC"
