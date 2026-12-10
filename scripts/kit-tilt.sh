#!/usr/bin/env bash
# scripts/kit-tilt.sh: a Workshop kit's tilt slot on the member's desk (created 2026-12-10, SOCIO-KIT-1).
#
#   bash scripts/kit-tilt.sh <member> --dry-run|--apply
#
# Puts the empty tilt slot ~/out/kit/tilt.json on the member's hands user's desk (<member>-hands on a shared box,
# else hands): { "field": "", "links": [], "corpus_folder": "" }. Kit apps (brain-apps/shipped/science-kit) read it
# through the bridge intent files.read; the person (or the operator, on their word) fills it. Never over an
# existing file: a slot already there is theirs and is left alone. Nothing goes into memory here.
# KIT_HANDS_HOME (tests): the hands home to write into, without sudo.
set -euo pipefail
M="${1:-}"; MODE="${2:-}"
[[ "$M" =~ ^[a-z][a-z0-9-]{1,30}$ ]] || { echo "RED: bad member name"; exit 2; }
case "$MODE" in --dry-run|--apply) ;; *) echo "usage: kit-tilt.sh <member> --dry-run|--apply"; exit 2 ;; esac
if [ -n "${KIT_HANDS_HOME:-}" ]; then
  H="$KIT_HANDS_HOME"; AS=()
else
  U="$M-hands"; id "$U" >/dev/null 2>&1 || U=hands
  id "$U" >/dev/null 2>&1 || { echo "RED: no hands user for $M"; exit 1; }
  H=$(getent passwd "$U" | cut -d: -f6); AS=(sudo -u "$U" -H)
fi
F="$H/out/kit/tilt.json"
if "${AS[@]}" test -e "$F"; then
  echo "   kit: tilt slot already on $F (kept)"
elif [ "$MODE" = --apply ]; then
  "${AS[@]}" mkdir -p "$H/out/kit"
  printf '%s\n' '{"field": "", "links": [], "corpus_folder": ""}' | "${AS[@]}" tee "$F" >/dev/null
  echo "   kit: empty tilt slot written to $F"
else
  echo "   would write the empty tilt slot to $F"
fi
