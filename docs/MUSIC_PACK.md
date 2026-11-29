# The music pack and the Live link

Created: 2026-11-29 (VISIT-KIT-1). Pack: `brain-apps/packs/music.json` 0.1.0.

One command on the member's box gives a member brain the studio: `bash scripts/member-pack.sh <m> music --apply --plugin <ableton-systems checkout, 0.17.0+>` (add `--host <public IP>` when the box has more than one). `--plan` prints the filled steps and needs nothing; `--dry-run` runs each step's own dry run.

The steps (the pack's `host` block, run in order, the first red stops the rest):
1. `scripts/live-link-door.sh <m>`: the box side of the Live link. A user `<m>-live` that only ever owns one socket, `/srv/live-link/<m>/live.sock` (0660, group `<m>-brain`), one ed25519 key in `/etc/ssh/live-link/<m>.keys`, an sshd drop-in scoped to that user (public key only; remote forwarding with `PermitListen none` and `PermitOpen none`, so the key can make the unix socket and nothing else: no TCP listen, no local forward, no command, no tty), checked with `sshd -t` and `sshd -T` for the link user and for the admin before the reload, taken back on any red. Then the line's file `~<m>-hands/out/live-link/join.sh` (640), the plugin's filled `join-mac.sh` with the key inside, served only behind the member's console login. `--status`, `--close-line`, `--new-key`, `--undo`.
2. `scripts/member-music-kit.sh <m> <plugin> --live-sock /srv/live-link/<m>/live.sock`: the music tools for `<m>-hands`, reading Live through the socket (`LIVE_SOCK`); the brain never opens an ssh to the Mac.
3. The bridge restart, so the chat loads the tools.

The member's part, on her own Mac, once: open her console and sign in; paste the line in Terminal (it asks her console password once):

    curl -fsSL -u <m> -o ~/live-link.sh https://console.<m>.brainfoundry.ai/cc/files/raw/home/<m>-hands/out/live-link/join.sh && bash ~/live-link.sh

It installs SystemsLive and a starter loop into Live's User Library, keeps the link up with a launchd agent, opens Live and asks for the one pick (Settings, Link Tempo & MIDI, Control Surface: SystemsLive). Then in her brain: "play my loop in Live". Leave: `bash ~/.brain-live/<m>/join-mac.sh --leave`. Windows: the line does not run; Linux: it stops at step 1.

Rehearsed on a throwaway (fake box root, a private sshd loading this drop-in, a throwaway hands home with the real tools, a stand-in Mac and Live): brain made to the loop playing in Live in 118 s of machine time, 4 human presses. The record: hbar.world ops/2026-11-29_visit-kit-1/.

Not in 0.1.0: the hbar.loops game and the orfeo room (no public repo or shipped copy yet); the pack's rooms on the member's start page are added by the operator's start page builder from the member's packs.
