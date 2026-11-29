#!/usr/bin/env bash
# scripts/live-link-door.sh: the box side of a member's Live link (created 2026-11-29, VISIT-KIT-1).
#
# The member's own Mac opens the link (the ableton-systems plugin's live_bridge/link/join-mac.sh): one outbound ssh
# from the Mac to this box that lands SystemsLive's port as a private unix socket the member's brain reads
# (LIVE_SOCK, live_bridge/live.py). The Mac needs no Tailscale, no Remote Login and no open port; the brain holds
# no key to the Mac. What this door makes on the box, all of it named after the member:
#   user      <m>-live: a system user, no password, shell nologin, its own group; it only ever owns the socket
#   socket    /srv/live-link/<m>/live.sock (folder <m>-live:<m>-brain 2750, socket 0660), so <m>-hands and <m>-cc read it
#   key       /etc/ssh/live-link/<m>.keys (root, 644): one ed25519 key, restrict,port-forwarding,no-pty
#   sshd      /etc/ssh/sshd_config.d/60-live-link-<m>.conf: Match User <m>-live, public key only, AllowTcpForwarding
#             remote with PermitListen none (OpenSSH 9.6 gates unix-socket forwards on it; no TCP listen at all),
#             PermitOpen none, AllowStreamLocalForwarding remote, ForceCommand nologin, no tty, X11, agent, tunnel.
#             Checked with sshd -t and sshd -T for <m>-live and for the admin before the reload; any red: removed again.
#   the line  /home/<m>-hands/out/live-link/join.sh (mode 640, <m>-hands:<m>-brain), built by the plugin's
#             live_bridge/link/build_join.py; it carries the link's private key, so it is served only behind the
#             member's console login. The private key is never kept anywhere else on the box.
# The line the member pastes on her Mac is static and carries no secret (curl asks her console password):
#   curl -fsSL -u <m> -o ~/live-link.sh https://console.<m>.brainfoundry.ai/cc/files/raw/home/<m>-hands/out/live-link/join.sh && bash ~/live-link.sh
#
# Usage, as the box's admin (passwordless sudo), from a brainfoundry-nous checkout:
#   bash scripts/live-link-door.sh <m> --host <box public IP> --plugin <ableton-systems checkout> --dry-run|--apply
#   bash scripts/live-link-door.sh <m> --status        socket there? Live answers through it?
#   bash scripts/live-link-door.sh <m> --close-line    remove join.sh (the Mac keeps its key; the link stays)
#   bash scripts/live-link-door.sh <m> --new-key ...   a new key and line (the old key stops working)
#   bash scripts/live-link-door.sh <m> --undo          everything above removed again (sshd checked and reloaded)
# Options: --console URL (default https://console.<m>.brainfoundry.ai), --port N (ssh port, default 22).
# LIVE_LINK_ROOT=<dir> (tests): every system path is put under <dir>, sudo and systemctl are not called.
set -euo pipefail
usage() { sed -n '2,32p' "$0"; exit 2; }
[ $# -ge 2 ] || usage
M="$1"; shift
MODE=""; HOST=""; PLUGIN=""; CONSOLE=""; PORT=22; NEWKEY=0
while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run|--apply|--undo|--status|--close-line) MODE="${1#--}" ;;
    --new-key) MODE=apply; NEWKEY=1 ;;
    --host) shift; HOST="$1" ;;
    --plugin) shift; PLUGIN="$1" ;;
    --console) shift; CONSOLE="$1" ;;
    --port) shift; PORT="$1" ;;
    *) usage ;;
  esac
  shift
done
[ -n "$MODE" ] || usage
[[ "$M" =~ ^[a-z][a-z0-9-]{1,30}$ ]] || { echo "RED $M: bad member name"; exit 2; }
[[ "$PORT" =~ ^[0-9]{1,5}$ ]] || { echo "RED $M: bad port"; exit 2; }
CONSOLE=${CONSOLE:-https://console.$M.brainfoundry.ai}

R="${LIVE_LINK_ROOT:-}"            # tests only: a fake root, no sudo
if [ -n "$R" ]; then SUDO=""; else SUDO="sudo"; fi
LU="$M-live"; HU="$M-hands"; G="$M-brain"
[ -n "$R" ] && [ -n "${LIVE_LINK_USER:-}" ] && LU=$LIVE_LINK_USER   # rehearsal: an unprivileged sshd logs in only its own user
SOCKDIR="$R/srv/live-link/$M"; SOCK="$SOCKDIR/live.sock"
KEYS="$R/etc/ssh/live-link/$M.keys"
DROP="$R/etc/ssh/sshd_config.d/60-live-link-$M.conf"
HOSTKEY="$R/etc/ssh/ssh_host_ed25519_key.pub"
HUHOME=$( [ -n "$R" ] && echo "$R/home/$HU" || getent passwd "$HU" | cut -d: -f6 )
LINE_FILE="$HUHOME/out/live-link/join.sh"
SOCK_ON_BOX="$R/srv/live-link/$M/live.sock"   # what the Mac asks the box for (R is empty on a real box)

say() { echo "== $*"; }
red() { echo "RED $M: $*"; exit 1; }
run() { if [ "$MODE" = dry-run ]; then echo "   would: $*"; else "$@"; fi; }

the_line() {
  echo "curl -fsSL -u $M -o ~/live-link.sh $CONSOLE/cc/files/raw/home/$HU/out/live-link/join.sh && bash ~/live-link.sh"
}

drop_in() {
  cat <<EOF
# $M's Live link (brainfoundry-nous scripts/live-link-door.sh, VISIT-KIT-1). One key, one socket, nothing else.
Match User $LU
    AuthenticationMethods publickey
    PasswordAuthentication no
    KbdInteractiveAuthentication no
    PubkeyAuthentication yes
    AuthorizedKeysFile /etc/ssh/live-link/$M.keys
    AllowTcpForwarding remote
    PermitListen none
    PermitOpen none
    AllowStreamLocalForwarding remote
    StreamLocalBindMask 0117
    StreamLocalBindUnlink yes
    GatewayPorts no
    PermitTTY no
    X11Forwarding no
    AllowAgentForwarding no
    PermitTunnel no
    ForceCommand /usr/sbin/nologin
EOF
}

sshd_check() {  # the drop-in parses, scopes to $LU only, and leaves the admin's own settings as they were
  [ -n "$R" ] && { echo "   (test root: sshd not checked)"; return 0; }
  $SUDO /usr/sbin/sshd -t || return 1
  local me; me=$(id -un)
  local a; a=$($SUDO /usr/sbin/sshd -T -C "user=$LU,host=link,addr=203.0.113.7" 2>/dev/null)
  for want in "allowtcpforwarding remote" "permitlisten none" "permitopen none" "allowstreamlocalforwarding remote" \
              "forcecommand /usr/sbin/nologin" "permittty no" "authorizedkeysfile /etc/ssh/live-link/$M.keys"; do
    grep -qx "$want" <<<"$a" || { echo "   sshd -T for $LU lacks: $want"; return 1; }
  done
  local b; b=$($SUDO /usr/sbin/sshd -T -C "user=$me,host=link,addr=203.0.113.7" 2>/dev/null)
  grep -qx "forcecommand none" <<<"$b" || { echo "   sshd -T: the admin $me would get a forced command"; return 1; }
  if grep -qiE "^(allowusers|allowgroups) " <<<"$b"; then
    grep -qiE "^(allowusers|allowgroups) .*\b($LU|$LU)\b" <<<"$a" || { echo "   AllowUsers/AllowGroups set on this box: $LU is not in it (add it by hand)"; return 1; }
  fi
}

reload_sshd() { [ -n "$R" ] && return 0; $SUDO systemctl reload ssh 2>/dev/null || $SUDO systemctl reload sshd; }

put_as_hu() {  # stdin into a file in the member's home as the member (root never writes by path into their folders)
  if [ -n "$R" ]; then mkdir -p "$(dirname "$1")"; (umask 027; cat > "$1"); chmod 640 "$1"; return; fi
  sudo -u "$HU" sh -c 'umask 027; mkdir -p "$(dirname "$1")" && cat > "$1.tmp" && chmod 640 "$1.tmp" && mv -f "$1.tmp" "$1"' sh "$1"
}

case "$MODE" in
status)
  if $SUDO test -S "$SOCK"; then
    say "socket $SOCK there (the Mac is linked)"
    S=$( [ -n "$R" ] && curl -s -m 5 --unix-socket "$SOCK" http://live/state || sudo -u "$HU" curl -s -m 5 --unix-socket "$SOCK" http://live/state ) || true
    case "$S" in *'"tempo"'*) say "Live answers: $(printf '%s' "$S" | head -c 100)"; exit 0 ;;
                 *) say "Live does not answer (closed, or SystemsLive not picked)"; exit 6 ;; esac
  fi
  say "no socket: the Mac is not linked now (asleep, off, or the line not run yet)"
  $SUDO test -f "$LINE_FILE" && say "the line is ready: $(the_line)"
  exit 7 ;;
close-line)
  $SUDO rm -f "$LINE_FILE"; say "line removed ($LINE_FILE); the key on the Mac still links"; exit 0 ;;
undo)
  say "undo $M's Live link"
  $SUDO rm -f "$DROP"
  if [ -z "$R" ]; then sshd_check || red "sshd -t is red after removing the drop-in: look at /etc/ssh now"; reload_sshd; fi
  $SUDO rm -f "$KEYS" "$LINE_FILE" "$(dirname "$LINE_FILE")/LINE.txt"
  $SUDO rm -rf "$SOCKDIR"
  if [ -z "$R" ] && id "$LU" >/dev/null 2>&1; then sudo pkill -u "$LU" sshd 2>/dev/null || true; sudo userdel -r "$LU" 2>/dev/null || sudo userdel "$LU"; fi
  say "done: no $LU, no key, no drop-in, no socket, no line"; exit 0 ;;
esac

# dry-run | apply
[ -n "$HOST" ] || red "--host <this box's public IP> is needed (the Mac connects to it)"
[[ "$HOST" =~ ^[A-Za-z0-9.:-]+$ ]] || red "bad --host"
[ -n "$PLUGIN" ] && [ -f "$PLUGIN/live_bridge/link/build_join.py" ] || red "--plugin must be an ableton-systems checkout with live_bridge/link/ (0.17.0 or later)"
if [ -z "$R" ]; then
  id "$HU" >/dev/null 2>&1 || red "no user $HU (add-member.sh first)"
  getent group "$G" >/dev/null || red "no group $G"
  [ -f "$HOSTKEY" ] || red "no $HOSTKEY"
fi
say "$M's Live link on $(hostname) (${MODE}): user $LU, socket $SOCK_ON_BOX, ssh $HOST:$PORT"

say "1 user $LU"
if [ -n "$R" ] || id "$LU" >/dev/null 2>&1; then echo "   there"
else
  run sudo useradd --system --user-group --create-home --home-dir "/var/lib/live-link/$M" --shell /usr/sbin/nologin \
      --comment "$M Live link (scripts/live-link-door.sh)" "$LU"
  run sudo usermod -p '*' "$LU"     # no password, and not '!' locked (a locked account would refuse the key)
fi

say "2 socket folder $SOCKDIR"
run $SUDO mkdir -p "$SOCKDIR"
if [ -z "$R" ]; then run sudo chown "$LU:$G" "$SOCKDIR"; fi
run $SUDO chmod 2750 "$SOCKDIR"

say "3 key"
KT=""
if [ "$MODE" = apply ]; then
  if [ "$NEWKEY" = 1 ] || ! $SUDO test -s "$KEYS"; then
    KT=$(mktemp -d); trap 'rm -rf "$KT"' EXIT; chmod 700 "$KT"
    ssh-keygen -q -t ed25519 -N '' -C "live-link:$M:$(date -u +%F)" -f "$KT/key"
    $SUDO mkdir -p "$(dirname "$KEYS")"
    printf 'restrict,port-forwarding,no-pty %s\n' "$(cat "$KT/key.pub")" | $SUDO tee "$KEYS.tmp" >/dev/null
    $SUDO chmod 644 "$KEYS.tmp"; $SUDO mv -f "$KEYS.tmp" "$KEYS"
    echo "   new key $(ssh-keygen -lf "$KT/key.pub" | awk '{print $2}') in $KEYS"
  else
    echo "   a key is there already: kept (the Mac's copy still links). A new line needs --new-key."
  fi
else
  echo "   would: ssh-keygen ed25519 in a private temp dir; the public half into $KEYS (restrict,port-forwarding,no-pty)"
fi

say "4 sshd drop-in $DROP"
if [ "$MODE" = dry-run ]; then drop_in | sed 's/^/   | /'
else
  OLD=""; $SUDO test -f "$DROP" && OLD=$(mktemp) && $SUDO cat "$DROP" > "$OLD"
  drop_in | $SUDO tee "$DROP" >/dev/null; $SUDO chmod 644 "$DROP"
  if sshd_check; then reload_sshd; echo "   sshd -t green, $LU scoped, admin unchanged; reloaded"
  else
    if [ -n "$OLD" ]; then $SUDO cp "$OLD" "$DROP"; else $SUDO rm -f "$DROP"; fi
    red "sshd check red: the drop-in was taken back, sshd not reloaded"
  fi
fi

say "5 the line's file $LINE_FILE"
if [ "$MODE" = dry-run ]; then echo "   would: build_join.py (SystemsLive, the loop, the key, the pinned host key) -> $LINE_FILE (640)"
elif [ -n "$KT" ]; then
  HK="$HOSTKEY"; [ -f "$HK" ] || red "no host key $HK"
  OUTT="$KT/join.sh"
  python3 "$PLUGIN/live_bridge/link/build_join.py" --member "$M" --box-host "$HOST" --box-port "$PORT" \
      --link-user "$LU" --link-sock "$SOCK_ON_BOX" --console "$CONSOLE" --key "$KT/key" --host-key "$HK" --out "$OUTT" \
      | sed 's/^/   /'
  put_as_hu "$LINE_FILE" < "$OUTT"
  [ -z "$R" ] && sudo chgrp "$G" "$LINE_FILE"
  rm -f "$KT/key" "$OUTT"
  echo "   written; the private key is now only inside it (and, after the paste, on the Mac)"
  # the static line, no secret, for the brain to hand her ("Link my Live" on her start page reads it)
  { echo "$(the_line)"; echo; echo "Paste it in Terminal on your Mac (it asks your console password once), with Live closed."; \
    echo "Then in Live: Settings > Link, Tempo & MIDI > Control Surface: SystemsLive. Then: play my loop in Live."; } \
    | put_as_hu "$(dirname "$LINE_FILE")/LINE.txt"
else
  echo "   kept as it is ($( $SUDO test -f "$LINE_FILE" && echo there || echo 'not there: --new-key makes one'))"
fi

say "the line for $M's Mac (Terminal; it asks her console password once):"
echo "   $(the_line)"
say "brain side: the music tools need LIVE_SOCK=$SOCK_ON_BOX (scripts/member-music-kit.sh $M <plugin> --live-sock $SOCK_ON_BOX), then a bridge restart"
[ "$MODE" = dry-run ] && say "dry run: nothing was changed"
exit 0
