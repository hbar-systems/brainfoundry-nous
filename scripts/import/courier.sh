#!/bin/bash
# Fetch on my computer: the courier (MUSIC-GO-1, 2026-12-21). The one line from your brain's home, once:
#
#   curl -fsSL https://<your brain>/api/bf/laptop/courier.sh | bash -s -- cpr_...
#
# Why: video and music sites refuse servers ("Sign in to confirm you're not a bot"), not your computer.
# So when you press "Fetch on my computer" on your brain's home, this computer downloads the link and
# hands the file to your brain.
#
# What it does:
#  1. Once: it trades the one-time code in the line for its own key (kept in a file only you can read),
#     downloads yt-dlp (the official release from github.com/yt-dlp/yt-dlp, its SHA-256 checked against
#     the release's SHA2-256SUMS) into its own folder, and starts itself at login: a LaunchAgent on a Mac
#     (~/Library/LaunchAgents/ai.brainfoundry.courier.plist), a systemd user service on Linux.
#  2. Every ~20 s it asks your brain over HTTPS: anything to fetch? It only ever calls out; your brain
#     has no way into this computer, no port is opened, no ssh.
#  3. For a link: yt-dlp takes the source's audio as it is (no conversion, no ffmpeg), AAC (m4a) first when the
#     site offers it, because CDJs and rekordbox play AAC but not Opus/WebM (same quality class on YouTube).
#     Only if the source asks for a sign-in or a bot check, it tries once more with your browser's
#     cookies for that site (Chrome, Firefox, Brave, Safari, the ones it finds), and tells your brain which.
#     The file and its facts (codec, bitrate, sample rate, length, title) go to your brain; the copy here
#     is deleted.
#  4. Weekly it fetches a new yt-dlp the same checked way.
# Stop it: disconnect it on your brain's home (it removes itself on its next call), or run
#   bash "<its folder>/courier.sh" uninstall
# Folder: ~/Library/Application Support/BrainCourier (Mac), ~/.local/share/brain-courier (Linux).
# Docs: docs/IMPORT.md, "Fetch on my computer" (brainfoundry-nous).

main() {
set -u
umask 077
VERSION="courier-sh/0.1.0"
MODE="${1:-}"
BASE_IN='@@BASE@@'
MAX_BYTES="${BRAIN_COURIER_MAX_BYTES:-@@MAX_BYTES@@}"
POLL="${BRAIN_COURIER_POLL:-@@POLL@@}"
YTDLP_REL="${BRAIN_COURIER_YTDLP_REL:-https://github.com/yt-dlp/yt-dlp/releases/latest/download}"
LABEL_ID="ai.brainfoundry.courier"
case "$(uname -s)" in
  Darwin) OS=mac; DIR_DEFAULT="$HOME/Library/Application Support/BrainCourier" ;;
  Linux) OS=linux; DIR_DEFAULT="${XDG_DATA_HOME:-$HOME/.local/share}/brain-courier" ;;
  *) OS=other; DIR_DEFAULT="$HOME/.brain-courier" ;;
esac
DIR="${BRAIN_COURIER_DIR:-$DIR_DEFAULT}"
AUTH="$DIR/key"      # one line, 'Authorization: Bearer cou_...', mode 600; curl reads it with -H @file
YTDLP="${BRAIN_COURIER_YTDLP:-$DIR/yt-dlp}"

say() { printf '%s\n' "$*"; }
log() { printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*"; }
base() { if [ -s "$DIR/base" ]; then cat "$DIR/base"; else printf '%s' "$BASE_IN"; fi; }

api() {  # api <method> <path> <out file> [curl args...] -> HTTP code
  local method="$1" path="$2" out="$3"; shift 3
  curl -sS -X "$method" -o "$out" -w '%{http_code}' -H @"$AUTH" -A "$VERSION" \
    --connect-timeout 20 "$@" "$(base)$path" 2>/dev/null || printf '000'
}

sha256_of() {
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | awk '{ print $1 }'
  else shasum -a 256 "$1" | awk '{ print $1 }'; fi
}

ytdlp_asset() {
  case "$OS" in
    mac) echo yt-dlp_macos ;;
    linux) case "$(uname -m)" in aarch64|arm64) echo yt-dlp_linux_aarch64 ;; *) echo yt-dlp_linux ;; esac ;;
    *) echo "" ;;
  esac
}

get_ytdlp() {  # the official release binary, checked against the release's SHA2-256SUMS; the old one stays on failure
  [ -n "${BRAIN_COURIER_YTDLP:-}" ] && return 0
  local asset want got tmp
  asset="$(ytdlp_asset)"
  [ -n "$asset" ] || { say "No yt-dlp release for this system ($(uname -s))."; return 1; }
  tmp="$(mktemp -d "$DIR/dl.XXXXXX")" || return 1
  if curl -fsSL --connect-timeout 20 --max-time 600 -o "$tmp/$asset" "$YTDLP_REL/$asset" &&
     curl -fsSL --connect-timeout 20 --max-time 60 -o "$tmp/sums" "$YTDLP_REL/SHA2-256SUMS"; then
    want="$(awk -v a="$asset" '$2 == a || $2 == "*" a { print $1; exit }' "$tmp/sums")"
    got="$(sha256_of "$tmp/$asset")"
    if [ -n "$want" ] && [ "$want" = "$got" ]; then
      chmod 700 "$tmp/$asset" && mv -f "$tmp/$asset" "$DIR/yt-dlp"
      rm -rf "$tmp"
      log "yt-dlp $asset checked ($got)"
      return 0
    fi
    log "yt-dlp checksum did not match (want ${want:-none}, got $got); kept the old one"
  else
    log "yt-dlp download failed; kept the old one"
  fi
  rm -rf "$tmp"
  return 1
}

browsers() {  # the browsers whose cookies yt-dlp can read here, in the order tried
  local b=()
  if [ "$OS" = mac ]; then
    [ -d "$HOME/Library/Application Support/Google/Chrome" ] && b+=(chrome)
    [ -d "$HOME/Library/Application Support/Firefox" ] && b+=(firefox)
    [ -d "$HOME/Library/Application Support/BraveSoftware/Brave-Browser" ] && b+=(brave)
    { [ -d "$HOME/Library/Containers/com.apple.Safari" ] || [ -d "$HOME/Library/Safari" ]; } && b+=(safari)
  else
    [ -d "$HOME/.config/google-chrome" ] && b+=(chrome)
    [ -d "$HOME/.mozilla/firefox" ] && b+=(firefox)
    [ -d "$HOME/.config/BraveSoftware/Brave-Browser" ] && b+=(brave)
  fi
  printf '%s\n' ${b[@]+"${b[@]}"}
}

ytdlp_run() {  # ytdlp_run <work dir> <url> [extra args...]
  local work="$1" url="$2"; shift 2
  rm -f "$work"/media.* "$work/info.json"
  "$YTDLP" --no-playlist --no-progress --no-warnings --fixup never --no-mtime -f 'bestaudio[ext=m4a]/bestaudio[acodec^=mp4a]/bestaudio/best' \
    --max-filesize "$MAX_BYTES" -o "$work/media.%(ext)s" \
    --print 'after_move:%(.{acodec,vcodec,abr,asr,ext,duration,title,artist,uploader,webpage_url,id,extractor_key,format_id,audio_channels})j' \
    --no-simulate "$@" -- "$url" > "$work/info.json" 2> "$work/err"
}

is_bot_check() { grep -Eqi "sign in to confirm|not a bot|confirm you.?re not a bot|use --cookies|cookies-from-browser|login required|sign in to view" "$1"; }

fetch_one() {  # fetch_one <id> <url>
  local id="$1" url="$2" work file ext tried="" b code title
  work="$(mktemp -d "$DIR/work.XXXXXX")" || return
  log "fetch $id"
  ytdlp_run "$work" "$url"
  if ! ls "$work"/media.* >/dev/null 2>&1 && is_bot_check "$work/err"; then
    for b in $(browsers); do
      tried="${tried:+$tried,}$b"
      log "fetch $id: the source asked for a sign-in; trying $b's cookies"
      ytdlp_run "$work" "$url" --cookies-from-browser "$b"
      if ls "$work"/media.* >/dev/null 2>&1; then tried="$b"; break; fi
    done
  fi
  file="$(ls "$work"/media.* 2>/dev/null | grep -v '\.part$' | head -1)"
  if [ -n "$file" ] && [ -s "$file" ]; then
    ext="${file##*.}"
    title="$(sed -n 's/.*"title": *"\([^"]*\)".*/\1/p' "$work/info.json" | head -1)"
    code="$(api POST /music/courier/c/upload "$work/out" --max-time 1800 --form-string "id=$id" \
      --form-string "name=${title:-track}.$ext" --form-string "cookies=$tried" -F "info=<$work/info.json" -F "file=@$file")"
    log "fetch $id: upload $code"
  else
    [ -n "$tried" ] || tried="none"
    code="$(api POST /music/courier/c/fail "$work/out" --form-string "id=$id" --form-string "tried=$tried" \
      --form-string "error=$(tail -c 600 "$work/err" | tr -d '\000')")"
    log "fetch $id: failed, told the brain ($code)"
  fi
  rm -rf "$work"
}

# FIRST-RUN-2: a file asked back from an index card. Sent only when its name is in $DIR/index.tsv (written
# here by the "Bring in this computer" run the person pasted: name TAB path TAB size TAB mtime) and its size and
# date are unchanged. Any other name is refused here: the brain cannot ask for a file the person did not list.
file_one() {  # file_one <id> <size> <mtime> <name>
  local id="$1" size="$2" mtime="$3" name="$4" row path z m code out
  out="$(mktemp "$DIR/up.XXXXXX")" || return 0
  row="$(awk -F '\t' -v n="$name" '$1 == n { print; exit }' "$DIR/index.tsv" 2>/dev/null)"
  path="$(printf '%s' "$row" | cut -f2)"; z="$(printf '%s' "$row" | cut -f3)"; m="$(printf '%s' "$row" | cut -f4)"
  if [ -z "$row" ] || [ "$z" != "$size" ] || [ "$m" != "$mtime" ]; then
    api POST /music/courier/c/fail "$out" --form-string "id=$id" --form-string "error=not on this computer's own list (index.tsv), or the list does not match the card" >/dev/null
    log "file $id refused: not in index.tsv as listed"; rm -f "$out"; return 0
  fi
  if [ ! -f "$path" ] || [ -L "$path" ]; then
    api POST /music/courier/c/fail "$out" --form-string "id=$id" --form-string "error=not on this computer any more" >/dev/null
    rm -f "$out"; return 0
  fi
  if stat --version >/dev/null 2>&1; then z="$(stat -c %s "$path")"; m="$(stat -c %Y "$path")"; else z="$(stat -f %z "$path")"; m="$(stat -f %m "$path")"; fi
  if [ "$z" != "$size" ] || [ "$m" != "$mtime" ]; then
    api POST /music/courier/c/fail "$out" --form-string "id=$id" --form-string "error=the file changed on this computer since its card was made" >/dev/null
    rm -f "$out"; return 0
  fi
  local q="${path//\"/\\\"}"
  code="$(api POST /music/courier/c/upload "$out" --max-time 7200 --form-string "id=$id" -F "file=@\"$q\"")"
  log "file $id sent ($code)"
  rm -f "$out"
}

once() {  # one poll; returns 9 when the brain says this courier is disconnected
  local out code line id url
  out="$(mktemp "$DIR/poll.XXXXXX")" || return 0
  code="$(api GET "/music/courier/c/next?form=lines&v=$VERSION" "$out")"
  if [ "$code" = 401 ]; then rm -f "$out"; return 9; fi
  if [ "$code" = 200 ]; then
    line="$(head -1 "$out")"
    case "$line" in
      fetch$'\t'*)
        id="$(printf '%s' "$line" | cut -f2)"; url="$(printf '%s' "$line" | cut -f3-)"
        rm -f "$out"
        case "$url" in http://*|https://*) fetch_one "$id" "$url" ;; esac
        return 0 ;;
      file$'\t'*)
        id="$(printf '%s' "$line" | cut -f2)"
        file_one "$id" "$(printf '%s' "$line" | cut -f3)" "$(printf '%s' "$line" | cut -f4)" "$(printf '%s' "$line" | cut -f5-)"
        rm -f "$out"
        return 0 ;;
    esac
  fi
  rm -f "$out"
  return 0
}

service_on() {
  [ -n "${BRAIN_COURIER_NO_SERVICE:-}" ] && return 0
  if [ "$OS" = mac ]; then
    local plist="$HOME/Library/LaunchAgents/$LABEL_ID.plist"
    mkdir -p "$HOME/Library/LaunchAgents"
    cat > "$plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$LABEL_ID</string>
  <key>ProgramArguments</key><array><string>/bin/bash</string><string>$DIR/courier.sh</string><string>run</string></array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>30</integer>
  <key>StandardOutPath</key><string>$DIR/courier.log</string>
  <key>StandardErrorPath</key><string>$DIR/courier.log</string>
</dict></plist>
PLIST
    chmod 644 "$plist"
    launchctl bootout "gui/$(id -u)/$LABEL_ID" >/dev/null 2>&1 || true
    launchctl bootstrap "gui/$(id -u)" "$plist" 2>/dev/null || launchctl load -w "$plist" 2>/dev/null
    return 0
  fi
  if command -v systemctl >/dev/null 2>&1 && systemctl --user show-environment >/dev/null 2>&1; then
    local unit="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/brain-courier.service"
    mkdir -p "$(dirname "$unit")"
    cat > "$unit" <<UNIT
[Unit]
Description=Fetch on my computer: the brain's music courier (dials out only)

[Service]
ExecStart=/bin/bash "$DIR/courier.sh" run
Restart=always
RestartSec=30

[Install]
WantedBy=default.target
UNIT
    systemctl --user daemon-reload && systemctl --user enable --now brain-courier.service >/dev/null 2>&1
    return 0
  fi
  nohup /bin/bash "$DIR/courier.sh" run >> "$DIR/courier.log" 2>&1 &
  say "No service manager here: the courier runs until this computer restarts; run the line again after a restart."
}

service_off() {
  [ -n "${BRAIN_COURIER_NO_SERVICE:-}" ] && return 0
  if [ "$OS" = mac ]; then
    launchctl bootout "gui/$(id -u)/$LABEL_ID" >/dev/null 2>&1 || launchctl unload "$HOME/Library/LaunchAgents/$LABEL_ID.plist" >/dev/null 2>&1
    rm -f "$HOME/Library/LaunchAgents/$LABEL_ID.plist"
  elif command -v systemctl >/dev/null 2>&1; then
    systemctl --user disable brain-courier.service >/dev/null 2>&1
    rm -f "${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/brain-courier.service"
    systemctl --user daemon-reload >/dev/null 2>&1
  fi
}

uninstall() {
  rm -rf "$DIR"
  say "The courier is removed from this computer: its key, yt-dlp and its folder are gone."
  service_off   # last: on a Mac this stops the running loop itself
}

install() {
  local code="$1" b="${2:-$BASE_IN}" out http key cid label
  printf '%s' "$code" | grep -Eq '^cpr_[A-Za-z0-9_-]{32,64}$' || { say "This needs the line from your brain's home (cpr_...). Make a new one there: Fetch on my computer."; exit 2; }
  case "$b" in
    https://*|http://127.0.0.1:*|http://localhost:*) ;;
    *) say "The brain's address must start with https://"; exit 2 ;;
  esac
  for tool in curl awk mktemp; do command -v "$tool" >/dev/null 2>&1 || { say "This computer has no $tool."; exit 3; }; done
  mkdir -p "$DIR" && chmod 700 "$DIR" || exit 3
  printf '%s' "${b%/}" > "$DIR/base"
  printf 'Authorization: Bearer %s\n' "$code" > "$AUTH"; chmod 600 "$AUTH"
  if [ "$OS" = mac ]; then label="$(scutil --get ComputerName 2>/dev/null || hostname)"; else label="$(hostname 2>/dev/null)"; fi
  out="$DIR/hello"
  http="$(api POST /music/courier/c/hello "$out" --form-string "os=$OS" --form-string "label=$label")"
  if [ "$http" != 200 ]; then
    say "Your brain did not take this line ($http): $(sed -n 's/.*"detail" *: *"\([^"]*\)".*/\1/p' "$out" | head -1)"
    rm -rf "$DIR"; exit 4
  fi
  key="$(sed -n 's/^key \(cou_[A-Za-z0-9_-]*\)$/\1/p' "$out")"; cid="$(sed -n 's/^id \([0-9a-f]*\)$/\1/p' "$out")"
  rm -f "$out"
  [ -n "$key" ] || { say "Your brain answered without a key."; rm -rf "$DIR"; exit 4; }
  printf 'Authorization: Bearer %s\n' "$key" > "$AUTH"; chmod 600 "$AUTH"
  say "Connected to your brain (courier $cid)."
  if ! curl -fsSL --connect-timeout 20 -o "$DIR/courier.sh" "$(base)/laptop/courier.sh"; then
    say "Could not fetch the courier from your brain."; exit 5
  fi
  chmod 700 "$DIR/courier.sh"
  say "Getting yt-dlp (the official release, checked)..."
  if [ ! -x "$YTDLP" ] && ! get_ytdlp; then say "yt-dlp could not be fetched or did not match its checksum. Run the line again later."; exit 6; fi
  service_on
  say "Done. This computer now fetches what you ask on your brain's home (Fetch on my computer)."
  say "It checks in every ${POLL} s while the computer is awake. Nothing else runs; you can close this window."
}

run() {
  [ -s "$AUTH" ] || { log "no key; run the line from your brain's home"; exit 2; }
  local strikes=0 rc
  log "courier up ($VERSION, $OS)"
  while :; do
    if [ -z "${BRAIN_COURIER_YTDLP:-}" ] && { [ ! -x "$YTDLP" ] || [ -n "$(find "$YTDLP" -mtime +7 2>/dev/null)" ]; }; then
      get_ytdlp || touch "$YTDLP" 2>/dev/null
    fi
    once; rc=$?
    if [ "$rc" = 9 ]; then
      strikes=$((strikes + 1))
      if [ "$strikes" -ge 3 ]; then log "the brain disconnected this courier; removing it"; uninstall; exit 0; fi
    else
      strikes=0
    fi
    [ -n "${BRAIN_COURIER_ONCE:-}" ] && exit 0
    sleep "$POLL"
  done
}

case "$MODE" in
  cpr_*) install "$MODE" "${2:-}" ;;
  run) run ;;
  once) BRAIN_COURIER_ONCE=1 run ;;
  uninstall) uninstall ;;
  *) say "Run the line from your brain's home (Fetch on my computer): curl -fsSL <brain>/api/bf/laptop/courier.sh | bash -s -- cpr_..."; exit 2 ;;
esac
}

main "$@"
