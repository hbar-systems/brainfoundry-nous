#!/usr/bin/env bash
# gpu.sh: start an open-weight model on a rented GPU for one sitting, and give it back (2026-10-23).
#
#   gpu.sh up <profile> [--model TAG] [--served NAME] [--minutes N] [--dry-run]
#   gpu.sh down [<profile>]          # all running profiles when none is named
#   gpu.sh status
#
# A profile (scripts/gpu/profiles/<name>.env) fixes the port, the model, the time cap and
# whether the brain may use it. `private` is the brain's spoke: set OLLAMA_SPOKE_URL to
# http://<GPU_BIND>:11500 once, and the brain uses the pod while it is up and falls back to
# its own Ollama when it is down, with no restart. `lab` is never the brain's spoke.
#
# Nothing listens on the pod's public address but SSH. Ollama binds to the pod's localhost and
# is reached through an SSH tunnel that listens on GPU_BIND on this box (a private address:
# the brain counts a model as local by its address). Nothing is stored on the pod: the
# weights are pulled at start, and the pod is terminated by `down`, by a failed `up`, or by a
# watchdog at the profile's time cap. No pod outlives a sitting unless GPU_ALLOW_LONG=1.
#
# Settings (optional) in ~/.config/gpu/config, sourced as shell:
#   GPU_BIND        address the tunnel listens on (default 127.0.0.1)
#   GPU_KEY_FILE    file holding the RunPod API key (default ~/.config/runpod/api-key)
#   GPU_SSH_KEY     SSH key the pod accepts (default ~/.ssh/id_ed25519)
#   GPU_TYPES       GPU types, preferred first (24 GB cards by default; a profile may set TYPES)
#   GPU_API         rest | graphql (default: rest when rest.runpod.io resolves, else graphql; rp_gql.py)
# The API key is read from its file, passed to curl on stdin, and never printed.
#
# A profile with ENGINE=vllm (the `seat` profile, OPEN-SEAT-1, 2026-11-29) serves an OpenAI-compatible
# endpoint (Responses and Chat) with vLLM instead of Ollama: a random API key per sitting in
# $STATE/<profile>.key (600), the pod's loopback only, the tunnel at GPU_BIND:PORT -> pod 127.0.0.1:8000.
# KILL_MIN in a profile puts a kill timer inside the create call: the pod's start command begins with
# `(sleep KILL_MIN*60; runpodctl remove pod $RUNPOD_POD_ID) &`, so the pod deletes itself even if this box
# dies. The first thing `up` checks on the pod is that runpodctl sees its own pod; if not, the pod is
# deleted at once (2026-12-06: "sees" = key, pod id and runpodctl present; the pod key may not read pods). The box also arms an `at` job for the same minute, and the watchdog stops it at MAX_MIN.
set -Eeuo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONF="${GPU_CONFIG:-$HOME/.config/gpu/config}"
[ -f "$CONF" ] && . "$CONF"
STATE="${GPU_STATE_DIR:-$HOME/.local/state/gpu}"
BIND="${GPU_BIND:-127.0.0.1}"
KEYFILE="${GPU_KEY_FILE:-$HOME/.config/runpod/api-key}"
SSHKEY="${GPU_SSH_KEY:-$HOME/.ssh/id_ed25519}"
TYPES="${GPU_TYPES:-NVIDIA L4,NVIDIA RTX A5000,NVIDIA GeForce RTX 4090,NVIDIA RTX 4000 Ada Generation}"
IMAGE="${GPU_IMAGE:-runpod/base:0.6.3-cuda12.4.1}"
LONGEST=240
DRY=0
mkdir -p "$STATE"; chmod 700 "$STATE"

say() { echo "gpu: $*" >&2; }
die() { say "$*"; exit 1; }

api() {  # api METHOD PATH [BODYFILE]
  if [ "$DRY" = 1 ]; then say "(dry run) $1 https://rest.runpod.io/v1$2"; [ "$1" = POST ] && echo '{"id":"DRYRUN"}'; return 0; fi
  [ -s "$KEYFILE" ] || die "no RunPod API key in $KEYFILE"
  if use_graphql; then python3 "$HERE/rp_gql.py" "$KEYFILE" "$@"; return; fi
  local cfg; cfg=$(printf 'header = "Authorization: Bearer %s"\n' "$(head -1 "$KEYFILE" | tr -d '[:space:]')")
  if [ -n "${3:-}" ]; then
    printf '%s\n' "$cfg" | curl -s -K - -H 'Content-Type: application/json' -X "$1" --data-binary @"$3" "https://rest.runpod.io/v1$2"
  else
    printf '%s\n' "$cfg" | curl -s -K - -X "$1" "https://rest.runpod.io/v1$2"
  fi
}

field() { python3 -c 'import sys,json
try: d=json.load(sys.stdin)
except Exception: d={}
for k in sys.argv[1:]: d = d.get(k, {}) if isinstance(d, dict) else {}
print(d if d not in ({}, None, "") else "-")' "$@"; }

load_profile() {
  local f="$HERE/profiles/$1.env"
  [ -f "$f" ] || die "no profile $1 (have: $(ls "$HERE/profiles" | sed 's/\.env$//' | tr '\n' ' '))"
  PORT=; MODEL=; MAX_MIN=; SPOKE=; DISK_GB=; ENGINE=ollama; KILL_MIN=; SERVED=; VLLM_VERSION=; VLLM_ARGS=
  . "$f"
  [ -n "${PROFILE_TYPES:-}" ] && TYPES="$PROFILE_TYPES"
  [ -n "${PROFILE_IMAGE:-}" ] && IMAGE="$PROFILE_IMAGE"
  return 0
}

use_graphql() {
  case "${GPU_API:-}" in graphql) return 0;; rest) return 1;; esac
  ! getent hosts rest.runpod.io >/dev/null 2>&1
}

st() { echo "$STATE/$1.env"; }

answers() {  # answers <port> <model>: the model is listed at the tunnel.
  if [ "${ENGINE:-ollama}" = vllm ]; then
    local k; k=$(cat "$STATE/${PROFILE:-$p}.key" 2>/dev/null || true)
    printf 'header = "Authorization: Bearer %s"\n' "$k" | curl -s -K - --max-time 3 "http://$BIND:$1/v1/models" | grep -q "\"${SERVED:-$2}\""
    return
  fi
  # Host: localhost because the pod's Ollama listens on its loopback and refuses (403) a Host it
  # does not count as local, such as a tailnet address in GPU_BIND (2026-10-27).
  curl -s --max-time 3 -H 'Host: localhost' "http://$BIND:$1/api/tags" | grep -q "\"$2\""
}

ssh_to() {  # ssh_to <profile> <command...>, from the profile's state
  local s; s=$(st "$1"); shift
  # shellcheck disable=SC1090
  . "$s"
  ssh -i "$SSHKEY" -o BatchMode=yes -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile="$STATE/$PROFILE.known" \
      -o ConnectTimeout=15 -p "$SSHPORT" "root@$HOST" "$@"
}

terminate() {  # terminate <profile>: tunnel, pod, watchdog, state. Safe to call twice.
  local p="$1" s; s=$(st "$p")
  [ -f "$s" ] || return 0
  # shellcheck disable=SC1090
  . "$s"
  [ -n "${TUNNEL:-}" ] && kill "$TUNNEL" 2>/dev/null || true
  [ -n "${ATJOB:-}" ] && atrm "$ATJOB" 2>/dev/null || true
  if [ -n "${POD:-}" ]; then api DELETE "/pods/$POD" >/dev/null 2>&1 || true; fi
  local mins=$(( ($(date +%s) - STARTED) / 60 ))
  local usd; usd=$(python3 -c "print(f'{${COST:-0} * $mins / 60:.2f}')")
  say "$p: pod ${POD:-?} terminated after $mins min, about USD $usd"
  rm -f "$s" "$STATE/$p.known" "$STATE/$p.key"
  if [ -n "${WATCH:-}" ] && [ "$WATCH" != "$$" ]; then kill "$WATCH" 2>/dev/null || true; fi
}

cmd_up() {
  local p="${1:?usage: gpu.sh up <profile>}"; shift
  load_profile "$p"
  while [ $# -gt 0 ]; do
    case "$1" in
      --model) MODEL="$2"; shift 2;;
      --served) SERVED="$2"; shift 2;;   # vLLM: the name the endpoint answers to (MODELS-1)
      --minutes) MAX_MIN="$2"; shift 2;;
      --dry-run) DRY=1; shift;;
      *) die "unknown option $1";;
    esac
  done
  [ -f "$(st "$p")" ] && die "$p is already up (gpu.sh status, or gpu.sh down $p)"
  if [ "$MAX_MIN" -gt "$LONGEST" ] && [ "${GPU_ALLOW_LONG:-0}" != 1 ]; then
    die "$MAX_MIN min is longer than a sitting ($LONGEST); set GPU_ALLOW_LONG=1 to mean it"
  fi
  [ -f "$SSHKEY.pub" ] || die "no SSH public key at $SSHKEY.pub"
  local tmp; tmp=$(mktemp -d); trap 'rm -rf "$tmp"' RETURN
  [ -n "$KILL_MIN" ] && [ "$KILL_MIN" -lt "$MAX_MIN" ] && die "KILL_MIN ($KILL_MIN) must be at least MAX_MIN ($MAX_MIN)"
  python3 - "$SSHKEY.pub" "$TYPES" "$IMAGE" "$DISK_GB" "$p" "${KILL_MIN:-}" > "$tmp/body.json" <<'PY'
import json, sys
pub, types, image, disk, prof, kill = sys.argv[1:7]
body = {"name": f"gpu-{prof}", "imageName": image, "gpuTypeIds": [t.strip() for t in types.split(",")],
  "gpuCount": 1, "cloudType": "SECURE", "containerDiskInGb": int(disk), "ports": ["22/tcp"],
  "supportPublicIp": True, "env": {"PUBLIC_KEY": open(pub).read().strip()}}
if kill:
    # the kill timer is the first thing the pod runs, before sshd and before any model (OPEN-SEAT-1)
    body["dockerStartCmd"] = ["bash", "-c",
        f"(sleep {int(kill) * 60}; runpodctl remove pod $RUNPOD_POD_ID) >/selfkill.log 2>&1 & "
        # the pod's own RUNPOD_API_KEY may delete its pod but gets "Unauthorized" on `runpodctl get pod` (measured
        # 2026-12-06: test pod e0kfovlhg8k48v removed itself 80 s after start), so the check asks what the kill needs
        "(for i in 1 2 3 4 5 6; do runpodctl version >/dev/null 2>&1 && break; sleep 2; done; "
        "[ -n \"${RUNPOD_API_KEY:-}\" ] && [ -n \"${RUNPOD_POD_ID:-}\" ] && runpodctl version >/dev/null 2>&1 "
        "&& echo ok || echo no) >/selfkill.status 2>&1; "
        "exec /start.sh"]
print(json.dumps(body))
PY
  say "$p: renting a GPU ($MODEL, cap $MAX_MIN min)"
  local pod; pod=$(api POST /pods "$tmp/body.json" | field id)
  [ "$pod" != "-" ] || die "pod not created (no GPU of $TYPES free, or the key was refused)"
  if [ "$DRY" = 1 ]; then
    say "(dry run) body: $(python3 -c 'import json,sys;b=json.load(open(sys.argv[1]));b["env"]={k:"..." for k in b["env"]};print(json.dumps(b))' "$tmp/body.json")"
    use_graphql && say "(dry run) through GraphQL (rest.runpod.io unreachable or GPU_API=graphql)"
    say "(dry run) would wait for SSH, check the self-kill, start $ENGINE with $MODEL, tunnel $BIND:$PORT, watch $MAX_MIN min${KILL_MIN:+, pod self-deletes at $KILL_MIN min}"
    return 0
  fi
  local started; started=$(date +%s)
  cat > "$(st "$p")" <<EOF
PROFILE=$p
POD=$pod
STARTED=$started
DEADLINE=$(( started + MAX_MIN * 60 ))
MODEL=$MODEL
ENGINE=$ENGINE
SERVED=$SERVED
PORT=$PORT
SPOKE=$SPOKE
EOF
  chmod 600 "$(st "$p")"
  trap 'say "$p: start failed, giving the pod back"; terminate "$p"' ERR
  if [ -n "$KILL_MIN" ]; then   # the box's own layer for the same minute (the GATE-1b pattern)
    local atj; atj=$(echo "$HERE/gpu.sh down $p" | at now + "$KILL_MIN" minutes 2>&1 | sed -n 's/^job \([0-9]*\) .*/\1/p')
    echo "ATJOB=$atj" >> "$(st "$p")"
    say "$p: at job ${atj:-?} deletes the pod at $KILL_MIN min if all else fails"
  fi

  local host=- sshport=- cost=0 info
  for _ in $(seq 1 72); do
    info=$(api GET "/pods/$pod")
    host=$(printf '%s' "$info" | field publicIp); sshport=$(printf '%s' "$info" | field portMappings 22)
    cost=$(printf '%s' "$info" | field costPerHr)
    [ "$host" != "-" ] && [ "$sshport" != "-" ] && break
    sleep 5
  done
  [ "$host" != "-" ] || { say "$p: the pod never got an address"; false; }
  [ "$cost" = "-" ] && cost=0
  printf 'HOST=%s\nSSHPORT=%s\nCOST=%s\n' "$host" "$sshport" "$cost" >> "$(st "$p")"
  for _ in $(seq 1 36); do ssh_to "$p" true 2>/dev/null && break; sleep 5; done
  say "$p: $(ssh_to "$p" 'nvidia-smi --query-gpu=name,memory.total --format=csv,noheader') at USD $cost/h"

  if [ -n "$KILL_MIN" ]; then
    local sk; sk=$(ssh_to "$p" 'for i in $(seq 1 20); do [ -s /selfkill.status ] && break; sleep 3; done; cat /selfkill.status 2>/dev/null' || true)
    [ "$sk" = ok ] || { say "$p: the pod has no runpodctl, key or pod id (${sk:-no answer}); the self-kill cannot arm"; false; }
    say "$p: self-kill armed on the pod (runpodctl, key and id present on $pod)"
  fi
  local remote=11434
  if [ "$ENGINE" = vllm ]; then
    remote=8000
    head -c 24 /dev/urandom | od -An -tx1 | tr -d ' \n' > "$STATE/$p.key"; chmod 600 "$STATE/$p.key"
    say "$p: installing vLLM ${VLLM_VERSION:-latest} and loading $MODEL as ${SERVED:-$MODEL} (download and load, 10 to 20 min)"
    ssh_to "$p" "pip install -q uv >/tmp/uv.log 2>&1; uv pip install --system -q 'vllm${VLLM_VERSION:+==$VLLM_VERSION}' >/tmp/vllm-install.log 2>&1 || exit 1
      read -r K; VLLM_API_KEY=\$K nohup vllm serve '$MODEL' --served-model-name '${SERVED:-$MODEL}' --host 127.0.0.1 --port 8000 $VLLM_ARGS >/tmp/vllm.log 2>&1 </dev/null &
      for i in \$(seq 1 240); do curl -s -o /dev/null -H \"Authorization: Bearer \$K\" 127.0.0.1:8000/v1/models && break; sleep 5; done" < "$STATE/$p.key"
  else
  say "$p: installing Ollama and pulling $MODEL (a few minutes)"
  ssh_to "$p" "command -v ollama >/dev/null || (curl -fsSL https://ollama.com/install.sh | sh) >/tmp/ollama-install.log 2>&1
    (OLLAMA_HOST=127.0.0.1:11434 nohup ollama serve >/tmp/ollama.log 2>&1 &)
    for i in \$(seq 1 30); do curl -s 127.0.0.1:11434/api/version >/dev/null && break; sleep 2; done
    OLLAMA_HOST=127.0.0.1:11434 ollama pull '$MODEL' >/tmp/ollama-pull.log 2>&1"
  fi

  setsid ssh -i "$SSHKEY" -o BatchMode=yes -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile="$STATE/$p.known" \
      -o ServerAliveInterval=30 -o ServerAliveCountMax=4 -o ExitOnForwardFailure=yes -o GatewayPorts=yes \
      -N -L "$BIND:$PORT:127.0.0.1:$remote" -p "$sshport" "root@$host" </dev/null >"$STATE/$p.tunnel.log" 2>&1 &
  echo "TUNNEL=$!" >> "$(st "$p")"
  setsid "$HERE/gpu.sh" _watch "$p" </dev/null >>"$STATE/$p.watch.log" 2>&1 &
  echo "WATCH=$!" >> "$(st "$p")"
  trap - ERR

  for _ in $(seq 1 15); do answers "$PORT" "$MODEL" && break; sleep 2; done
  if answers "$PORT" "$MODEL"; then
    say "$p: up. $MODEL answers at http://$BIND:$PORT until $(date -d @$(( started + MAX_MIN * 60 )) +%H:%M) (box time)"
  else
    say "$p: the pod runs but $MODEL does not answer through the tunnel yet; see $STATE/$p.tunnel.log, or gpu.sh down $p"
  fi
  [ "$SPOKE" = 1 ] && say "$p: the brain uses it if OLLAMA_SPOKE_URL=http://$BIND:$PORT (its health shows spoke_up)"
  [ "$ENGINE" = vllm ] && say "$p: CC_LOCAL_BASE_URL=http://$BIND:$PORT/v1 CC_LOCAL_MODEL=${SERVED:-$MODEL}, key in $STATE/$p.key"
  return 0
}

cmd_watch() {  # internal: terminate at the deadline, or when the tunnel dies for good
  local p="$1" s; s=$(st "$p")
  while [ -f "$s" ]; do
    # shellcheck disable=SC1090
    . "$s"
    if [ "$(date +%s)" -ge "$DEADLINE" ]; then say "$p: time cap reached"; WATCH=$$ terminate "$p"; exit 0; fi
    sleep 60
  done
}

cmd_down() {
  local any=0 f
  if [ -n "${1:-}" ]; then terminate "$1"; return; fi
  for f in "$STATE"/*.env; do [ -e "$f" ] || continue; any=1; terminate "$(basename "$f" .env)"; done
  [ "$any" = 1 ] || say "nothing is up"
}

cmd_status() {
  local any=0 f now; now=$(date +%s)
  for f in "$STATE"/*.env; do
    [ -e "$f" ] || continue; any=1
    ( . "$f"
      tun=down; [ -n "${TUNNEL:-}" ] && kill -0 "$TUNNEL" 2>/dev/null && tun=up
      ans=no; answers "$PORT" "$MODEL" && ans=yes
      echo "$PROFILE  pod $POD  $MODEL  tunnel $tun  answers $ans  $(( (now - STARTED) / 60 )) min used, $(( (DEADLINE - now) / 60 )) min left  http://$BIND:$PORT" )
  done
  [ "$any" = 1 ] || echo "nothing is up"
}

case "${1:-}" in
  up) shift; cmd_up "$@";;
  down) shift; cmd_down "$@";;
  status) cmd_status;;
  _watch) shift; cmd_watch "$@";;
  *) sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'; exit 2;;
esac
