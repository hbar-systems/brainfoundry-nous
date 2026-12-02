#!/usr/bin/env bash
# scripts/deck-features.sh: the lectures pack's box part (created 2026-12-02, PARENTS-PACKS-1).
#
#   bash scripts/deck-features.sh <member> --dry-run|--apply
#
# Writes the deck features the person has ticked to ~/.config/deck/features.json of the member's hands user
# (<member>-hands on a shared box, else hands), where scripts/deck/make-deck.py reads them. A file already there
# is the person's own choice and is never overwritten; without one, the five defaults are written, all ticked:
# visuals, citations, notes, cards, summary. It also says whether the deck venv (python-pptx, for the editable
# PPTX) is there for that user; it does not install it.
# DECK_HANDS_HOME (tests): the hands home to write into, without sudo.
set -euo pipefail
M="${1:-}"; MODE="${2:-}"
[[ "$M" =~ ^[a-z][a-z0-9-]{1,30}$ ]] || { echo "RED: bad member name"; exit 2; }
case "$MODE" in --dry-run|--apply) ;; *) echo "usage: deck-features.sh <member> --dry-run|--apply"; exit 2 ;; esac
DEFAULTS='{"features": {"visuals": true, "citations": true, "notes": true, "cards": true, "summary": true}, "by": "lectures pack defaults (all ticked); the person changes them"}'

if [ -n "${DECK_HANDS_HOME:-}" ]; then
  H="$DECK_HANDS_HOME"; AS=()
else
  U="$M-hands"; id "$U" >/dev/null 2>&1 || U=hands
  id "$U" >/dev/null 2>&1 || { echo "RED: no hands user for $M"; exit 1; }
  H=$(getent passwd "$U" | cut -d: -f6); AS=(sudo -u "$U" -H)
fi
F="$H/.config/deck/features.json"

if "${AS[@]}" test -f "$F"; then
  echo "   features: $F is there (their ticks), kept"
elif [ "$MODE" = --apply ]; then
  "${AS[@]}" mkdir -p "$H/.config/deck"
  printf '%s\n' "$DEFAULTS" | "${AS[@]}" tee "$F" >/dev/null
  echo "   features: wrote the defaults to $F (all five ticked)"
else
  echo "   would write the defaults to $F (all five ticked)"
fi
if "${AS[@]}" test -x "$H/.local/deck-venv/bin/python"; then
  echo "   deck venv: there (editable PPTX)"
else
  echo "   deck venv: missing for this user; the PPTX falls back to pictures (docs/DECK.md, one pip line)"
fi
