#!/usr/bin/env bash
# scripts/learn-subject.sh: a learning pack's box part (created 2026-12-02, PARENTS-PACKS-1).
#
#   bash scripts/learn-subject.sh <member> <subject> --dry-run|--apply
#
# Adds <subject> to the list the Learn app reads, ~/out/learn/subjects.json on the member's hands user's desk
# (<member>-hands on a shared box, else hands; the app reads it through the bridge intent files.read). The
# subject's data is brain-apps/shipped/learn/subjects/<subject>.json, shipped inside the app itself. Idempotent:
# a subject already listed is left alone; the order is the order of install. Nothing goes into memory here:
# the shelf's texts enter the brain only when the person asks for one.
# LEARN_HANDS_HOME (tests): the hands home to write into, without sudo.
set -euo pipefail
M="${1:-}"; S="${2:-}"; MODE="${3:-}"
[[ "$M" =~ ^[a-z][a-z0-9-]{1,30}$ ]] || { echo "RED: bad member name"; exit 2; }
[[ "$S" =~ ^[a-z][a-z0-9-]{1,30}$ ]] || { echo "RED: bad subject name"; exit 2; }
case "$MODE" in --dry-run|--apply) ;; *) echo "usage: learn-subject.sh <member> <subject> --dry-run|--apply"; exit 2 ;; esac
DIR="$(cd "$(dirname "$0")/.." && pwd)"
[ -f "$DIR/brain-apps/shipped/learn/subjects/$S.json" ] || { echo "RED: no subject $S in brain-apps/shipped/learn/subjects/"; exit 2; }

if [ -n "${LEARN_HANDS_HOME:-}" ]; then
  H="$LEARN_HANDS_HOME"; AS=()
else
  U="$M-hands"; id "$U" >/dev/null 2>&1 || U=hands
  id "$U" >/dev/null 2>&1 || { echo "RED: no hands user for $M"; exit 1; }
  H=$(getent passwd "$U" | cut -d: -f6); AS=(sudo -u "$U" -H)
fi
F="$H/out/learn/subjects.json"
CUR=$("${AS[@]}" cat "$F" 2>/dev/null || echo '{"subjects": []}')
NEW=$(python3 -c '
import json, sys, datetime
try:
    d = json.loads(sys.argv[1])
except ValueError:
    d = {}
subs = [s for s in d.get("subjects") or [] if isinstance(s, str)]
if sys.argv[2] in subs:
    print("SAME"); sys.exit(0)
subs.append(sys.argv[2])
print(json.dumps({"subjects": subs, "updated": datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%MZ"),
                  "by": "scripts/learn-subject.sh"}, ensure_ascii=False))
' "$CUR" "$S")
if [ "$NEW" = SAME ]; then
  echo "   learn: $S already on $F"
elif [ "$MODE" = --apply ]; then
  "${AS[@]}" mkdir -p "$H/out/learn"
  printf '%s\n' "$NEW" | "${AS[@]}" tee "$F" >/dev/null
  echo "   learn: $S added to $F"
else
  echo "   would add $S to $F"
fi
