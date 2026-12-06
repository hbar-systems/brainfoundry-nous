# gpu-run: rent a GPU for one job

Created 2026-10-12.

A brain box has no GPU and should not have one waiting. When a job needs one (stem separation, rendering, a model), `gpu-run.sh` rents a pod for that job only: it starts the pod, copies the inputs in, runs one command, copies the outputs back, and terminates the pod, also when the command fails. Nothing is kept on the pod. Storage stays with the person whose job it is; the GPU is minutes, not a server.

```
RUNPOD_API_RELAY=you@your-laptop scripts/gpu/gpu-run.sh \
  --in song.wav --out ./stems \
  --setup 'pip install -q demucs' \
  -- 'python -m demucs -n htdemucs --two-stems vocals -o out in/song.wav'
```

Measured on the first run (2026-10-12): a 181 s track separated in 6 s on an RTX 4090, against 20 to 40 minutes on an 8-core ARM brain box.

The provider key never appears in a command or a log. Put it in `RUNPOD_API_KEY` for the run, or keep it on another machine you own and set `RUNPOD_API_RELAY` to it; that machine needs `~/bin/runpod-rest.sh` (a curl wrapper that reads the key from its own file). Defaults: the first available of L4, A4000, A5000, RTX 4000 Ada, 4090 on secure cloud; a 60-minute hard stop (`GPU_MAX_MIN`).

# gpu.sh: an open model for one sitting

Added 2026-10-23.

`gpu-run.sh` is for one job with files in and out. `gpu.sh` keeps a model answering for a sitting, so the brain or a bench can talk to it:

```
scripts/gpu/gpu.sh up private      # rent a GPU, pull the profile's model, open the tunnel
scripts/gpu/gpu.sh status          # what is up, minutes used and left, whether it answers
scripts/gpu/gpu.sh down            # give everything back
```

Four profiles, split by trust rather than by topic (`profiles/*.env`):

| Profile | Port | Brain's spoke | For |
|---|---|---|---|
| `private` | 11500 | yes | the brain's own open model; it may read local-only memory |
| `lab` | 11501 | never | security benches and trials of new models; the brain never sends it memory |
| `seat` | 11502 | never | an open-weights seat (OPEN-SEAT-1, 2026-11-29): gpt-oss-120b on vLLM 0.34.0, H100 80GB secure cloud, for the Local seat's gated lane (`CC_LOCAL_WRITE=1`) |
| `transcribe` | 11503 | never | speech to text for one sitting (2026-12-02): private recordings go in over SSH, transcripts come back, `down`; cap 30 min, kill timer at 40 |

The `seat` profile (2026-11-29) adds two things any profile may use:
- `ENGINE=vllm`: vLLM instead of Ollama, on the pod's loopback, with a random API key per sitting in `~/.local/state/gpu/seat.key`; `up` prints the `CC_LOCAL_*` lines.
- `KILL_MIN`: the kill timer inside the create call. The pod's start command begins with `(sleep KILL_MIN*60; runpodctl remove pod $RUNPOD_POD_ID) &`, so the pod deletes itself even if the box dies; `up` first checks that the pod has runpodctl, its RUNPOD_API_KEY and RUNPOD_POD_ID and gives the pod back if not (2026-12-06: the pod key may delete its pod but not read it, so `runpodctl get pod` always failed); the box arms an `at` job for the same minute; the watchdog stops it at `MAX_MIN`.

`rest.runpod.io` did not resolve from the brain box on 2026-11-29; gpu.sh then talks GraphQL (`rp_gql.py`, the path the GATE-1b and EVALS-DAY-2 pods used). `GPU_API=rest|graphql` forces one.

How it stays private:
- The pod's only public port is SSH. Ollama listens on the pod's localhost.
- The box reaches it through an SSH tunnel that listens on `GPU_BIND`. Set this to an address of yours, such as the box's Tailscale address, in `~/.config/gpu/config`.
- Add `http://<GPU_BIND>:11500` to the brain's `OLLAMA_SPOKE_URL` once. It is a comma list, so it sits next to any spoke you already have, such as a laptop. While the pod is up, local inference goes there. When it is down, the brain falls back to its own Ollama. No restart is needed in either direction.

What it does not claim: a rented GPU is someone else's hardware. Nothing is logged by a model company, nothing is kept after `down`, and the traffic is encrypted end to end. But the host could in principle see the running pod. A machine of your own uses the same spoke setting without a pod.

How it ends:
- Every pod ends at `down`, at a failed `up`, or at the profile's time cap through a watchdog (120 min by default).
- A cap over 240 min needs `GPU_ALLOW_LONG=1`.
- `down` prints the minutes and the approximate cost.
- `--dry-run` shows what `up` would do without renting anything.
