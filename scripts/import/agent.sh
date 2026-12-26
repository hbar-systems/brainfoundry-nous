#!/bin/bash
# Bring in this computer (SPOKE-3 "Courier", hbar 2026-11-16). The one line from your brain's home:
#
#   curl -fsSL https://<your brain>/api/bf/laptop/agent.sh | bash -s -- imp_...
#
# What it does, once, then it is gone:
#  1. It looks through your home folder and your cloud folders (iCloud Drive, Google Drive, Dropbox,
#     OneDrive, Box), and the session history of Codex and Claude Code (~/.codex/sessions,
#     ~/.claude/projects: only the session files, nothing else in those folders): names, sizes and
#     dates only. Nothing is read yet.
#  2. It sends that LIST to your own brain over HTTPS, with the one-time key in the line.
#     Never listed, only counted: hidden files, keys, passwords, mail, browser data, system folders.
#  3. You choose on your brain's home what to bring. It then sends exactly those files, and only
#     files it listed itself, then closes the key.
#  4. It deletes its temporary folder and stops. Nothing is installed, nothing keeps running, and
#     your brain has no way into this computer: this program only ever calls out to your brain.
#
# It runs as you, needs no password and no admin, and uses what every Mac has: bash, curl, find,
# stat, awk, gzip. The never-send rules below come from scripts/import/brain_import.py on the
# brain (one source). Read it before you run it: open the address above in a browser.
# Docs: docs/IMPORT.md, "Bring in this computer" (brainfoundry-nous).

main() {
set -u
umask 077
AGENT_VERSION="agent-sh/0.2.0"
TOKEN="${1:-}"
BASE="${2:-@@BASE@@}"
POLL="${BRAIN_AGENT_POLL:-3}"
# IMPORT-PACE-1: a busy brain answers "wait" (503); the file goes again after 2, 4, 8 ... 60 s, up to 8 times
BACKOFF_MAX="${BRAIN_AGENT_BACKOFF_MAX:-60}"
TRIES="${BRAIN_AGENT_TRIES:-8}"
RETRY_WAIT="${BRAIN_AGENT_RETRY_WAIT:-600}"
HOME_DIR="${BRAIN_AGENT_HOME:-$HOME}"

# ── words (@@LANG@@) ──
@@WORDS@@

say() { printf '%s\n' "$*"; }
sayf() { local f="$1"; shift; printf "$f\n" "$@"; }

# ── never-send rules (from brain_import.py on the brain) ──
SKIP_DIRS=(@@SKIP_DIRS@@)
SKIP_DIR_SUFFIXES=(@@DIR_SUFFIXES@@)
export BA_SECRET_RE='@@SECRET_RE@@'
export BA_READABLE=' @@READABLE@@ '
export BA_AUDIO=' @@AUDIO@@ '
export BA_MAX_FILE=@@MAX_FILE@@
export BA_MAX_AUDIO=@@MAX_AUDIO@@
export BA_MAX_ENTRIES=@@MAX_ENTRIES@@
export BA_MAX_NAME=400
IMAGES=' @@IMAGES@@ '
# the coding agents' history: label|folder under the home|deepest file (path parts, 0 any)
HISTORY_ROOTS=(@@HISTORY@@)
# FIRST-RUN-2: video, audio and pictures of any size, and any file over 25 MB, are listed to stay here (the
# brain keeps a card); "How I work": exact instruction files only (label|folder|name|depth), never settings,
# MCP, config or auth files; the AI tools' folders are only sized (key|folder), nothing in them is read.
export BA_MEDIA=' @@MEDIA@@ '
export BA_HOW_MAX=@@HOW_MAX@@
export BA_HOW_NEVER='@@HOW_NEVER@@'
HOW_ROOTS=(@@HOW@@)
APPS_DARWIN=(@@APPS_DARWIN@@)
APPS_LINUX=(@@APPS_LINUX@@)

LOOK=0
[ "$TOKEN" = "--look" ] && LOOK=1  # look only: walk and count here, send nothing, no key needed
case "$TOKEN" in
  imp_*|--look) ;;
  *) say "$W_BADTOKEN"; exit 2 ;;
esac
if [ "$LOOK" = 0 ] && ! printf '%s' "$TOKEN" | grep -Eq '^imp_[A-Za-z0-9_-]{32,64}$'; then say "$W_BADTOKEN"; exit 2; fi
case "$BASE" in
  https://*) ;;
  http://127.0.0.1:*|http://localhost:*|http://127.0.0.1|http://localhost) ;;
  *) say "$W_BADBASE"; exit 2 ;;
esac
BASE="${BASE%/}"
for tool in curl find stat awk gzip mktemp; do
  command -v "$tool" >/dev/null 2>&1 || { sayf "$W_MISSING" "$tool"; exit 3; }
done

TMP="$(mktemp -d "${TMPDIR:-/tmp}/brain-agent.XXXXXX")" || exit 3
FINISHED=0
cleanup() { rm -rf "$TMP"; }
trap cleanup EXIT
# the key goes to curl from a file, never on its command line (other programs can read those)
printf 'Authorization: Bearer %s\n' "$TOKEN" > "$TMP/auth"

api() {  # api <method> <path> [curl args...] -> prints the HTTP code; body in $TMP/out
  local method="$1" path="$2"; shift 2
  curl -sS -X "$method" -o "$TMP/out" -w '%{http_code}' -H @"$TMP/auth" -A "$AGENT_VERSION" \
    --connect-timeout 20 "$@" "$BASE$path" 2>"$TMP/curlerr" || printf '000'
}
detail() { sed -n 's/.*"detail" *: *"\([^"]*\)".*/\1/p' "$TMP/out" | head -1; }
finish() {
  [ "$FINISHED" = 1 ] && return
  FINISHED=1
  api POST /documents/import-laptop/finish >/dev/null
}
on_stop() { finish; printf '\n'; say "$W_ABORTED"; exit 130; }
trap on_stop INT TERM
human() { awk -v n="$1" 'BEGIN { split("B KB MB GB TB", u, " "); i = 1; while (n >= 1024 && i < 5) { n /= 1024; i++ }
  if (i == 1) printf "%d %s", n, u[i]; else printf "%.1f %s", n, u[i] }'; }

# ── 1. the key ──
if [ "$LOOK" = 1 ]; then FINISHED=1; code=200; printf '{"survey":true}' > "$TMP/out"; else
code="$(api GET /documents/import-laptop/check)"; fi
if [ "$code" != 200 ]; then
  if [ "$code" = 000 ]; then sayf "$W_REFUSED" "no answer" "$(head -c 200 "$TMP/curlerr")"
  else sayf "$W_REFUSED" "$code" "$(detail)"; fi
  exit 4
fi
if ! grep -q '"survey" *: *true' "$TMP/out"; then say "$W_NOTSURVEY"; exit 4; fi
[ "$LOOK" = 0 ] && say "$W_CONNECTED"

# ── 2. where to look: the home folder, then the cloud folders it has (label<TAB>folder) ──
: > "$TMP/roots"
addroot() { [ -d "$2" ] && [ ! -L "$2" ] && printf '%s\t%s\n' "$1" "$2" >> "$TMP/roots"; }
addroot "iCloud Drive" "$HOME_DIR/Library/Mobile Documents/com~apple~CloudDocs"
if [ -d "$HOME_DIR/Library/CloudStorage" ]; then
  for p in "$HOME_DIR/Library/CloudStorage"/*; do
    [ -d "$p" ] || continue
    low="$(basename "$p" | tr '[:upper:]' '[:lower:]')"
    case "$low" in
      googledrive*) if [ -d "$p/My Drive" ]; then addroot "Google Drive" "$p/My Drive"; else addroot "Google Drive" "$p"; fi ;;
      dropbox*) addroot "Dropbox" "$p" ;;
      onedrive*) addroot "OneDrive" "$p" ;;
      box*) addroot "Box" "$p" ;;
    esac
  done
fi
for p in "$HOME_DIR"/*; do
  [ -d "$p" ] && [ ! -L "$p" ] || continue
  low="$(basename "$p" | tr '[:upper:]' '[:lower:]')"
  case "$low" in
    "icloud drive"|iclouddrive) addroot "iCloud Drive" "$p" ;;
    "google drive"|"my drive") addroot "Google Drive" "$p" ;;
    dropbox|"dropbox ("*) addroot "Dropbox" "$p" ;;
    onedrive|"onedrive - "*) addroot "OneDrive" "$p" ;;
    box) addroot "Box" "$p" ;;
  esac
done
# a second account of the same cloud gets "(2)"
awk -F '\t' '{ n[$1]++; print (n[$1] == 1 ? $1 : $1 " (" n[$1] ")") "\t" $2 }' "$TMP/roots" > "$TMP/roots2"
# the coding agents' history (label<TAB>folder<TAB>depth): only these two folders under ~/.codex and
# ~/.claude, never the rest (auth.json, config, credentials); no link followed
: > "$TMP/hist"
for h in "${HISTORY_ROOTS[@]}"; do
  label="${h%%|*}"; rest="${h#*|}"; sub="${rest%%|*}"; depth="${rest##*|}"
  top="$HOME_DIR/${sub%%/*}"
  [ -d "$top" ] && [ ! -L "$top" ] && [ -d "$HOME_DIR/$sub" ] && [ ! -L "$HOME_DIR/$sub" ] &&
    printf '%s\t%s\t%s\n' "$label" "$HOME_DIR/$sub" "$depth" >> "$TMP/hist"
done

# ── 3. the walk: find prunes the never-entered folders, stat gives size and date, awk keeps the rules ──
if stat --version >/dev/null 2>&1; then STAT=(stat --printf '%s\t%Y\t%n\n'); else STAT=(stat -f '%z%t%m%t%N'); fi
PRUNE=(-name '.*')
for d in "${SKIP_DIRS[@]}"; do PRUNE+=(-o -iname "$d"); done
for s in "${SKIP_DIR_SUFFIXES[@]}"; do PRUNE+=(-o -iname "*$s"); done
NL='
'
TAB='	'
say "$W_LOOKING"
[ "$(uname -s)" = Darwin ] && say "$W_MACASK"
: > "$TMP/rows"; : > "$TMP/places"; : > "$TMP/skipped"; : > "$TMP/private"
walk() {  # walk <label> <root> [history depth] [how: name pattern] [how: depth]
  local label="$1" root="$2" hist="${3:-}" howpat="${4:-}" howdepth="${5:-0}" cloudprune=() limit=() match=()
  if [ -z "$label" ]; then  # the cloud folders inside the home are walked as their own roots
    while IFS="$TAB" read -r _l cp; do cloudprune+=(-o -path "$cp"); done < "$TMP/roots2"
  fi
  if [ -n "$howpat" ]; then limit=(-maxdepth "$howdepth"); match=(-name "$howpat"); fi
  find "$root" -mindepth 1 ${limit[@]+"${limit[@]}"} \( -type d \( "${PRUNE[@]}" ${cloudprune[@]+"${cloudprune[@]}"} \) -prune \) -o \
    \( -type f ${match[@]+"${match[@]}"} ! -path "*$NL*" ! -path "*$TAB*" ! -path '*\\*' -exec "${STAT[@]}" {} + \) 2>>"$TMP/finderr" |
  BA_ROOT="$root" BA_LABEL="$label" BA_HIST="$hist" BA_HOW="$howpat" BA_HOWDEPTH="$howdepth" awk -F '\t' -v have="$(awk 'END { print NR }' "$TMP/places")" -v rows="$TMP/rows" -v places="$TMP/places" -v skipped="$TMP/skipped" '
    function jq(s) { gsub(/"/, "\\\"", s); return "\"" s "\"" }
    BEGIN { root = ENVIRON["BA_ROOT"]; label = ENVIRON["BA_LABEL"]; sre = ENVIRON["BA_SECRET_RE"]
      readable = ENVIRON["BA_READABLE"]; audio = ENVIRON["BA_AUDIO"]; maxf = ENVIRON["BA_MAX_FILE"] + 0
      maxa = ENVIRON["BA_MAX_AUDIO"] + 0; maxn = ENVIRON["BA_MAX_ENTRIES"] + 0; maxname = ENVIRON["BA_MAX_NAME"] + 0
      hist = ENVIRON["BA_HIST"]; have += 0; media = ENVIRON["BA_MEDIA"]
      how = ENVIRON["BA_HOW"]; howdepth = ENVIRON["BA_HOWDEPTH"]
      hownever = ENVIRON["BA_HOW_NEVER"]; gsub(/ /, "|", hownever) }
    {
      size = $1 + 0; mtime = $2 + 0; path = $0; sub(/^[^\t]*\t[^\t]*\t/, "", path)
      if (substr(path, 1, length(root) + 1) != root "/") next
      rel = substr(path, length(root) + 2)
      base = rel; sub(/.*\//, "", base); low = tolower(base)
      top = (index(rel, "/") ? substr(rel, 1, index(rel, "/") - 1) : "(home)")
      key = (label != "" ? label "/" top : top)
      name = (label != "" ? label "/" rel : rel)
      ext = (index(base, ".") ? tolower(base) : ""); sub(/.*\./, "", ext)
      why = ""
      if (substr(base, 1, 1) == ".") why = "hidden"
      else if (low ~ sre) why = "secret"
      else if (hist != "") {  # a history root: session files only
        if (ext != "@@HISTORY_EXT@@" || (hist + 0 > 0 && split(rel, _parts, "/") > hist + 0)) why = "not a chat"
        else if (size > maxf) why = "over 25 MB"
        else if (size == 0) why = "empty"
        else if (length(name) > maxname) why = "name too long or odd"
      }
      else if (how != "") {  # "How I work": the exact name at the exact depth, small, no secret word
        if (split(rel, _parts, "/") != howdepth + 0) why = "not an instructions file"
        else if (low ~ hownever) why = "secret"
        else if (size == 0) why = "empty"
        else if (size > ENVIRON["BA_HOW_MAX"] + 0) why = "over 256 KB"
        else if (length(name) > maxname) why = "name too long or odd"
      }
      else if (size == 0) why = "empty"
      else if (index(media, " " ext " ") || size > maxf) why = ""   # FIRST-RUN-2: an index card, the file stays
      else if (ext == "" || index(readable, " " ext " ") == 0) why = "not readable by Knowledge"
      if (why == "" && hist == "" && how == "" && (length(name) > maxname || name ~ /^[A-Za-z]:/)) why = "name too long or odd"
      if (why == "not an instructions file") next
      if (why != "") { skip[key ": " why]++; next }
      if (have >= maxn) { skip[key ": over the list limit"]++; next }
      have++
      printf "%s[%s,%d,%d]", (have > 1 ? "," : ""), jq(name), size, mtime >> rows
      printf "%s\t%s\t%d\n", name, path, size >> places
    }
    END { for (k in skip) printf "%s\t%d\n", k, skip[k] >> skipped }'
}
walk "" "$HOME_DIR"
while IFS="$TAB" read -r label root; do
  sayf "$W_ROOT" "$label"
  walk "$label" "$root"
done < "$TMP/roots2"
while IFS="$TAB" read -r label root depth; do
  sayf "$W_ROOT" "$label"
  walk "$label" "$root" "$depth"
done < "$TMP/hist"
# "How I work" (FIRST-RUN-2): each folder only if it and its parent are real folders (no link followed)
: > "$TMP/how"
for h in "${HOW_ROOTS[@]}"; do
  label="${h%%|*}"; rest="${h#*|}"; sub="${rest%%|*}"; rest="${rest#*|}"; pat="${rest%%|*}"; depth="${rest##*|}"
  top="$HOME_DIR/${sub%%/*}"
  [ -d "$top" ] && [ ! -L "$top" ] && [ -d "$HOME_DIR/$sub" ] && [ ! -L "$HOME_DIR/$sub" ] || continue
  walk "$label" "$HOME_DIR/$sub" "" "$pat" "$depth"
  printf '%s\n' "$label" >> "$TMP/how"
done
# the AI tools' folders, sized only (FIRST-RUN-2 detect card): key<TAB>bytes<TAB>files
: > "$TMP/found"
if [ "$(uname -s)" = Darwin ]; then APPS=(${APPS_DARWIN[@]+"${APPS_DARWIN[@]}"}); else APPS=(${APPS_LINUX[@]+"${APPS_LINUX[@]}"}); fi
for a in ${APPS[@]+"${APPS[@]}"}; do
  key="${a%%|*}"; d="$HOME_DIR/${a#*|}"
  [ -d "$d" ] && [ ! -L "$d" ] || continue
  find "$d" -type f -exec "${STAT[@]}" {} + 2>/dev/null | awk -F '\t' -v k="$key" '{ s += $1; n++ } END { printf "%s\t%d\t%d\n", k, s, n }' >> "$TMP/found"
done

# folders the system kept private (macOS privacy, or no permission): named, not looked into
sed -n -e 's/^find: \(.*\): Operation not permitted$/\1/p' -e 's/^find: \(.*\): Permission denied$/\1/p' "$TMP/finderr" |
  sed -e "s/^'\\(.*\\)'\$/\\1/" -e 's/^‘\(.*\)’$/\1/' |
  while IFS= read -r p; do
    rel="${p#"$HOME_DIR"/}"
    [ "$rel" = "$p" ] && rel="$(basename "$p")"
    printf '%s\n' "${rel%%/*}"
  done | sort -u > "$TMP/private"

n_rows="$(awk -F '\t' 'END { print NR }' "$TMP/places")"
total="$(awk -F '\t' '{ s += $3 } END { printf "%d", s }' "$TMP/places")"
sayf "$W_FOUND" "$n_rows" "$(human "${total:-0}")"
clouds="$(cut -f1 "$TMP/roots2" | awk 'NR > 1 { printf ", " } { printf "%s", $0 }')"
if [ -n "$clouds" ]; then sayf "$W_CLOUDS" "$clouds"; else say "$W_NOCLOUDS"; fi
hists="$(cut -f1 "$TMP/hist" | awk 'NR > 1 { printf ", " } { printf "%s", $0 }')"
[ -n "$hists" ] && sayf "$W_HISTORY" "$hists"
apps="$(awk -F '\t' '{ k[$1] += $2 } END { for (x in k) printf "%s%s %s", (n++ ? ", " : ""), x, k[x] }' "$TMP/found")"
[ -n "$apps" ] && sayf "$W_APPS" "$apps"
n_how="$(awk -F '\t' 'index($1, "How I work/") == 1' "$TMP/places" | awk 'END { print NR }')"
[ "$n_how" -gt 0 ] && sayf "$W_HOWFOUND" "$n_how"
n_skip="$(awk -F '\t' '{ s += $2 } END { printf "%d", s }' "$TMP/skipped")"
[ "$n_skip" -gt 0 ] && sayf "$W_NEVER" "$n_skip"
if [ -s "$TMP/private" ]; then
  sayf "$W_PRIVATE" "$(awk 'NR > 1 { printf ", " } { printf "%s", $0 }' "$TMP/private")"
fi

if [ "$LOOK" = 1 ]; then
  awk -F '\t' '{ k = $1; sub(/\/.*/, "", k); n[k]++ } END { for (k in n) printf "  %s: %d\n", k, n[k] }' "$TMP/places" | sort
  say "$W_LOOKONLY"
  exit 0
fi

# ── 4. the list goes to the brain (gzip JSON; names, sizes, dates; no content) ──
jesc() { awk '{ gsub(/"/, "\\\""); printf "\"%s\"", $0 }'; }
{
  printf '{"version":"%s","os":"%s","files":[' "$AGENT_VERSION" "$(uname -s | tr '[:upper:]' '[:lower:]')"
  cat "$TMP/rows"
  printf '],"skipped":{'
  {
    awk -F '\t' '{ k = $1; gsub(/"/, "\\\"", k); printf "%s\"%s\":%d", (NR > 1 ? "," : ""), k, $2 }' "$TMP/skipped"
    [ -s "$TMP/skipped" ] && [ -s "$TMP/private" ] && printf ','
    awk '{ k = $0 ": kept private by the system"; gsub(/"/, "\\\"", k); printf "%s\"%s\":0", (NR > 1 ? "," : ""), k }' "$TMP/private"
  }
  printf '},"roots":['
  { cut -f1 "$TMP/roots2"; cut -f1 "$TMP/hist"; [ -s "$TMP/how" ] && echo "How I work"; } | awk '{ k = $0; gsub(/"/, "\\\"", k); printf "%s\"%s\"", (NR > 1 ? "," : ""), k }'
  printf '],"found":{'
  awk -F '\t' '{ b[$1] += $2; f[$1] += $3 } END { for (k in b) printf "%s\"%s\":[%d,%d]", (n++ ? "," : ""), k, b[k], f[k] }' "$TMP/found"
  printf '}}'
} | gzip -c > "$TMP/inv.gz"
code="$(api POST /documents/import-laptop/check -H 'Content-Type: application/json' -H 'Content-Encoding: gzip' --data-binary @"$TMP/inv.gz")"
if [ "$code" != 200 ]; then sayf "$W_REFUSED" "$code" "$(detail)"; finish; exit 5; fi
g_files="$(sed -n 's/.*"files" *: *\([0-9]*\).*/\1/p' "$TMP/out")"
g_groups="$(sed -n 's/.*"groups" *: *\([0-9]*\).*/\1/p' "$TMP/out")"
printf '\n'
sayf "$W_LISTSENT" "${g_files:-0}" "${g_groups:-0}"
say "$W_CHOOSE"

# ── 5. wait for the choice on the home ──
while :; do
  sleep "$POLL"
  code="$(api GET '/documents/import-laptop/check?form=lines')"
  if [ "$code" = 401 ]; then say "$W_EXPIRED"; FINISHED=1; exit 0; fi
  [ "$code" = 200 ] || continue
  if head -1 "$TMP/out" | grep -q '^state chosen$'; then break; fi
done
tail -n +2 "$TMP/out" > "$TMP/take"

# ── 6. bring exactly what was chosen, and only names this run listed itself ──
awk -F '\t' 'NR == FNR { p[$1] = $2; z[$1] = $3; next } ($2 in p) { print $1 "\t" $2 "\t" p[$2] "\t" z[$2]; next } { miss++ }
  END { printf "%d\n", miss > "/dev/stderr" }' "$TMP/places" "$TMP/take" > "$TMP/send" 2>"$TMP/miss"
# FIRST-RUN-2: the index tier stays here; the brain gets one card each (name, size, date, hash), and the
# courier's own list on this computer gets the same names, so a press on the brain can only ask for these
awk -F '\t' '$1 == "index"' "$TMP/send" > "$TMP/idx"
awk -F '\t' '$1 != "index"' "$TMP/send" > "$TMP/send2"; mv "$TMP/send2" "$TMP/send"
if [ -s "$TMP/idx" ]; then
  if command -v shasum >/dev/null 2>&1; then SHA=(shasum -a 256); else SHA=(sha256sum); fi
  if stat --version >/dev/null 2>&1; then MT=(stat -c %Y); else MT=(stat -f %m); fi
  : > "$TMP/cards"; : > "$TMP/cidx"
  while IFS="$TAB" read -r _k name path size; do
    [ -f "$path" ] && [ ! -L "$path" ] || continue
    mt="$("${MT[@]}" "$path" 2>/dev/null)" || continue
    if [ "$size" -le "$BA_MAX_FILE" ]; then h="$("${SHA[@]}" < "$path" | cut -d' ' -f1)"
    else h="fp1:$({ head -c 65536 "$path"; tail -c 65536 "$path"; printf '%s' "$size"; } | "${SHA[@]}" | cut -d' ' -f1)"; fi
    printf '%s\t%s\t%s\t%s\n' "$name" "$size" "$mt" "$h" >> "$TMP/cards"
    printf '%s\t%s\t%s\t%s\n' "$name" "$path" "$size" "$mt" >> "$TMP/cidx"
  done < "$TMP/idx"
  code="$(api POST /documents/import-laptop/index -H 'Content-Type: text/plain' --data-binary @"$TMP/cards")"
  if [ "$code" = 200 ]; then
    if [ "$(uname -s)" = Darwin ]; then CDIR="$HOME_DIR/Library/Application Support/BrainCourier"
    else CDIR="${XDG_DATA_HOME:-$HOME_DIR/.local/share}/brain-courier"; fi
    CDIR="${BRAIN_COURIER_DIR:-$CDIR}"
    mkdir -p "$CDIR" && chmod 700 "$CDIR"
    [ -f "$CDIR/index.tsv" ] && awk -F '\t' 'NR == FNR { n[$1] = 1; next } !($1 in n)' "$TMP/cidx" "$CDIR/index.tsv" >> "$TMP/cidx"
    cp "$TMP/cidx" "$CDIR/index.tsv.tmp" && chmod 600 "$CDIR/index.tsv.tmp" && mv "$CDIR/index.tsv.tmp" "$CDIR/index.tsv"
    sayf "$W_INDEXED" "$(awk 'END { print NR }' "$TMP/cards")"
  else
    sayf "$W_REFUSED" "$code" "$(detail)"
  fi
fi
n_send="$(awk 'END { print NR }' "$TMP/send")"
n_miss="$(cat "$TMP/miss")"
send_total="$(awk -F '\t' '{ s += $4 } END { printf "%d", s }' "$TMP/send")"
printf '\n'
sayf "$W_CHOSE" "$n_send" "$(human "${send_total:-0}")"
[ "${n_miss:-0}" -gt 0 ] && sayf "$W_IGNORED" "$n_miss"
sent=0; refused=0; STOP=0
send_one() {  # send_one <kind> <name> <path> -> code in $code; waits and sends again while the brain says "wait"
  local kind="$1" name="$2" path="$3" ext keep q try=1 pause="${BRAIN_AGENT_PAUSE:-2}"
  ext="${name##*.}"; ext="$(printf '%s' "$ext" | tr '[:upper:]' '[:lower:]')"
  keep=""
  [ "$kind" = files ] && case "$IMAGES" in *" $ext "*) keep=file ;; esac
  q="${path//\"/\\\"}"
  while :; do
    if [ -f "$path" ] && [ ! -L "$path" ]; then
      code="$(api POST /documents/import-laptop/file --max-time 900 --form-string "path=$name" --form-string "keep=$keep" -F "file=@\"$q\"")"
    else
      code=404; printf '{"detail":"not on this computer any more"}' > "$TMP/out"
    fi
    case "$code" in 503|429|502|504|000) ;; *) return ;; esac
    [ "$try" -ge "$TRIES" ] && return
    sayf "$W_WAITBRAIN" "$pause"
    sleep "$pause"
    try=$((try + 1)); pause=$((pause * 2)); [ "$pause" -gt "$BACKOFF_MAX" ] && pause="$BACKOFF_MAX"
  done
}
reason_of() {  # the brain's reasons (api/import_pace.py refusal_reason)
  case "$1" in 413) echo too_big ;; 415) echo type ;; 503|429|502|504|000) echo busy ;; 404) echo gone ;; *) echo other ;; esac
}
send_list() {  # send_list <file of kind TAB name TAB path TAB size>: refused rows go to $TMP/refused
  local i=0 n kind name path _size mark
  n="$(awk 'END { print NR }' "$1")"
  : > "$TMP/refused"
  while IFS="$TAB" read -r kind name path _size; do
    i=$((i + 1))
    send_one "$kind" "$name" "$path"
    if [ "$code" = 200 ]; then
      sent=$((sent + 1))
      if grep -q '"where"' "$TMP/out"; then mark="$W_KEPT"; else mark="$W_OK"; fi
    else
      refused=$((refused + 1)); mark="$(printf "$W_REFUSEDONE" "$code $(detail)")"
      printf '%s\t%s\t%s\t%s\t%s\n' "$(reason_of "$code")" "$code" "$kind" "$name" "$path" >> "$TMP/refused"
    fi
    printf '[%d/%d] %s  %s\n' "$i" "$n" "$name" "$mark"
    if [ "$code" = 401 ]; then say "$W_STOPPED"; STOP=1; break; fi
  done < "$1"
}
word_reason() { case "$1" in too_big) echo "$W_REASON_too_big" ;; type) echo "$W_REASON_type" ;; busy) echo "$W_REASON_busy" ;; gone) echo "$W_REASON_gone" ;; *) echo "$W_REASON_other" ;; esac; }
send_list "$TMP/send"

# IMPORT-PACE-1: what did not come in, by reason; the list goes to the home; "send these again" (Return
# here, or the button on the home) sends only those that can come (brain busy, other), then the run closes
while [ "$STOP" = 0 ] && [ -s "$TMP/refused" ]; do
  printf '\n'
  sayf "$W_REFUSEDBY" "$(cut -f1 "$TMP/refused" | sort | uniq -c | while read -r n r; do printf '%s %s, ' "$(word_reason "$r")" "$n"; done | sed 's/, $//')"
  awk -F '\t' '{ print $2 "\t" $4 }' "$TMP/refused" > "$TMP/refused.lines"
  api POST /documents/import-laptop/refused -H 'Content-Type: text/plain' --data-binary @"$TMP/refused.lines" >/dev/null
  awk -F '\t' '$1 == "busy" || $1 == "other" { print $3 "\t" $4 "\t" $5 "\t0" }' "$TMP/refused" > "$TMP/again"
  n_again="$(awk 'END { print NR }' "$TMP/again")"
  [ "$n_again" -gt 0 ] || break
  sayf "$W_RETRYASK" "$n_again"
  go=0; tty=0; deadline=$((SECONDS + RETRY_WAIT))
  [ -z "${BRAIN_AGENT_NO_TTY:-}" ] && (exec < /dev/tty) 2>/dev/null && tty=1
  while [ "$SECONDS" -lt "$deadline" ]; do
    if [ "$tty" = 1 ]; then
      if read -r -t "$POLL" _ < /dev/tty; then go=1; break; fi
    else
      sleep "$POLL"
    fi
    code="$(api GET '/documents/import-laptop/check?form=lines')"
    if [ "$code" = 200 ] && head -1 "$TMP/out" | grep -q '^state retry$'; then go=1; break; fi
    [ "$code" = 401 ] && break
  done
  [ "$go" = 1 ] || break
  sayf "$W_RETRYING" "$n_again"
  refused=$((refused - n_again))
  awk -F '\t' '$1 != "busy" && $1 != "other"' "$TMP/refused" > "$TMP/refused.keep"
  send_list "$TMP/again"
  cat "$TMP/refused.keep" >> "$TMP/refused"
  [ -s "$TMP/refused.keep" ] && [ "$(awk -F '\t' '$1 == "busy" || $1 == "other"' "$TMP/refused" | wc -l)" -eq 0 ] && {
    awk -F '\t' '{ print $2 "\t" $4 }' "$TMP/refused" > "$TMP/refused.lines"
    api POST /documents/import-laptop/refused -H 'Content-Type: text/plain' --data-binary @"$TMP/refused.lines" >/dev/null
    break
  }
done

finish
printf '\n'
sayf "$W_DONE" "$sent" "$refused"
}

main "$@"
