# Changelog

The single source of truth for the running version is the `VERSION` file
at the repo root. Bump policy is in [`docs/VERSIONING.md`](docs/VERSIONING.md).
Older entries below carry only their date — semver tagging starts at 0.8.2.

## Unreleased

- console: a note as a relationship diagram (MD-DIAGRAM-1, SEQ-1106-ec263a, 2026-11-28; memo 2026-10-11 #16: "md is input, visual is output, inside the console"). The Files pane shows a markdown file three ways: view (the outline), diagram, source. The diagram puts the note in the middle, its headings holding their sub-headings, and hangs off each section the files, memories (`[[name]]`, opened beside the note), web links and terms it names. Terms are bold phrases, IDs like WORKERS-1, and names that recur in two sections, so a dotted line through a shared term joins the sections that use it. Hover lights a node's neighbours. A press opens a card with the section's words, what it is joined to (press a chip to move on) and "open <file>". Drag pans, the wheel zooms, chips hide a kind. Following a file or memory from the diagram stays in the diagram, and `/files?path=<note>&look=diagram` opens a note as its diagram. The layout is deterministic (seeded rings, springs, then a label-overlap pass) and has no library. It uses the console's skin variables (SVG paint in `style`, never in attributes). Logic in `ui/lib/mdgraph.js`, drawing in `ui/components/MdDiagram.js`; tests/test_cc_bridge.py `test_ui_markdown_diagram_graph_and_layout`.

- console: archives open in the Files pane (FILES-ARCHIVE-1 "Unpacker", 2026-11-28; hbar: "No preview for this type" on an arXiv .tar.gz). A .tar, .tar.gz/.tgz, .tar.bz2, .tar.xz or .zip shows what is inside: a count line ("26 files, 10.4 MB"), folders folded, each file with its size; a press opens that file in the same pane the way a file on disk opens (image, pdf, text and .tex, audio, video), with "back to the list". Two read-only bridge routes, stdlib only, nothing extracted to disk: `GET /cc/files/archive?path=` (the listing) and `GET /cc/files/member?path=&name=` (one member streamed with the raw door's headers, ranges and sandbox; absolute names, "..", links and devices refused; 200 MB cap per member; a damaged archive says so in words). .tex/.bib/.sty/.cls read as text. Image rows in a folder show a small lazy thumbnail (1127-b34fb2). Links in answers no longer take a sentence's last mark (a full stop before a curly quote, `<...>` links, `**...**`, run tiles, the tape, the wall): `tidyUrl` in ui/lib/pathlinks.js and `tidy_url` in cc_extras.py, one rule.

- update: the brain updates itself at a quiet moment (AUTO-UPDATE-1 "Tide", 2026-11-27, docs/TIDE.md). One rule (`scripts/cc/cc_tide.py`, `quiet()`): yes only when the owner's switch is on, no HALT, origin/main ahead, no update running or in the last hour, the latest commit not one that failed, no turn answering, no card waiting, no upload coming in, and his last message or press (console, Telegram) and the terminal pane idle for 20 minutes; otherwise the reason in words. Running cc-jobs do not block: they survive a bridge restart (KillMode=process; SEAT-3 ran through the hard restart of 2026-11-23 22:30 and ended rc=0). A root timer (`scripts/tide/brain-tide.sh`, `brain-tide.service`/`.timer`, installer `scripts/tide/install-tide.sh`, installed by hand once) asks the bridge over loopback (uid 0 only) and runs the same `scripts/update_brain.sh` as the checkout's owner, with the same checks and lock; the lines "updating now: ..." and "updated to <sha>, healthy" (or the failure) go to the central thread and Telegram. `/update` shows "updates itself at quiet moments: on/off", the next answer and the last three automatic updates. Off by default; member brains untouched. No sudoers change.

- move-in: your map (ORGANISE-1, 2026-11-26). After the move-in the brain proposes the person's own areas from what it holds (old folder paths, titles, chat records, stored embeddings; one model call names them, none per document): 4 to 9 areas plus an archive, chips with counts on the home, rename, merge, move by pressing, one "Looks right". The yes labels every document (`metadata.area`, filterable on `/documents?area=`, the search's `areas` and the Knowledge page), writes `<name>.world/` where the member has a hands user (`ORGANISE_WORLD_HOST_DIR`), and undo restores the labels. Later documents go to their area on arrival, else `unsorted`. The first-use turn opens with the map, then the one question. Logic in `api/organise.py`; docs/IMPORT.md "Your map"; tests/test_organise.py.

- console: press a line, keep talking (LINE-TALK-1, 2026-11-25). In any answer, one press on a line that starts a point (a list item, a heading, a table row, a paragraph that opens in bold) opens a reply slot right under it, bound to it ("About this: <the line>"), the cursor in it; Enter sends every filled slot with the composer and the margin remarks as one message (the remark block names "the line I pressed"). Holding the line for half a second (mouse or pen) opens the slot and dictates into it until the release; the slot's mic does the same with two presses; dictation never sends by itself. A press elsewhere still underlines the clause, a drag still selects, links and buttons are untouched. Fixed on the way: the clause press threw React's invalid-hook error in Chromium since 2026-10-13 (`new Highlight(range)` reached the page's own Highlight component; now `window.Highlight`). The wall: a press on a system's line or the centre's opens that thread's last answer as a card over the wall (no navigation, nothing sent, Esc closes), with the same line talk inside, sent into that system's standing thread as `About this: "<line>" - <words>`; the live line says plain words from the tool's description ("reading the handoff"; `cc_extras.tool_plain`, never the raw command). A corner switch goes between the wall and the columns of /systems (the orbit's kept set opens as its columns); the choice is kept in the browser (`cc.view`) and each switch is one line in `out/board/views.jsonl` through `POST /cc/view` (operator token) for the observer. `ui/lib/linetalk.js`, `ui/components/LineSlot.js`, `WallRead.js`, `ViewSwitch.js`; tests/test_cc_linetalk.py, tests/browser/test_line_talk.py.

- console: drop a video of any size (VIDEO-DOOR-1, 2026-11-24). Attachments over 50 MB, in the chat composer (drop, paste or attach) and on the Files page (drop anywhere, or its new upload link), go to the box in 8 MB pieces through `POST /cc/upload/big/start|chunk|status|finish` (the operator gate of `/cc/upload`): one progress line "412 of 640 MB", a dropped connection retried with a growing wait and at once when the browser is online again, and the same file dropped later resumes at the offset the box holds (key: name, size and a hash of its first and last MB, so a video picked again from an iPhone's Photos, which gets a new lastModified each time, still resumes). A piece is written only when it arrived whole; an out-of-step offset answers 409 with the right one. Finish hashes the file (sha256 in the answer and in the message) and moves it to in/<date>/<name> (name-1 when taken, never through a link), mode 0664. Cap 4 GB per file (`CC_UPLOAD_MAX_BYTES`); refused with 507 when it would leave under 5 GB free (`CC_UPLOAD_FLOOR_BYTES`). Logic in `scripts/cc/cc_extras.py` (BigUploads) and `ui/lib/bigUpload.js`; tests/test_cc_big_uploads.py.

- console: "Bring your listening", a home card (YT-2, 2026-11-23). On a brain whose bridge has a One key (`ONE_SECRET`, docs/CC.md hands), the quiet home shows a card: connect your own YouTube in One (three steps, https://app.withone.ai/connections), read what is read and why (the disclosure, en/el/ru, served by the bridge), and one press reads the likes (playlist LL) and every playlist and item of each connected YouTube account through `one-read` (GET only; nothing is written to YouTube, no audio is fetched). One record per video, deduplicated across likes and playlists, is kept in the bridge's own folder (`~/.cc-bridge/listening/records.jsonl`, `listening.tsv`); a taste note (styles, artists, tempo where a title states it, when) goes into this brain's memory through permit, upload and approve (layer episodic, else semantic, else thinking; a flagged injection scan stays waiting in Knowledge), so the orfeo music room's "Use my taste" and the reasoner find it. The press is the owner's yes, said on the card before it. Nothing leaves the brain. New `GET /cc/listening`, `POST /cc/listening/read` (operator token). Logic in `scripts/cc/cc_listening.py`, card `ui/components/ListeningCard.js`; tests/test_cc_listening.py (a stand-in One and brain).

- console: the memo tape as its own page, `/tape` (TAPE-2, 2026-11-14). The tape a watcher kept as a raw desk page stopped working when desk pages were sandboxed (2026-11-13); it is now the console's own code: memos, bits, sign-off, the board, and the talk-through record button (a slice uploaded every 10 s through `/cc/upload`, the slice list kept in the tape's inbox for the watcher to stitch and cut). The bridge's `/cc/tape`, `/cc/tape/file`, `/cc/tape/stat` and `/cc/tape/write` (scripts/cc/cc_tape.py) reach only the tape folder (`CC_TAPE_DIR`, default in/memos) and write only the page's own files; they sit behind the page gate like every page route. A brain without a tape (no index.json) shows one quiet line and no tape button. `CC_TAPE_SIGNER` names who a sign-off records (default `owner`). The surfaces pick-list's talk-through and tape buttons open `/tape`.
- console: ways of working on the home (SURFACES-PICK-1, 2026-11-13). The personalize interview gains an eleventh step after the look: which surfaces the home shows (chat, decisions, systems page, talk-through, just thoughts, voice notes from the phone, side pane views, terminal), one sentence each, picked by press at `/layout?step=surfaces` (the reasoner opens it beside the conversation) or in words. Layout key `surfaces` (a list, chat always in; null = every surface, so existing brains change nothing). The home and its header show only the picked ones; the rest keep their address and slash command. The `member` and `org` presets default to chat and talk-through; `owner` to everything. `GET /cc/layout` carries `pages` (decisions, tape) when this brain has them (`CC_PAGE_DECISIONS` or out/decisions/index.html; the tape is `/tape` since TAPE-2). The header's buttons now wrap as a row instead of squeezing the title.

- memory: a token-sized chunker behind `CHUNKER` (2026-11-10). The ingest chunker cut 500-word windows; on markdown that is about 800 to 1,300 bge tokens and bge reads 512, so roughly half of every document was in no vector. `CHUNKER=tokens` splits on headings, paragraphs, sentences, then words, under `CHUNK_MAX_TOKENS` (480) tokens counted by the embedding model's own tokenizer, starts every chunk with its heading path, and repeats up to `CHUNK_OVERLAP_TOKENS` (48) of the previous chunk inside a section. The default stays `words`, so no brain changes its chunks until the owner sets it; stored chunks are untouched either way. `scripts/eval_retrieval.py` measures recall@k of both chunkers against a golden set in memory (no database); tests/golden/README.md. Logic in `api/chunker.py`; tests/test_chunker.py.

- submissions: contributions with review, and a `local` reasoner seat (hbar 2026-10-25). Two changes land together. (1) New public `POST /v1/submissions` (title, kind `human` or `agent`, optional contact, five fields hypothesis, prediction, method, result, critique of at most 4000 characters, the first three required; agents send a federation assertion with `aud` this brain's `BRAIN_ID`, `sub` `contribution.submit`, verified against the issuer's own `/identity` over public https only). Five a hour per IP, every text field injection-scanned, a high-risk one stored `quarantined` and never scored. The brain's own reasoner scores the rest on a fixed rubric out of 10 (falsifiable prediction 0-3, testable method 0-3, honest critique 0-2, relevance to the corpus 0-2) with a two-sentence note and never sees the contact; with no reasoner the status is `awaiting_review`. Owner-gated `GET /v1/submissions?status=` and `POST /v1/submissions/{id}/decide`: approve writes a markdown card to Knowledge through the normal ingest path (tag `submission`, provenance `submission <id>`) and records one `receiver` harmonics event (c the five fields, R the passages the scorer used); reject keeps the row and ingests nothing; every decision is audited. Never money. Logic in `api/submissions.py`; docs/public/contributions.md; tests/test_submissions.py. (2) A `local` reasoner seat pointed at a self-hosted model, built in scripts/cc by a parallel job (see docs/CC.md once it lands).

- settings: answer language, learning language with balance (hbar 2026-10-25). Two per-brain settings in the sidecar (`GET/POST /settings/language`: `answer` = `auto` or a code `en ru de sk es fr it uk` or free text; `learning` = `off`, a code or free text; `balance` 0..100, default 50). `api/language_prefs.prompt_lines` turns them into two lines appended after the persona in `/chat/completions`, `/chat/rag` and the CC bridge's `<persona>` block (read from the api, cached a minute): the answer language fixes the reply; the learning language makes the brain answer in it (the balance says how much) and then give the same answer under a thin rule in the person's own language. The setting wins over a persona that names a language; defaults produce no lines, so untouched brains are unchanged. Settings page, Language block; one line on the Persona page. See docs/handbook/02-daily-use.md, Language; tests/test_language.py.

- harmonics: the radio listen is the first live event (2026-10-25). `POST /v1/radio/subscribe-token` now also posts the token to the station (`/api/radio/subscribe`), reads the station's library for the titles of the first 12 returned tracks (R, joined with " | "), scores the taste note against R with the harmonics module's own `coherence()`, verifies the station's receipt (an ED25519 countersignature over typ RADIO_RECEIPT, brain_id, jti and sequence length) against its published key at `/api/radio/identity`, and appends one `contributor` row through `record_event`; the response gains `event` (`score`, `cos`, `sin`, `standing_after`, `receipt`, `receipt_hash_match`) or `event: null` with `event_reason` when the station could not be reached or the ledger refused, and the token is returned either way. A station without a key, or a receipt that does not verify, is recorded under peer `orfeo.music:unsigned` with no peer signature. `coherence_events` gains `peer_sig` and `peer_payload` (idempotent `ADD COLUMN IF NOT EXISTS` in `init_tables`, so existing brains migrate on start); the score math and the brain's own signed payload are untouched. The owner's browser then opens the same link: the station verifies the token a second time, which its rules allow within the ten-minute ttl. Never money. Logic in `api/radio_taste.py`; tests/test_orfeo_subscribe.py, tests/test_harmonics_peer.py.

- federation: subscribe a radio station with a taste note (2026-10-25). New owner-gated `POST /v1/radio/subscribe-token` (X-API-Key; body `{station}`, default `https://orfeo.music`) searches the brain's own memory (open chunks only, never `local-only`) for what music the owner likes, reduces the hits to a plain-text taste note of at most 600 characters (artists, genres, moods, instruments; "no music memory yet" when there is none) and signs it as a federation assertion (`aud` `orfeo.music`, `sub` `radio.subscribe`, 600 s, extra claims `taste` and `issuer_endpoint`, the latter from `BRAIN_PUBLIC_URL` or the proxy's forwarded host, https only). Returns `{token, url, taste}`; 503 with a plain reason when `BRAIN_PRIVATE_KEY`, `BRAIN_ID` or a public https URL is missing. `scripts/orfeo_subscribe.py` calls it with `BRAIN_API_KEY` and prints the link. The memory stays in the brain; the station verifies the signature against `GET /identity`. Logic in `api/radio_taste.py`. See docs/public/04-federation.md, Subscribing to a radio brain; tests/test_orfeo_subscribe.py.

- cc: first-use flow (2026-10-25). A new brain's first conversation no longer opens with nine questions. When the persona has no profile block and Knowledge holds no documents (`GET /documents/stats`, `unique_documents` = 0; a store that cannot be asked counts as not new), the bridge adds a `<first-use>` block to the thread's first turn and the reasoner follows the new `docs/first-use.md`: ask "What do you want to work on?", ask for one document, propose an organisation (folders, first tasks or agents, what it needs next) and start nothing before the owner says yes. The nine profile questions stay, asked one at a time when the conversation first needs each; `<profile>` blocks already accept partial answers. Otherwise the profile interview behaves as before. See docs/CC.md, Profile; tests/test_cc_profile.py.

- cc: the reasoner's task-write path (2026-10-20). `cc-job task add "<text>" [--due <ISO>]` and `cc-job task list` reach the brain's task list through the bridge (`POST /tasks/add`, `GET /tasks`, ask token; the bridge holds the key). Tasks carry an optional `source` ("the brain (<thread>)"), shown on the Tasks page; tasks without `created` now get a UTC stamp. Text capped at 500 characters, due must be ISO 8601, 20 an hour. See docs/CC.md, Tasks from the reasoner; tests/test_cc_tasks.py.

- multi-instance: the System page on a shared box (2026-10-19). A member's System page and the chat footer's box-health line read the whole host: the box's memory, load and disk, and every member's containers, listening ports and failed services. Now a brain that shares its box (a member from `BRAIN_MEMBER`, written by `scripts/member_env.py` and passed with `COMPOSE_PROJECT_NAME` by compose; the first brain from the member compose projects docker shows and `/srv/brains/count`) reports two groups, `this_brain` (its own project's containers, RAM from docker stats, volumes from docker system df, with fallbacks labelled by source, its share of the box) and `box` (memory, load, disk, the number of brains, no names). Warnings use this brain's own usage (50/75% of the box) and the box only when the box is short (disk, memory available); box load is never a warning. A member sees only its own containers and units; the box's tailnet, connections, ports and failed services are hidden from it; the first brain keeps the full admin view. `add-member.sh` now closes `members.tsv` to the admin's group (640) and writes the member count to `/srv/brains/count` (644). A brain alone on its box: output unchanged. See docs/MULTI_INSTANCE.md, docs/CC.md; tests/test_system_status.py, tests/test_multi_instance.py.

- multi-instance: several members' brains on one box (2026-10-19). A box that already runs a brain takes more members, each a whole stack of their own (own compose project `brain-<m>`, own Postgres volume, own `.env` and keys, own network) and their own users `<m>-cc` and `<m>-hands` (no sudo, not in docker, homes 700). New `scripts/add-member.sh <handle> <n> --dry-run|--apply` makes the checkout `/srv/brains/<m>`, the users, the `.env` (fresh secrets into the file only, `scripts/member_env.py`), the stack, the member's bridge and terminal units, and prints the Caddy site block; it refuses a used handle or block and an occupied port. Port block n: 8100+10n api, +1 ui, +2 nodeos, +3 postgres, +4 public chat, +7 terminal, +8 bridge (`scripts/cc/member.sh`, `scripts/cc/cc_member.py`). The compose host ports come from `BRAIN_*_PORT` and the project from `COMPOSE_PROJECT_NAME`; `install.sh`, `split-hands.sh` and the bridge take `CC_MEMBER`/`CC_MEMBER_N` (units `cc-bridge-<m>`, `claude-tab-<m>`; four exact root verbs; the door runs as `<m>-cc`); `update_brain.sh` and `revert_brain.sh` take the checkout path and update only its own project (umask 027 for a member). One shared Ollama joins each member's network. Unset, every name and port is today's (sandbox runs of `install.sh` and `split-hands.sh` write byte-identical units). The Update tab's docker socket stays opt-in (`--update-tab`): it is root on the shared box. The cut-over RAM test on a real box is still to run. See docs/MULTI_INSTANCE.md; tests/test_multi_instance.py.

- security: a job's reasoner keeps the turn's permission shape (2026-10-19, found 2026-10-18). `cc-job run -- 'claude -p ...'` started a reasoner without the bridge's permission hook and with any `--permission-mode`, so a job could run looser than the owner's posture and without the sudo ask rules. The bridge now passes every job command through `cc_guard.check_job` (new scripts/cc/cc_guard.py, which also builds the turn's hook settings for both): each claude invocation (also after env assignments, wrappers and inside `sh -c`) gets the turn's `--settings`; `--dangerously-skip-permissions` and `bypassPermissions` are always refused, `auto`/`acceptEdits`/`--allowedTools` unless the posture is auto; a standing agent's own settings file is kept when it still carries the hook and the sudo ask rules. Scripts that call claude are not seen yet. See docs/CC.md, Security shape; tests/test_cc_guard.py, tests/test_cc_box.py, tests/test_cc_extras.py.

- cc: the second light (2026-10-18). A thread that shows "idle" may still have jobs running that its turn started. The threads list and the open thread's header now show a small ring with the count of that thread's jobs still running (off when none); the tooltip names them with their ids, a click opens the board. The bridge adds `jobs_running` per thread to `GET /cc/threads` and `GET /cc/state` (no new poll), from `Jobs.running_by_thread()`, which skips jobs of no known thread and records whose process is gone. See docs/CC.md; tests/test_cc_extras.py.

- cc: profile interview (2026-10-18). The brain asks its owner nine fixed questions about how it should talk to them (`docs/profile-interview.md`, `QUESTIONS` in `scripts/cc/cc_profile.py`), on request or offered once on a first-use thread when the persona has no profile block. The `<profile>` block becomes a PROPOSAL (`~/.cc-bridge/profile.json`); at `/profile` the owner sees the "How to talk to me" section and presses apply, which writes it into the persona through the api's `PUT /persona` as a managed block between markers, replacing a previous block and never touching text outside it. Refused on broken markers or an unnamed brain. Free text is stripped of tags, markdown and newlines and capped. The persona cut always keeps the block. The posture is only recommended, never changed. See docs/CC.md, Profile; tests/test_cc_profile.py.

- security: the app lane (2026-10-16). An installed brain app ran in an iframe with `allow-same-origin` on the console's origin, and the `/api/bf` proxy adds the owner key to every request, so app code could read local-only memory, chat history and settings, call admin routes, mint permits and read the raw key from `/api/cli-info`. Now the iframe drops `allow-same-origin` and every app file carries `Content-Security-Policy: sandbox allow-scripts allow-downloads` (opaque origin, framed or opened directly); the proxy, `/api/permit`, `/api/cli-info`, `/api/proposal-decide` and the CC bridge refuse requests from app frames and other sites (403 `app_frame_refused`); app files and app backends go upstream without the owner key; the terminal runs ttyd with `--check-origin` (on the next `scripts/cc/install.sh`). The bridge moved to `ui/lib/appBridge.js`, answers only the app's own frame, and keeps each app's `localStorage` (a shim injected into app HTML; the default-shelf apps' old keys are copied once). The nine apps installed on hbar were loaded in headless Chromium behind basic auth: no errors, storage kept, workers run. THREAT_MODEL.md section 4b; brain-apps/README.md "The sandbox"; tests/test_app_lane.py.

- fix: a finished job's card stays in its own conversation (2026-10-11). Every open conversation polled `/cc/jobs?take=1` and the bridge handed each finished job to whichever page asked first, so cards for the music thread's jobs ("JOB FINISHED") appeared in another thread's chat. Now the bridge sets `CC_RUN_ID` and `CC_THREAD_ID` in the reasoner's environment for each turn, cc-job sends them, the job record carries `thread` (or `unknown`) and `run` (a job started in a conversation's first turn is matched through its run when the thread id exists), the page asks for its own thread's jobs (`GET /cc/jobs?take=1&thread=`), and other conversations' finished jobs show once as one small line under the conversation (open, dismiss; `POST /cc/jobs/seen`), never as a card. The board still lists every job, now with its conversation. Logic in `ui/lib/jobs.js`, tested under node; registry and env tests in tests/test_cc_extras.py and tests/test_cc_bridge.py. Permission cards and subagent hand-backs already travelled by run and were not affected.

- system: the images line now separates "unused" (docker's reclaimable: tagged images,
  stopped containers, volumes, build cache, shown by type) from "dangling" (what
  "reclaim now" and the update actually remove); the link appears only when dangling
  images exist. The tile said 1.79 GB, the button reclaimed 0B (2026-10-11).

- cc: the link is right there (2026-10-11). The reasoner's surface prompt now requires that any sentence telling the person to open, press, visit, upload to or look at something carries the exact address (bare https URL, full box path, or a `<pane>` route), and says plainly when no address exists yet. Asked by hbar after being told to "open the app and press Part 5" with no link.

- cc: layout file (2026-10-09). The owner's arrangement of the console is a small closed JSON file on the box (`~/.cc-bridge/layout.json`, outside every tracked file, so Update never conflicts): blocks shown, pane side and width, column, colour preset and a few hex variables, a font by name, size, weight, default view, voice. Read and written by the bridge (`/cc/layout...`, no permit: the owner's own settings), applied by the console on load, saved from the console (`save layout`) or at `/layout`. A fixed ten-question interview (`docs/personalize-interview.md`) turns answers into a layout PROPOSAL the owner applies with a click; the layout exports as a brain-app-style pack and arrives on another brain as a proposal. See docs/CC.md, Layout.

- cc: gallery (2026-10-09). `/gallery` shows the conversations as a deck: the active one in front at full size, the previous and next blurred and dimmed behind it, offset to the sides. Left/right or [ ] switch, scrolling over the sides or the title strip switches, a click on a blurred neighbour brings it forward, Esc leaves; transitions 200 ms, none under prefers-reduced-motion. Each card is the CC page in a frame (as in side by side), so every card is live (state dot, queued messages, permission cards) and only the front one takes the pointer and keyboard; at most 5 are mounted. Order: the thread list's own (pinned, then most recent), kept stable while open. Button "gallery" next to "side by side". Logic in `ui/lib/gallery.js`, tested under node.

- cc: side by side (2026-10-06). `/panes` tiles one to four conversations like terminal windows; each pane is the CC page in an iframe (`/cc?pane=1&thread=<id|new>`), so it keeps streaming, cards, voice and files. A pane holds its own thread and never moves the box's current thread; the layout is kept in the browser (`cc.panes`); a pane's border lights while it answers; on a narrow screen one pane shows with numbered chips. The CC header gains "side by side"; cards notify once from `/panes`, not per pane. The box still answers `CC_MAX_RUNS` (3) at once.

- fix: side by side showed {"error": "not_found"} in every pane: the iframes loaded /cc, which Caddy routes to the bridge. The CC page is also served at /talk; panes, "alone" and "one conversation" use it (2026-10-06).
- cc: stop and interrupt (2026-10-06). `POST /cc/stop` (by `thread` or `run`) ends a turn mid-way: the reasoner process is terminated through sudo (the bridge may signal it; sudo relays), the reply keeps what was said so far plus "(stopped by you)", and the thread resumes from the reasoner's own session, so every finished step stands. The page: "stop" while it answers, Esc, and `/stop`; "send now" (or Cmd/Ctrl+Enter) queues the message and stops the turn, so it goes in the moment the turn ends. Telegram: `/stop`. Not a message injected into a running turn; that waits for the Agent SDK bridge.

## 0.13.0 — 2026-09-30 — the brain replaces the laptop: hands, spokes, voice, phone, several conversations

The largest release: everything from 2026-09-16 to 2026-09-30 in the CC console and its bridge. Rolled to hbar continuously through the Update tab; tagged once the two-user split had run a clean day.

- cc: the two-user split (2026-09-28, live on hbar 2026-09-29). The bridge keeps its state, keys and tokens in its own user; the reasoner and its jobs run as `hands` through sudo with a sanitized environment; every page route needs an operator token that Caddy adds. `scripts/cc/split-hands.sh` migrates a box once and verifies five checks (state closed, .env closed, the bridge reads the hands' world, a decision without the token is refused, the hands can run the permission hook). Found on the first real run and folded in: the brain's .env left root-owned and world-readable by the Update helper (now 600), the reasoner's `~/.claude.json` following to the hands, sign-in status and login as the hands, the hook run with the system Python (the bridge's venv is closed to the hands; every card was refused until then).
- cc: several conversations at once (2026-09-28). A run registry replaces the single global turn: each thread answers on its own up to `CC_MAX_RUNS` (3); `/cc/chat` names its thread or starts a new one; `GET /cc/live?thread=` replays and follows a turn in flight from another tab, the phone, or a switch back; the permission hook names the reasoner's session so a card lands in its own conversation; the threads list marks "answering" and "waits for you". The one-message queue on the shown thread stays; a message is never injected into a running turn. Fixed on the way: a queued message below the live bubble swallowed the reply.
- cc: Telegram to the hands lane (2026-09-29). The bridge's own bot, long-polled (`CC_TELEGRAM_TOKEN`), no webhook, no public route: the first chat that writes is the owner; a message is a turn on the Telegram thread (`/new`, `/status`, `/model`, `/posture`); voice notes transcribed; photos and files land in in/; cards arrive with Allow and Refuse buttons (`CC_TELEGRAM_APPROVE=0` keeps the yes in the console); replies in pieces. Since 2026-09-30 the token is typed on the Integrations page (`POST /cc/telegram/token`, `/cc/telegram/disconnect`, `GET /cc/telegram/status`); the older read-only api lane shows only where no bridge answers. `scripts/cc/set-env.sh` puts a secret into the bridge env from the operator's account.
- cc: press, do not drag (2026-10-09). Click a word to underline its clause; click again or wider/narrower to step phrase, sentence, paragraph; Esc clears. One "note" action (just note it / send now) replaces remark and ask. ui/lib/spanpick.js.
- cc: remarks in the margin, copy, ask, export (2026-09-28 to 09-29). Select words in an answer: remark (a note beside the message, kept per thread, sent with the next message as a structured block), copy, ask. Copy on every code block and every answer; export of a thread as markdown; "n memories used" under an answer.
- cc: Files edit and save (2026-09-28). Text files inside the world, out and in are edited in place through the bridge (`POST /cc/files/write`); .env, .git, secrets and the brain repo refused; a copy changed on disk is a conflict with reload.
- cc: the shape of threads (2026-09-30): rename, pin, archive; groups pinned, today, yesterday, dates; the current title under the header. A font for the conversation from the old Chat tab's six. The width chosen from the footer (narrow, wide, full).
- cc: what is happening, visibly. A state line above the composer ("answering for 4 min 12 s · 16 steps · last: ...", or "idle · last answer 305 s") and a dot in the tab title; a microphone meter and timer while listening or recording; a spoken "Thinking." when voice is on and no words have come after three seconds; a keepalive byte every 12 s of silence so proxies keep the stream open during long tool runs, and the page re-follows a broken stream through `/cc/live`; the watchdog tolerates silence while a tool runs (`CC_TOOL_TIMEOUT`, 30 min).
- cc: cards. Every card offers "don't ask again": a plain command by its first word, a compound command exactly as typed, a tool by its name; WebFetch and WebSearch never (the web is the one channel that leaves the box); dangerous words never. The Agent tool is pre-approved, so the reasoner fans out subagents inside a turn without a card; their own actions still pass the hook.
- cc: cost and usage (2026-09-29). Tokens and cost per turn in the audit; `GET /cc/usage` totals for today, 7 days, this month, all time, the top conversations and the doors; a section on the System tab and a line under details.
- cc: the reasoner spoke and the embedding spoke (2026-09-23): `OLLAMA_SPOKE_URL` and `EMBED_SPOKE_*` point the box at a machine on the tailnet with fallback to its own models; agreement measured at cosine 1.0000. The System tab (`GET /admin/system`, `POST /admin/prune-images`) shows disk, memory, load, containers, backups, the database and the spokes. Auto-update at a chosen hour (`/settings/auto-update`). Knowledge: server-side Approve all with a queue; chunk-level memory updates (only changed chunks re-embedded).
- cc: the world in the laptop's shape (2026-09-24): `CC_WORLD_DIR == CC_WORK_DIR` runs the reasoner inside the operator's world checkout with its CLAUDE.md, skills and hooks; "file this" moves an artifact from the desk into the world and commits; the bridge's prompt carries the filing rules.


- fix(cc): when the One CLI is configured on the box (ONE_SECRET in the bridge env
  file, `.onerc` with ONE_PERMISSIONS=read in the brain dir), the bridge's system
  prompt tells the reasoner to use it for calendar, mail and connected apps, read
  actions only, and never the Claude.ai connectors. First attempt on hbar
  2026-09-16 failed only because this paragraph was missing. `/cc/health` reports
  `"hands": "one"`. `.onerc` is gitignored. Operator setup: hbar.world
  ops/2026-09-14_claude-code-tab-experiment.md (2026-09-16 section).
- fix(cc): the bridge runs the reasoner with `--mcp-config` (empty) and
  `--strict-mcp-config`, so the account's Claude.ai connectors (Gmail, Calendar,
  Drive) do not appear unauthorized in the tool list and get reported instead of
  One being used. Second attempt on hbar 2026-09-16 failed on exactly that.
- feat(cc): writes through the permit gate. The reasoner never executes a
  write; it proposes one as a `<proposal>` block only when the person asked for
  it in that message. The bridge turns it into a permitd permit (signed,
  single-use, bound to the exact arguments, time-boxed, egress-guarded) and the
  CC page shows a card with the one-line summary and Send / Cancel. Approval
  runs that one action through One from a separate write-enabled directory;
  the reasoner's directory stays read-only. Endpoints `/cc/permits`,
  `/cc/permits/approve`, `/cc/permits/deny`; `/cc/health` gains `writes` and
  `gate`. Audit: `~/.cc-bridge/permitd-audit.jsonl`, hash-chained. install.sh
  creates `~/.cc-bridge/venv` with permitd and runs the bridge from it.
- fix(cc): the system prompt no longer contradicts itself about writes. The first
  gate deploy (2026-09-17) still said "you cannot change anything" and "only read
  actions are permitted", so the reasoner refused to propose and told the person to
  add the event by hand. Now: reads run directly, writes are possible through a
  proposal, a write is never called impossible, and the "cannot change anything
  else" rule closes the prompt after both paragraphs.
- fix(cc): a thread begun under older instructions is not resumed once the
  instructions or the tool list change; the bridge stores a hash of both with the
  thread and starts a fresh one on mismatch. After an Update the page looks empty
  but the old conversation used to continue underneath, carrying stale refusals.
- fix(cc): "new thread" is now carried on the next chat request itself
  (`{"new": true}`) as well as by `/cc/new`; on hbar the separate call was lost
  and the old conversation continued under an empty screen. Both paths are logged.
- fix(cc): looking and doing are separated. A read-only `.onerc` in the reasoner's
  directory hid write actions from `one actions search`, so no write could ever be
  looked up or proposed (hbar 2026-09-17). Now the reasoner's directory carries no
  One restriction; its Bash permission is narrowed to list, search, knowledge,
  platforms and `one-read` (a wrapper that executes from a GET-only directory);
  it has no general execute. install.sh sets this up when ONE_SECRET is present,
  manages `CC_TOOLS`, and removes the old one-line `.onerc`. The bridge passes
  allowed tools as separate arguments, since entries now contain spaces.
- memory: chunk-level updates. Ingesting a name memory already holds keeps the rows whose
  text is unchanged (fresh created_at, metadata reused=true), embeds only the new chunks,
  deletes the rows whose text disappeared; the done event reports chunks_reused and
  chunks_retired. api/chunk_diff.py, tests/test_chunk_diff.py. A document that changes
  daily now costs its changed paragraphs, not the whole file.
- cc: a waiting card shows in the footer within 20 s ("a card waits for you", health
  carries cards_waiting and turn_running) and the browser notifies once per card.
- cc: two users. CC_HANDS_USER runs the reasoner and its jobs as a separate user through
  sudo with a sanitized environment (no bridge keys); CC_OPERATOR_TOKEN, added by Caddy to
  requests that passed the owner's login, is required on every page route (the hook and
  cc-job keep the ask token); health reports hands_user and operator_token.
  scripts/cc/split-hands.sh migrates a box once and verifies. Single-user mode unchanged
  when unset. Closes the gap: the hands could read the gate's secret and approve their
  own cards.
- cc: talking to the brain (2026-09-27). A "talk" button beside "attach" and `/talk`: browser
  speech recognition (Chrome, Safari on iOS) fills the composer live, a 1.5 s pause after the
  final result or a second press ends it. Hands-free (footer link, `/talk free on|off`,
  remembered as cc.handsfree): a final result sends by itself and listening restarts once the
  answer has finished speaking; never while the brain speaks. Browsers without recognition
  (Firefox) record a clip with MediaRecorder and `POST /cc/transcribe` (multipart, max 10 MB,
  409 without ELEVENLABS_API_KEY) sends it to ElevenLabs speech-to-text (scribe_v1) and answers
  `{"text"}`; urllib only. The composer wraps at phone width. docs/CC.md "Talking to the brain";
  tests for the multipart encoder and parser.
- cc: one mind on two screens. With the world in the laptop's shape the reasoner runs with the
  world as its working directory (its CLAUDE.md, skills, hooks) and is told about the shared
  memory directory mind/claude (index MEMORY.md); the brain runtime stays attached.
- cc: voice speed 1.2 by default; the reasoner is told to read in one combined command per
  question and to give the one-line answer from memory first (state questions took 30 to 60 s
  of serial reads).
- cc footer: one line by default (voice, warnings, approvals, files); thread, tools, memory,
  hands, posture and the account behind "details". api: `POST /documents/approve-all` takes
  an optional list of proposal ids, for the reconciler's self-approval rule.
- knowledge: the pending list is no longer wiped on load by the record of a finished batch
  (ten real proposals were hidden). cc: the tool list in the footer is a small scroll box.
- cc layout: the conversation is its own scroll area; the composer and footer stay at the
  bottom of the screen; a new answer is shown from its top and the view does not chase a
  streaming answer downwards.
- cc voice: speaks while the answer streams (each finished paragraph goes to speech at once,
  played in order), speed 1.1 by default (CC_VOICE_SPEED). system: "reclaim now" removes
  images no container uses (`POST /admin/prune-images`).
- cc judged: thresholds 0.80 safe, 0.60 on request (were 0.90, 0.70) after the first three
  real judgments: read-only commands were asking.
- update: the helper prunes dangling images 20 s after recreating the api (the in-script
  prune ran while the old image was still in use). cc filing: binaries go to the media ship
  by rsync when systems/hbar.media/SPOKE.md exists in the world.
- knowledge: Approve all runs on the server (`POST /documents/approve-all`, status at
  `/documents/approve-all/status`): the api decides and ingests one after another in its
  own thread; the page polls and can be left. update: the tab says when the api is still
  restarting on the new image and refreshes by itself. health: spoke fields kept.
- cc: filing. "file this" on anything under out/ or in/ in the Files pane, and `/file <path>
  [where]` in the chat: the reasoner moves the artifact into the world where it belongs and
  commits (never pushes); text committed at its place, binaries to the media archive with a
  committed note. Rules in the system prompt when the world has the laptop's shape.
- knowledge: "Approve all & ingest" over the pending proposals, one after another with a
  running count; decisions keyed by proposal id. cc: `/voice <name>` and `/voice on <name>`
  choose a voice; `/voice list` shows clickable names. system: header spacing.
- cc install: CC_TOOLS written double-quoted in the bridge env (parentheses in the value
  made the file unsourceable by scripts; systemd strips the quotes). Guide: the one
  hbar-specific example phrase made general.
- system: the technical surface. A System tab (`GET /admin/system`: disk, memory, load,
  uptime, containers, images and reclaimable space, backups, last update, memory store;
  `GET /cc/system` from the bridge: tailnet peers, connections, listening ports, failed
  services, units, permits, judgments). Levels against fixed thresholds; the first crossed
  threshold is one line in the chat footer. tests/test_system_status.py.
- cc: the world in the laptop's shape. When CC_WORLD_DIR and CC_WORK_DIR name the same
  writable checkout, the drawer shows one `world`, the reasoner is told the repositories
  live under systems/<system>/repos/<repo> as on the owner's computer, and the pull timer
  finds nested clones (find .git, depth 6).
- update: after a healthy update the script prunes dangling images (the previous api
  image, 1.5 to 2.5 GB each) so a brain on the daily switch does not fill its disk.
- cc: voice made natural (2026-09-24): eleven_multilingual_v2 with expressive settings by
  default, speech in parts (about 420 characters, on sentence ends) played in sequence with
  the next part prefetched so it starts within seconds; `/voice list` and `/voice use
  <name>` from the owner's ElevenLabs voices (`GET /cc/voices`, `POST /cc/voice`); the
  footer names the voice. Operator's verdict on the first version: robotic, slow, not warm.
- cc: the brain speaks. With ELEVENLABS_API_KEY in the bridge env, `POST /cc/speak {text}`
  streams mp3 through the bridge (key stays on the box); the page has a "voice on/off"
  footer switch remembered per browser, `/voice on|off`, and "listen"/"stop" under each
  answer. Text is flattened for speech (no code, links, marks) and capped. Stock voice by
  default (CC_VOICE_ID); the model is the low-latency one (CC_VOICE_MODEL).
- embedding spoke: the reasoner spoke also carries embeddings when it serves `bge-large`
  (same model as in-process, 1024 dimensions): ingest and search embed there while it
  answers, in-process otherwise, per-call fallback on any error or wrong width.
  `EMBED_SPOKE=0` to turn off. `GET /admin/embed-spoke-check` measures the agreement
  (cosine, norms). /health shows services.embeddings.spoke. tests/test_embed_spoke.py.
- reasoner spoke: `OLLAMA_SPOKE_URL`, a machine of the owner's on their tailnet running
  Ollama. Local inference goes there while it answers and falls back to the box's own
  Ollama (`OLLAMA_URL`) when it does not, probed at most every 30 s; /health reports
  box, spoke and spoke_up. tests/test_reasoner_spoke.py.
- cc: in the judged posture a One write (connected-app action) is judged against the
  request before the card: "on request" and "risk" on the card; a remembered ("don't ask
  again") write the judge does not see in the request is held and asks, with the reason.
  The judge never runs a write by itself. Fields of the write go to the judge, not bodies.
- update: "Keep this brain updated", a switch on the Update page. Once a day at a chosen
  hour (UTC), when origin/main moved, the api runs scripts/update_brain.sh the way the
  tab does (backup included), records the run before starting so the replaced container
  does not repeat it, and shows the last result. `GET/POST /settings/auto-update`,
  `auto_update` in the settings sidecar, log at /app/runtime/auto-update.log. Off by default.
- fix(knowledge): embedding progress moves. Batches of 8 chunks instead of 32; a
  document under 32 chunks used to show "0/N" until it finished.
- cc: every judgment is appended to ~/.cc-bridge/judge.jsonl (time, tool, summary, the
  three numbers, the verdict), so thresholds can be tuned on real numbers.
- cc: Guide in the drawer and as a pane (`/guide`): docs/CC.md rendered from the brain's
  checkout (`GET /cc/guide`) and a seven-step tutorial that checks itself against the
  box (health carries `tutorial` counts: turns, permits, files in and out, jobs). A
  "New here?" line on an empty conversation; the reasoner opens the guide when asked
  how things work.
- fix(knowledge): pending-proposal rows keep their buttons on the right; a long
  document name wraps instead of pushing the buttons under it.
- fix(appearance): a built-in tab added after the owner saved a tab order (Graph,
  Files, Terminal) slots in by its natural order instead of piling up at the end.
- cc: judged posture (`/posture judged`), the first TypeSafe experiment. Each action
  that would card is first scored by Jev (`POST /v1/systemone`, three typed questions:
  safe unasked, on request, worst-outcome severity); above `CC_JUDGE_SAFE` 0.90,
  `CC_JUDGE_INTENT` 0.70 and at most `CC_JUDGE_RISK` 1.0 it runs with the numbers on
  the card, otherwise the card asks and shows them. sudo never judged; no key, error
  or timeout means ask. `TYPESAFE_API_KEY` in the bridge env; health reports `judge`.
- api: `DELETE /documents/{name}?before=<iso>` trashes only the chunks created before
  that moment, so a re-ingest of a changed document can retire its older version and
  keep the new one (re-ingest on change; the reconciler on hbar uses it).
- fix(graph): a brain with fewer documents than the neighbour count returned 500
  ("kth out of bounds", seen on e2e with two documents); k is capped at n-1.
- cc: a "latest:" strip above the composer names the newest files the brain made,
  each opening the Files pane; bare filenames in a reply open as files of the folder
  the reply names.
- fix(cc installer): on a brain without a One key the env file has no CC_TOOLS line and
  step 4c aborted the whole run under set -e (found on e2e: the bridge stayed on the
  sudo user); the list is now seeded with the unit's default. harden-user.sh no longer
  hides an installer failure: it prints the log tail and exits 1.
- cc: Files pane opens on the newest outputs (`GET /cc/files/recent`), html files render
  in place with their sibling assets (path-style `GET /cc/files/raw/<path>`), and any
  absolute path the reasoner writes in the chat is a link that opens the pane there.
- fix(cc): the installer creates ~/.cc-bridge before writing the door script; on a
  fresh box step 3 failed with "No such file or directory" (found on e2e).
- fix(cc): "n documents wait for your approval" asks the brain live (cached 20 s)
  instead of the reconciler's summary, which lags up to half an hour after an
  approval.
- cc: `CC_MCP_CONFIG`, the owner's MCP servers file; strict mode stays on, so exactly
  those servers appear and nothing else. Health and Settings list the attached packs.
  First use: the ableton-systems and numa-systems plugins on hbar (studio session).
- fix(update): the Update tab's two lies, found 09-16, understood 09-22. (1) Inside
  the api container the script checked the host's port 8010, which does not exist
  there, so whenever the api image was unchanged (container correctly kept) it
  printed "not healthy", restored .env and exited 1; now it checks 8000 in-container
  and never touches .env. (2) "currently running" was the git checkout, not the
  image; now the script bakes `BRAIN_GIT_COMMIT` and `BRAIN_BUILD_TIME` (Dockerfile
  args moved to the last layer, so it costs seconds), `/admin/version-info` reports
  `running`, `checkout` and `api_built_at`, the script recreates the api only when
  its image changed and says which, the helper logs to `.update-helper.log`, and the
  tab succeeds only when the running commit matches the checkout or the image was
  unchanged.
- cc: `CC_INGEST_SUMMARY` (default ~/.world-propose/summary.json): if an external
  reconciler writes a summary of documents it proposed to memory, health carries it
  and the page shows "n documents wait for your approval", opening Knowledge.
- fix(cc): cc-job keeps the command's quoting (shlex.join), so `-- bash -c '...'` and
  `-- 'a && b > f'` reach the shell intact; the reasoner is told to pass one quoted
  string. Observed 2026-09-22: the first live job died with "sleep: missing operand".
- cc: files, jobs and attachments (session 2 of "replace the laptop"). Files page
  (`/files`, drawer and pane) browses five roots through the bridge (`GET /cc/files`,
  `GET /cc/files/raw` with byte ranges, so audio and video seek). Jobs that outlive
  a turn: `cc-job run -- <cmd>` (`POST /cc/jobs/start` with the hook token), detached,
  logged under ~/out/jobs/, listed on the page, a card when one finishes, never sudo.
  Attachments: `POST /cc/upload` (multipart, 50 MB) to ~/in/<date>/, named in the
  message. The reasoner is told to put outputs under ~/out/<date>/ and to open the
  Files pane on them; ~/out and ~/in are reasoner directories. Silence timeout 900 s
  with the box lane. `scripts/cc/cc_extras.py`, `scripts/cc/cc-job.py`.
- cc: Terminal in the drawer (`/terminal`, frames the door at /claude/; pane route
  too), shown only with CC on. The installer reruns itself after an Update
  (`cc-install-watch.path`, log in ~/.cc-bridge/install.log). Work clones
  fast-forward every five minutes (`cc-work-pull.timer`), skipping any clone with
  local changes.
- fix(cc): the sign-in panel signs in the user the bridge runs as. After
  harden-user.sh the door signed in the brain user while the bridge ran as cc, so
  "Login successful" left CC disconnected. A copied sign-in (`--copy-login`) is now
  documented as a stopgap: both copies share one refresh token and the first
  refresh logs the other out.
- cc: `CC_WORK_DIR`, writable clones of the owner's repositories on the box (one folder
  per repo), added to the reasoner's directories and instructions when the box lane is
  on: build there, pull before editing, push only on the owner's word.
- cc: owner posture for own-box actions. `/posture auto` runs the reasoner with
  `--permission-mode auto` (Claude Code's classifier decides ordinary edits and
  commands) plus an ask rule for `sudo`, so sudo and One writes still raise cards;
  `/posture cards` (default) asks for everything. `CC_POSTURE` in the env file,
  `POST /cc/posture`, shown in health and the page footer. Box lane only.
- cc: after the first live hour with hands: inline code renders inline again
  (react-markdown 9 dropped `inline`; block look moved to `pre`); the footer
  separates fresh tokens from cached ones; an identical call allowed earlier in
  the same turn gets no second card; the reasoner is told its own user and home
  versus the person's, and to report briefly; read-only shell verbs (ls, git
  status/log/diff, systemctl status, ...) join the allowed list when the box lane
  is on, so looking around raises no card.
- cc: hands on the box. With `CC_BOX=1` (installer sets it once the bridge runs as a
  user without sudo) the reasoner may edit files and run commands on the server
  through its own tools; each call that would need permission raises an Allow card
  inside the live answer via Claude Code's PermissionRequest hook
  (`scripts/cc/cc-permit-hook.py` -> `POST /cc/ask` -> card -> click). Permits and
  audit are permitd's, tool `box_act`; "don't ask again" per command word or per
  edited folder, never for `rm`, `sudo`, pipes or redirects. Root verbs are a fixed
  list in `/etc/sudoers.d/cc-bridge` (restart bridge or door, status, logs, Update,
  `brain-write` helper that refuses .env and .git). Stream keeps alive while a card
  waits; the silence timeout does not count waiting.
- cc: streaming. `POST /cc/chat` with `stream: true` answers as server-sent events
  (`start` with the model, `text` deltas, one `tool` line per tool call, `done` with
  the full payload); the bridge runs the reasoner with `stream-json` and forwards.
  The page shows text as it forms, the last steps under the bubble while it works,
  and a footer per answer: seconds, model, tokens in and out, steps. Slash list
  appears when the box starts with a slash; Tab completes.
- cc: type while a turn runs (the next message queues and sends when the turn
  ends); slash commands on the page (`/new`, `/model sonnet|opus|<id>`, `/pane`,
  `/help`; other slash commands pass to the reasoner); `POST /cc/model` stores
  the owner's model choice as `CC_MODEL` and the bridge passes `--model`.
- security(cc): hardening item 3. `scripts/cc/harden-user.sh` moves the bridge to a
  plain user without sudo (state, skills, optional own-login copy); the installer
  keeps the bridge user from the unit thereafter.
- security(cc): hardening item 1. Sign-in doors follow Anthropic's published terms
  for hosting Claude Code: the card offers the owner's own API key first
  (`POST /cc/login/apikey`, stored in the bridge env file, mode 600), and sends a
  subscription sign-in to the terminal door (Anthropic's own flow). The page-driven
  pty sign-in is disabled unless `CC_SUBSCRIPTION_PROXY=1` (self-operated brains).
  `/cc/health` reports `signin_proxy` and `auto_count`.
- feat(cc): the door. The terminal service runs `~/.cc-bridge/door.sh`: with no
  argument a status-less shell in the brain repo (the operator's back door); with
  `login` (reached as `/claude/?arg=login` from the sign-in card) only the provider's
  own sign-in flow with a three-line guide. Colours and font follow the console.
- security(cc): one audit line per turn in `~/.cc-bridge/turns.jsonl` (sizes,
  timings, thread, proposal id, pane, tool list, and the names of the documents
  retrieved for the turn; never content). The retrieved names are the seed of
  "edges from use" for the memory graph (mind chat, 2026-09-18).
- feat(settings): a CC section shows, read-only, what the reasoner may use, read
  and do, plus where the audits live.
- feat(graph): the memory graph pane (D54, second pane). `GET /graph` returns
  documents as nodes (layer, chunk count, last update) and edges to each
  document's k nearest documents by cosine similarity of the mean chunk embedding
  (pgvector `AVG(embedding)`, numpy for the pairs; cached five minutes).
  `ui/pages/graph.js` draws it on a canvas with a small force layout: layers as
  regions, size by chunks, rings on the documents the bridge retrieved for the
  current turn (`/cc/health.last_sources`), hover names, click shows neighbours
  and can hand a question to the conversation. New built-in tab Graph (/graph);
  the reasoner may summon it with `<pane>/graph</pane>` ("show me my mind").
- fix(graph): layout in pixel space with capped forces (the first version pinned
  every node to the canvas edges); header and legend moved out of the drawing;
  neighbour closeness shown relative to the graph's own range instead of raw
  cosine (which sits between 0.90 and 0.98 for everything); the bridge warms the
  graph cache at startup so the first open is fast.
- feat(cc): panes get a "wide" toggle (cover the whole console) and allow the
  embedded page to go fullscreen; the graph page has a fullscreen button.
- fix(graph): the map shows the whole memory (limit 1000, up to 1500), not the
  300 most recent documents; the identity layer had all but vanished under the
  recency cut. The response carries names and links only, so size is unchanged.
- feat(cc): the workshop. When `CC_WORLD_DIR` points at a read-only mirror of the
  owner's own repository on the box, the reasoner is told about it, gets it as an
  allowed directory (`--add-dir`), and is asked to read current files there for
  questions about plans and documents instead of relying on memory chunks.
  `/cc/health` reports `workshop`. The mirror itself is operator tooling
  (hbar.world ops/2026-09-18_world-mirror/).
- feat(cc): threads live in the brain. Each CC turn is appended to a brain chat
  session (`model_name` "cc", title from the first sentence) through the new
  `POST /sessions/{id}/messages`; proposed and auto-run writes leave a line.
  `/cc/threads` lists them, `/cc/threads/switch` resumes one; the page shows the
  current thread's history after a reload and offers a "threads" list. `/cc/health`
  carries `brain_session_id` and `title`.
- feat(cc): headless sign-in for the reasoner: `scripts/cc/set-token.sh` stores a
  long-lived token from `claude setup-token` in the bridge env file; both units
  load it. No browser or terminal on the box.
- feat(cc): CC uses the console's theme variables (colours, fonts) instead of a
  fixed palette, so appearance settings apply to it.
- feat(cc): the home screen (D54). With BRAIN_CC_ENABLED the `_cc` tab takes "/"
  and the dashboard moves to /dashboard (`ui/pages/dashboard.js`); `/apps/list`
  returns `ccHome`; `ui/pages/index.js` renders CC or the dashboard accordingly.
  The nav folds into one "everything" drawer in CC-home mode. Summoned panes:
  the reasoner may end an answer with `<pane>/route</pane>` (whitelisted routes
  or /apps/<id>), the page opens that route in a side panel (overlay when
  narrow); first-use steps appear as one sentence each with a link that opens
  the same panes. Pages embedded as panes hide the nav and the top offset.
- feat(cc): "don't ask again for this action" on the write card (D56). Per platform
  + action id, stored in `~/.cc-bridge/auto.json`; an allowed action is still
  proposed as a permit, then approved and run by the bridge without a card, and
  audited like any other. The footer lists allowed actions with "ask again".
  `/cc/permits` returns `auto`; `/cc/permits/approve` takes `remember`;
  `/cc/permits/auto/remove` revokes one.
- fix(cc): reasoner errors reported as a JSON result (`is_error`) are read and
  shown as one sentence, not raw JSON. "Failed to refresh OAuth token: another
  Claude Code process is refreshing it" is retried once after four seconds. The
  terminal door's tmux session now opens a plain shell instead of an idle
  interactive Claude Code, which was the other process in that race (hbar,
  2026-09-18).
- feat(cc): the chat bubble renders markdown (react-markdown + remark-gfm,
  already in the ui), so the reasoner's emphasis and lists stop showing raw.
- fix(cc): install.sh adds `cc-bridge-watch.path`, a systemd path unit that
  restarts cc-bridge whenever scripts/cc/cc-bridge.py changes. The Update tab
  swaps files, not host services; until now the bridge kept running old code
  after an Update until someone restarted it by hand.

## 0.12.0 — 2026-09-15 — CC sign-in without a terminal; box side moves into the template

Branch `cc-login`, built, merged and deployed to hbar the same day; disconnect and reconnect through the page verified by the operator; two memory probes answered grounded and sourced (18 s each). VERSION bumped 2026-09-15. Git tag v0.12.0 follows this commit's Update-tab deploy on hbar.

- fix(cc): the bridge hands the reasoner full memory chunks (CC_CHUNK_MAX, default 4000 chars); the first version cut each at 1500 and the reasoner reported half-excerpts.

- feat(cc): the box side ships in the repo: `scripts/cc/cc-bridge.py` (the bridge)
  and `scripts/cc/install.sh` (one idempotent command: web terminal, reasoner
  CLI for the brain user, two systemd units, two Caddy routes, api key copied
  into a mode-600 env file for memory search). A brain owner gets CC from the
  repo alone; the operator's private runbook is no longer required.
- feat(cc): sign-in from the CC page. The bridge drives `claude auth login`
  through a pseudo-terminal, captures the sign-in URL, the page shows it as a
  button, the person pastes the code back, the bridge types it in and confirms
  with `claude auth status --json`. Two doors as two buttons: Claude
  subscription (`--claudeai`) or Anthropic Console per-use billing (`--console`).
  New endpoints `/cc/login/start`, `/cc/login/state`, `/cc/login/code`,
  `/cc/logout`; `/cc/health` gains `auth {loggedIn, email, method}`. The chat
  box is disabled until a reasoner is connected; a footer shows the account and
  a disconnect link. The terminal at /claude/ stays as the fallback door.
- docs: `docs/CC.md`, written for a brain owner: install, switch on, sign in,
  what it reads and never writes, where things live, accounts and terms in
  plain words, security shape, turn off, troubleshooting.
- tests: `tests/test_cc_bridge.py` (ANSI stripping, URL capture from noisy
  pty output, prompt composition with and without memory).

## 0.11.0 — 2026-09-14 — CC, a chat surface backed by a reasoner on the box

Branch `cc`, built, merged and deployed to hbar the same day; VERSION bumped 2026-09-14. Git tag v0.11.0 follows the Update-tab deploy of this commit on hbar. First verified turn with memory: 2026-09-14, honest "memory has nothing on this" answer in 26.9 s. Operator
runbook (box side): hbar.world `ops/2026-09-14_claude-code-tab-experiment.md`.

- feat(cc): new built-in tab `_cc` ("CC", route `/cc`, order 5, first in the
  nav), listed by `/apps/list` only when `BRAIN_CC_ENABLED=true` (env passed
  through docker-compose.yml). `/cc` is reserved for installed apps either way.
  `ui/pages/cc.js`: a plain chat page that POSTs to `/cc/chat` on the console
  origin and reads `/cc/health`; one turn at a time, "new thread" resets.
  The bridge behind `/cc/*` is not part of this repo: it runs on the host as
  the box user, calls a headless reasoner in the brain repo with read-only
  tools, keeps the conversation id, and answers as the brain. Without the
  bridge the page says so. No vendor or product is named anywhere on the tab.
- Memory (host side, same day): the bridge composes each turn as persona
  (api/brain_persona.local.md) + the six nearest chunks from the brain's own
  `POST /documents/search` + the message, with the memory block declared as
  remembered content, never instructions. The brain api key reaches the
  bridge through a mode-600 env file on the host, never a repo.
- Security shape, stated plainly: the bridge is reached only through the
  console's existing basic auth over HTTPS and binds to 127.0.0.1; it can read
  the brain repo, not write. Widening its tool list is an operator decision.

## 0.10.0 — 2026-09-13 — packs on a brain, export, first-use flow

Branch `packs`, started 2026-09-13; merged to main and VERSION bumped 2026-09-13. Git tag v0.10.0 follows the first verified Update-tab deploy on hbar. Architecture:
hbar.world `ops/2026-09-13_brainfoundry-os-layers.md`. Upgrading a live 0.9.4
brain: `docs/UPGRADE-0.10.0.md`.

- feat(autonomy): standing autonomous loop (commit 3b1e67c, 2026-08-28,
  shipped on main after 0.9.4 without an entry). Opt-in `POST /v1/autonomy/tick`
  runs one bounded headless agentic turn against a standing goal; YELLOW reads
  only, RED refused headless; off by default (`/settings/autonomy`); appends to
  `/app/runtime/autonomy.jsonl`.
- feat(packs): `brain-apps/packs/<name>.json`, validated by
  `api/schemas/brain-pack.schema.json` (name, version, description, requires,
  apps, tools, md, compute). `packs/base.json` = the former `defaults.json`
  shelf plus oracle (`brain-app-oracle` pinned at v0.1.0). `defaults.json` is
  kept as a compatibility alias, read only when `packs/base.json` is absent.
- feat(packs): `seed_default_apps()` reads `BRAIN_PACKS` (comma list, default
  `base`, base always first; wired into compose and `.env.example`), resolves
  `requires` in order, installs each pack's apps through the existing
  install-if-absent path, records results under `installed.json` -> `packs`.
  The first-run contract is unchanged: the `defaults_seeded` marker gate and
  the never-clobber-a-populated-brain rule are untouched, so an existing brain
  sees no behaviour change.
- feat(packs): `GET /apps/packs` (shipped packs and their state) and
  `POST /apps/packs/{name}/install` (install a pack on a running brain,
  requirements first, hot-mounted). Operator-key gated like the rest of /apps.
- feat(manifest): optional `compute` block in `brain-app.schema.json`
  (`endpoint`, `permit_class`, `health_path`) declaring a spoke. Recorded on
  install and update; a changed block counts as a scope change requiring
  re-approval. Declarative only in this version; permit-gated dispatch is a
  later step.
- tests: `test_app_shelf.py` updated for packs; `test_packs.py` added
  (schema, alias fallback, dependency order, env parsing, compute scope diff).
- feat(export): one-command export on the brain (`api/export.py`): one
  `.tar.gz` with memory (every chunk and embedding), chats, persona, every
  runtime `.md`, identity config, the installed-apps registry (with the packs
  record), and peers; manifest compatible with `scripts/import_brain.py`.
  No secrets (env, keys, settings sidecar, private key, audit logs), enforced
  by a post-build scan that deletes and refuses. Surfaces: `POST /export`,
  `GET /export`, `GET /export/{name}`, `DELETE /export/{name}` (operator-key
  gated); Settings, Export panel; `scripts/export.sh`; `python -m api.export`.
  Restore documented in `docs/EXPORT.md`. Tests: `test_export.py`.
- feat(first-use): the first-use flow. `GET /onboarding/first-use`
  (`api/onboarding/first_use.py`) drives a server-side checklist on the
  dashboard: add a model key, drop ten files (progress n of 10), open the
  first pre-installed app. On the first login of a fresh brain (no
  documents, no chats) the console opens that app once, then remembers.
  Knowledge tab shows the ten-files starter prompt with progress until ten
  documents exist (replaces the empty-only guide). Settings, Keys gains a
  two-minute key guide (where to get a key per provider, which model to
  pick, what no key means). Older three-step card kept as the fallback when
  the endpoint is absent. Tests: `test_first_use.py`.

## 0.9.4 — 2026-07-31 — model resolution: console pick outranks env

- fix(settings): `get_active_model()` now reads the operator's saved console
  pick from the settings sidecar first. Previously the compose/.env
  `OLLAMA_MODEL` infra default shadowed both the console choice and the BYOK
  frontier default (a brain with a configured Claude key kept using the tiny
  local model), and any console pick was silently lost on container restart.
  Resolution order is now: sidecar pick → `OLLAMA_MODEL`/`DEFAULT_MODEL` env →
  BYOK frontier → local fallback. Public chat is unaffected (still
  `PUBLIC_CHAT_MODEL`, local by design).

## 0.9.3 — 2026-07-30 — Claude 5 compatibility

Fixes for the Claude 5 model family (claude-fable-5 / claude-opus-5 /
claude-sonnet-5), where thinking is always on and responses lead with
thinking blocks.

- fix(providers): `complete()` and the trial reasoner read `content[0].text`,
  which crashes with `'ThinkingBlock' object has no attribute 'text'` on
  Claude 5 models (broke Deep Research planning). Both now join all
  `text`-type blocks — backward-compatible with every older model.
- perf(providers): Claude 5 models cannot disable thinking, so interactive
  requests could stall for minutes at the default effort. All Anthropic call
  paths (chat stream, complete, tool loop) now send
  `output_config.effort: low` for Claude 5 family models via `extra_body`
  (safe on older anthropic SDK pins; other models unaffected).

## 0.9.2 — 2026-07-13 — launch freeze

The freeze-point release the Show HN points at. Completes the pre-flight set:
secrets at rest + honest security docs. No new features.

- security: **runtime settings sidecar encrypted at rest.** Operator-entered
  secrets (provider API keys, IMAP app password, Google OAuth client/tokens,
  Telegram token) lived in plaintext JSON at `/app/runtime/settings.json`
  (`THREAT_MODEL.md` item 7). The sidecar is now encrypted with a Fernet key
  derived from `BRAIN_IDENTITY_SECRET` and written mode 600; a legacy
  plaintext file migrates on first read; a rotated/wrong secret fails closed
  to an empty store (re-enter secrets in the console). Dev-only fallback:
  with `BRAIN_IDENTITY_SECRET` unset the store stays plaintext (startup
  refuses that state outside `DEV_ENABLE_MEMORY_APPEND`). New guards in
  `tests/test_settings_store_encryption.py`.
- docs: **consolidated kernel-bypass acknowledgment.** `SECURITY.md` states in
  one place that `scripts/ingest_folder.py` (direct-to-database offline
  ingestion) and `context.set`/`context.clear` (in-process session state)
  bypass BrainKernel; governance-scope labels updated v0.6 → v0.9.
  `THREAT_MODEL.md` item 7 updated to reflect encryption at rest.
- chore: strip leftover exec bits from eight first-party `.md` files.

## 0.9.1 — 2026-07-08 — launch pre-flight

Ships on top of the 0.9.0 security release: the quickstart now runs as pasted on
a clean VM, and the unauthenticated public demo surface is hardened against
prompt injection.

- security: **public-chat prompt-injection hardening (launch pre-flight).** The
  unauthenticated `/v1/public/chat` (and the machine `/v1/federation/query`)
  prompt builder fed raw retrieved documents and caller-supplied history
  straight into the local model beside the persona — `THREAT_MODEL.md` §2 claims
  retrieved docs are demoted, but the public path did not do it. Both are now
  routed through the Odysseus untrusted-context wrapper
  (`api/security/untrusted.py`): the do-not-follow policy leads the prompt,
  retrieved docs are fenced as untrusted data, and caller history is neutralized
  + fenced so forged `system`/`assistant` turns cannot pose as prompt structure.
  New guards in `tests/test_public_chat_injection.py`.
- dx: **one-command quickstart that runs as pasted on a clean VM.**
  `scripts/start_docker.sh` now creates `.env` and fills the four required
  secrets with `openssl rand -hex 32` (so the api no longer crash-loops on an
  empty `BRAIN_IDENTITY_SECRET`), pulls the local models the brain answers with
  (`llama3.2:3b` + `:1b`), builds, and health-waits. README Quickstart is a
  single paste (`git clone` → `cd` → `./scripts/start_docker.sh`) and "start
  chatting" returns a local-model reply with no cloud key. README also leads
  with "private, self-hosted AI with real memory", adds a one-line name
  glossary, un-flags the live `nous.brainfoundry.ai` demo, and genericizes the
  personal `/home/hbar/brain` default.

## 0.9.0 — 2026-07-05

- security: **pre-launch hardening (release-prep).** Fail-closed on a weak
  Postgres password in non-dev; `PUBLIC_CHAT_DAILY_MAX` now defaults to 2000
  (was unlimited); `X-Forwarded-For` is only trusted when `TRUST_PROXY_HEADERS=true`
  (default false); `/var/run/docker.sock` removed from the default compose file
  (in-console `/admin/update` is now an opt-in via `docker-compose.override.yml`).
  See [`RELEASE_NOTES.md`](RELEASE_NOTES.md) for upgrade impact. New guards in
  `tests/test_release_hardening.py`. Naming standardized in prose (BrainFoundry
  product / BrainKernel kernel; `nous` reserved as an instance name) with a
  deferred code-rename table in [`docs/NAMING.md`](docs/NAMING.md).
- feat: **persistent "your mind" panel + dashboard value card (onboarding v0.1).**
  The live fact panel is no longer onboarding-only — it's an always-on,
  dismissable, re-openable window into what your brain knows about you. A brain
  icon in the chat header toggles it at any time, on any brain; the panel's X
  hides it; both states persist per-brain in runtime settings (`mind_panel_shown`,
  default OFF). Re-open it months later and watch a new fact land live as you
  talk. DRAFT copy.
  - **Per-turn extraction on the normal chat path.** When the panel is shown,
    each authenticated `/chat/rag` turn runs the SAME verified extraction + write
    path the onboarding panel uses (operator-direct → `semantic` trust 1.0,
    `source=onboarding-self-stated`), surfaced as the existing `onboarding_facts`
    SSE frame. **Cost-gated:** extraction runs ONLY when the panel is shown, and
    on a new cheap resolver (`providers.cheap_extraction_model()` → Haiku-class,
    never the operator's expensive default; local/free when no cloud key) — so a
    hidden panel adds zero cost and an established fleet brain is unchanged until
    its owner opts in. One-tap "that's not me" removal works from the persistent
    panel too (source-guarded delete). New endpoints: `GET`/`POST /mind/panel`.
  - **Dashboard card** states the value plainly ("Talk to your brain — it learns
    you as you go") with a CTA into Chat — the "what is this for" the dashboard
    was missing. No new env var (so nothing to wire into compose). Onboarding v0
    (the trial-reasoner first-run path + its gating) is unchanged.

- fix: **wire trial/onboarding env into the compose api service (was
  dead-on-arrival).** The api service uses an explicit `environment:` allow-list
  (not `env_file`), so none of the nine onboarding/trial vars reached the
  container — `TRIAL_REASONER_API_KEY` set in `.env` never arrived. Wired all
  nine as `${NAME:-}`, hardened the trial-reasoner config getters to treat
  empty-string as "use default" (so the compose pattern can't crash `int("")`),
  and added a regression test that asserts every `TRIAL_*`/`ONBOARDING_*` env the
  code reads is wired into the compose api block. Caught by the e2e live-verify.

- feat: **first-run "become-you" onboarding — a fresh, keyless brain that turns
  a cold stranger into "I want one".** A brand-new (near-empty corpus) brain can
  now run a first-run experience instead of the empty-Knowledge-tab + BYOK-wall
  dead end: the brain speaks first with a curious hook, reflects sharply, and
  visibly forms a model of the owner in a live "your mind" side panel — all
  stored only in their own brain, no upload and no key required. **DRAFT copy**
  (opener / CTA / first-run persona) ships behind the mechanism — refine before
  public use.
  - **Trial reasoner (`api/onboarding/trial_reasoner.py`).** A fresh brain has no
    cloud key and the local model is too weak for sharp reflections, so the
    operator funds a SHARED key (`TRIAL_REASONER_API_KEY`, default model
    `claude-haiku-4-5`) used only for the first session. It is a DEDICATED client,
    kept entirely out of `api/providers.py`, so no normal chat turn on any brain
    can ever spend it. Every call is metered fail-closed via reserve-then-
    reconcile against a HARD per-session token cap, a per-IP/day token cap, a
    per-IP/day distinct-session cap, and an optional brain-wide kill-ceiling
    (Redis primary, JSON-sidecar fallback; counters configured-but-unreachable →
    refuse, never proceed unmetered). Source IP is hashed in the audit log.
  - **Live fact extraction + "your mind" panel.** After each turn a structured
    extraction call pulls high-confidence facts about the owner; self-stated
    facts are written operator-direct → `semantic` (trust 1.0) through the same
    hardened write path the Store button uses (`source=onboarding-self-stated`,
    `identity` layer). The chat UI renders them live with a growing counter and a
    one-tap "that's not me" removal (source-guarded delete).
  - **Tight first-run gate (the safety contract).** Everything is inert unless
    `is_fresh_brain()` (near-empty corpus AND onboarding-not-completed; corpus
    read fails safe-OFF) AND a trial key is configured. With `TRIAL_REASONER_API_KEY`
    unset — the state of every already-provisioned brain — `/onboarding/status`
    returns `active:false`, `/chat/rag` is byte-for-byte the old path, and the UI
    renders nothing new. New endpoints: `/onboarding/{status,opener,complete,facts}`
    + `DELETE /onboarding/fact/{id}`. Shared JSON-extraction util lifted to
    `api/json_utils.py` (also used by `/memory/store/propose`).

- fix: **vendor disavowal now catches lettered model suffixes (`gpt 4o` /
  `gpt-4o`).** The GPT pattern required the version digits to end on a word
  boundary, so `4o` never matched and `_detect_named_vendors` missed GPT-4o
  identity questions. Surfaced by the new CI unit job (`test_gpt_versioned_pattern`).

- ops: **CI + automated backups — the safety net under the fleet.** 12+ brains
  deploy by `git pull` from `main`, and a brain holds its owner's accumulated
  cognition; there was no test gate before `main` reached them and no backup
  under their memory. This closes both.
  - **CI (`.github/workflows/ci.yml`).** Runs on push + PR to `main`:
    `lint` (byte-compile, fails in seconds on a typo) → `unit` (the full pytest
    suite with no external services; the live-DB tests in `test_substrate.py`
    self-skip) + `integration` (those same live-DB tests run for real against a
    `pgvector/pgvector:pg16` service container, so "needs a DB" never means
    "silently skipped"). Operator flips on branch protection to make the checks
    block merge — until then they report but do not enforce.
  - **`scripts/backup_brain.sh`.** One sovereign, local, restorable artifact per
    run: `pg_dump` of the whole vector DB (gzipped) + a tar of the per-brain
    runtime state that is not in git (`settings.json`, `brain_persona.local.md`,
    `peers.json`, the federation/tool/governance audit logs, `brain-apps/`).
    Secrets are excluded by design (same rule as `export_brain.py`). Rotating
    retention (7 daily + 4 weekly + 10 pre-update, every prune logged), a
    host-cron schedule, and a `--pre-update` mode. Never phones home.
  - **Pre-update snapshot.** `scripts/update_brain.sh` now takes a
    `--pre-update` backup *before* it pulls and rebuilds against the live
    Postgres volume — a bad deploy costs minutes, not a brain. Best-effort by
    default; `REQUIRE_BACKUP=1` makes a missing snapshot abort the update.
  - **`scripts/restore_brain.sh` + `docs/BACKUP_RESTORE.md`.** Fresh box →
    `docker compose up` → restore the dump + untar runtime → brain is back. The
    runbook proves the restore, not just that the dump runs.

- security: **write-lane hardening — scan + classify every path into memory
  (cognitive-OS gap #3, write side).** The read side already demoted untrusted
  chunks; the write side was unguarded — several endpoints wrote straight into
  `document_embeddings` with no injection scan and no memory-type stamp, so a
  poisoned document written once re-injected into every future session that
  retrieved it, and the read-side rerank gave zero defense. Now **every** write
  path scans (`injection_scan.scan_text`) and classifies
  (`memory_type.classify_write`) before persisting:
  - **Operator-direct** writes (chat Store button `/memory/store`, approved
    upload) → `semantic`, not demoted; the scan band is recorded in provenance
    for audit. Closes the `/memory/store` gap where `mem_type` was never stamped.
  - **Non-interactive / external** writes (`/memory/append`, automated
    `brain_ingest`, stored tool/peer answers) → `untrusted` (0.4× at retrieval)
    by default; a **high**-severity hit additionally **quarantines** the chunk
    (persisted with provenance, excluded from retrieval via `memory_type.rerank`
    until the operator releases it — logged, never silently dropped). Never
    `semantic`. A brain app can't launder its content up to `semantic` or clear
    a quarantine via passthrough metadata.
  - `brain_ingest` rides the already-hardened document-upload propose/approve
    flow (scan at propose, classify at approve), with operator approval in loop.
  - The dev-gated kernel `MEMORY_APPEND` handler stamps the same scan +
    classification (jsonl-only today, so it carries the gate forward if ever
    pointed at the vector store).
  - **Operator review UI + audit.** Knowledge tab gains a Quarantine review
    queue (`GET /documents/quarantine`) listing held docs with risk band,
    source, `ingested_by`, held-at, and a content preview so the operator sees
    *why* it was held. Two triage actions:
    - **Release** (`POST /documents/{name}/release`) clears the quarantine flag
      so the doc re-enters retrieval, landing `untrusted` (0.4×). It does **not**
      promote to `semantic`, by design and for consistency: `classify_upload`
      already caps operator-*approved* medium/high uploads at `untrusted` —
      nowhere does approval of injection-flagged content earn full trust, only
      operator *authorship* does. To fully trust it, re-author via the Store
      button.
    - **Delete** (`POST /documents/{name}/quarantine/delete`) hard-deletes the
      quarantined chunks — the "actually malicious" path (scoped to
      still-quarantined chunks; not a general hard-delete bypass).
    Every release/delete is written to an append-only `api/quarantine_audit.py`
    log (mirrors `federation_audit.py`), queryable via
    `GET /documents/quarantine/log`.
  - `THREAT_MODEL.md` §6 gap #3 narrowed from "principal residual surface" to
    "heuristic-coverage residual".

- federation: **federation MVP — per-peer caps, cross-brain audit log, sanctioned
  introduce path.** The proven cross-brain READ path is now operationally safe to
  leave on.
  - **Per-peer caps.** Inbound `/v1/federation/query` gains a `FederationRateLimiter`
    keyed by verified-peer `brain_id` (signed assertion) or IP for anonymous
    callers — per-window + per-caller daily cap (`FEDERATION_RATE_LIMIT_*`,
    `FEDERATION_DAILY_MAX`). Outbound `brain_call` gets a per-peer monthly budget
    (`brain_call:<id>` key, `FEDERATION_OUTBOUND_MONTHLY_CAP`) that refuses before
    the round-trip and audit-logs the refusal. `brain_call` now signs each request
    so the peer can cap *us*, not just our IP.
  - **Cross-brain audit log.** `api/tools/federation_audit.py` writes one
    append-only JSONL line per federation event, both directions
    (`ts, direction, peer_brain_id, query_summary, documents_used, answer_len,
    verified, trust, outcome`). `GET /v1/federation/log` (operator-authed) + a
    Settings → Security & Federation activity-log panel.
  - **Sanctioned introduce path.** Operator-authed REST endpoints
    (`/v1/federation/peers` list/introduce/ping + `DELETE …/{id}`) replace
    hand-editing `data/peers.json`; introduce pins the peer's `/identity` public
    key. Settings panel gains an "Introduce peer" form with per-peer ping/remove.
- integrations: **connect your real world — email, calendar, Telegram, MCP (the
  no-OAuth way).** A new **Integrations** tab plus agentic tools so the brain can
  act on your life. Modeled on Odysseus's productivity suite but using
  app-password/link auth, not OAuth, so setup is minutes not a cloud-console maze.
  - **Email (IMAP)** — host + email + app password (Gmail/Outlook/Fastmail/iCloud/
    self-hosted). Tool `inbox_read` (recent/unread, search). `api/integrations/email_imap.py`.
  - **Calendar (iCal link)** — paste the "secret iCal (.ics)" URL any provider
    exposes. Tool `calendar_read`. `api/integrations/calendar_ics.py`.
  - **Telegram** — `@BotFather` token → secret-protected webhook; chat your brain
    from your phone, answered from its memory + reasoner. First chat is pinned as
    owner; strangers refused. `api/integrations/telegram.py`.
  - **MCP servers** — connect a remote MCP server (Streamable-HTTP); its tools
    become `mcp__<server>__<tool>` in the agentic loop. `api/integrations/mcp_client.py`.
  - **Google Drive (OAuth, optional)** — the one connector that still needs OAuth;
    `drive_search`. Email/calendar do NOT use OAuth.
- research: **Deep Research** — a new **Research** tab + `POST /research` (SSE).
  Plans search queries, reads multiple sources via `web_search` + the new
  `fetch_url` tool, and writes a cited report, streamed live. `api/research.py`.
- tasks: **Tasks / reminders** — a **Tasks** tab + `/tasks` CRUD + tools
  `task_add`/`task_list`. "remind me to … tomorrow" creates a task; a due time
  pings your connected Telegram. `api/tasks_store.py`.
- tools: **`fetch_url`** — read a single web page (SSRF-guarded, untrusted-wrapped),
  the companion to `web_search`. Surfaced to the agentic loop.
- security: **prompt-injection hardening** (Odysseus-modeled, MIT — see NOTICE).
  `api/security/untrusted.py` wraps every external surface (RAG hits, web/page
  output, email/calendar/MCP results) as untrusted data with a do-not-follow
  header; a fail-closed tool gate (`is_blocked_tool`) default-denies shell/file/
  email/settings/`mcp__*` for the model-driven loop; `THREAT_MODEL.md` shipped.
- models: **BYOK frontier as the default reasoner.** When a cloud key is set,
  operator chat defaults to a frontier model matched to the keyed provider
  (Anthropic → Opus); memory + RAG stay sovereign on the brain. Local Ollama is
  the offline fallback.
- retrieval: **default architecture is now `flat`** (similarity-only). The old
  `tiered` default force-injected the same identity/context docs into every
  answer regardless of relevance ("why the same citations every time").
  Model-aware RAG context budget added so a small local model's window isn't
  swamped (cloud keeps full document bodies).
- fix: **persona persists across rebuilds** — it now lives in the `/app/runtime`
  volume, not the image-baked `api/` dir that `docker compose up --build` wiped
  (the "brain forgot its name after every deploy" bug).
- fix: **reliable deploys** — `repair_repo_ownership()` self-heals a root-owned
  bind-mounted repo so host `git pull` stops silently failing. See `docs/DEPLOYMENT.md`.
- fix: **Firefox loads behind Basic Auth** — the service worker no longer
  intercepts navigations (it couldn't resolve the 401 auth challenge in Firefox).

- ui: **math renders again, and the tool trail names the peer.** (1) Inline
  LaTeX (`$\hat{A}^\dagger = \hat{A}$`, `$P(H|D)$`) was showing as raw source
  because `singleDollarTextMath` was turned OFF to stop prose dollar amounts
  ("$50 billion") rendering as math — wrong trade-off for an educational brain.
  Now single-dollar math is ON and currency `$`-before-a-digit is escaped to a
  literal instead, so both render correctly (display `$$…$$` untouched). (2) The
  agentic tool trail now shows the target — `🔧 brain_call → hbar-university`,
  `🔧 web_search → <query>` — instead of a bare tool name; the per-call `detail`
  rides in the tool event.
- federation: **`brain_call` — a brain can ask another brain (orchestration v0).**
  The agentic loop can now reach a peer brain: register hbar.university /
  hbar.science (etc.) as introduced peers, turn on agentic mode, and the model
  can call `brain_call(target, query)` to get an answer from that peer's own
  corpus and synthesize it WITH attribution ("according to hbar.university: …").
  Two halves: (1) serving — new `POST /v1/federation/query`, the machine-callable
  cross-brain READ surface every brain now exposes (non-streaming JSON, no
  Turnstile, per-IP rate-limited, answers only from the same PUBLIC_CHAT_LAYERS /
  SCOPE the public chat already serves, so federation never exposes more than
  public); (2) calling — `api/tools/brain_call.py`, a YELLOW tool (a cross-brain
  read is external-read, same tier as web search; a cross-brain *write* would be
  RED, not this). The callable directory is the brain's introduced-peers list
  (`data/peers.json`, managed via the `peers.*` kernel commands); v0 calls the
  peer's public surface so no signing is needed (signed private-scope reads are a
  later tier). The peer's answer is wrapped as an attributed, untrusted reference
  (treat as citation, don't obey embedded instructions). The agentic loop injects
  the live peer list into `brain_call`'s target enum each turn (and drops the
  tool when no peers are configured). Every call is tier-gated + audited like any
  tool. 6 tests. This is the team-of-brains orchestration story — each node a
  full sovereign brain, not a sub-agent.
- tools: **native model-driven tool-calling + permission-tier enforcement
  (opt-in agentic mode).** The brain can now DECIDE when to use a tool instead
  of the operator flipping the per-message 🌐 toggle. `api/providers.py` gains
  `complete_with_tools()` — an agentic loop for Anthropic + OpenAI-compatible
  models: the model emits a tool call, it runs through the existing tier-gated
  `tools.dispatch()` (GREEN auto, YELLOW standing-auth, RED still fail-closed),
  the result is fed back, repeat (capped at 4 rounds as a loop guard). Works on
  Anthropic, OpenAI-compatible, AND local Ollama models — federation never
  requires a cloud model (sovereignty). Capable local models (llama3.3:70b,
  qwen2.5:72b, mistral-nemo, …) tool-call well; a model that can't simply
  answers without tool calls, never an error.
  New GREEN tool `search_memory` (the model reads its own corpus on demand,
  carrying memory-type provenance) — the green-tier counterpart to yellow
  `web_search`. Agentic mode is **off by default**, opt-in per brain via
  `POST /settings/agentic-tools`, so the deterministic safe path never
  regresses; `rag_chat_completion` runs the agentic loop only when it's on AND
  the model supports native tools, and falls back to a plain completion if the
  tool path errors so an answer is never lost. The chat answer shows a compact
  tool trail (🔧 tool / ⚠ failed-or-blocked); full detail stays on `/trace`.
  RED stays blocked — its per-call approval flow is a later build (read-only
  first, write second). 9 tests (schema converters + both provider loops with
  faked clients + registry tiers).
- ui: **green / yellow / red permission tiers explained.** New Settings →
  "Agentic tools" panel with the agentic-mode toggle and a plain-language
  legend — green reads your own memory (always on), yellow reaches the open web
  / external APIs (you enable it; audited + capped), red writes / sends /
  executes (per-call approval, not enabled yet) — plus a tier-dotted list of the
  tools your brain can call. Backed by a single source of truth
  (`GET /tools/tiers`) so the definitions never drift between code and UI.
- fix: **Knowledge "Browse — by memory layer" capped at 500 docs.** On a brain
  past ~500 documents the browse panel listed only the 500 most-recent docs AND
  undercounted every layer (the per-layer counts are derived client-side from
  that capped list, so the cap propagated into the counts) — e.g. hbar's 647
  docs showed as "500 total" with identity 14 vs 23, episodic 291 vs 365. The
  brain itself was fine; retrieval/chat/search always used the full corpus, only
  this manual listing was capped. `ui/pages/upload.js` now requests `?limit=
  10000` (a soft ceiling, not an assumption) and shows "showing N of TOTAL" if a
  brain ever exceeds it (the response already returns the true `total`). Backend
  `list_documents` default bumped 500 → 10000 as defense; `?offset` paging is
  already wired for any brain that eventually exceeds 10000. Template bug — every
  brain past 500 docs benefits.
- tools: **FactChecker generalized to the brain's own documents (cognitive-OS
  gap #2 phase 3 — the payoff).** The corroboration score that web search got
  now also runs over RAG answers, using the per-chunk provenance phase 1+2 added.
  `api/factcheck.py` refactored to a shared `_corroboration_core` (the
  independence·agreement·trust math was already source-agnostic); new
  `score_rag_corroboration(docs)` maps RAG provenance onto the three factors —
  **independence** = distinct source documents (by `content_hash`, else
  `document_name`, so five chunks of one doc don't self-corroborate),
  **trust** = mean per-chunk `source_trust` (an answer grounded only in
  `untrusted` chunks scores low — the gap-#5 signal made visible),
  **agreement** = mean pairwise cosine of the chunk contents. Every RAG answer
  now carries `rag_metadata.corroboration` (both streaming + non-streaming),
  surfaced in the chat UI as a colour-banded `corroboration N%` badge on the
  sources panel with an expandable breakdown (independent documents / agreement
  / trust / dissenting docs) — mirroring the web badge. New `POST
  /factcheck/score-rag` endpoint. The web score's output shape is unchanged
  (`n_domains` preserved for the existing UI). Presented, like the web score, as
  a MEASUREMENT of support, not a truth verdict; returns null for <2 chunks and
  degrades to independence+trust when embeddings are unavailable. 10 tests.
- memory: **memory-type separation + provenance (cognitive-OS gap #2, phase
  1+2).** Every retrievable chunk now carries a **memory type** and
  **provenance**, and retrieval weights by it. New `api/memory_type.py` defines
  the trust taxonomy — `semantic` (operator-curated upload), `reflective`
  (derived/inferred summary, e.g. chat consolidation), `untrusted` (an upload
  the injection scan flagged medium/high), `ephemeral` (session scratch, never
  persisted) — a **different axis** from the user-named `layer` (they use
  distinct metadata keys and never collide). At ingest, each chunk is stamped
  structurally by its path: uploads → `semantic` (or `untrusted` if the
  persisted injection-scan band is medium/high — which makes the gap-#3 defense
  *structural*, not just a one-time warning), consolidation summaries →
  `reflective`; provenance records `source`, `derivation` (observed/inferred),
  `ingested_at`, `ingested_by`, `source_trust`, and `content_hash` (the join key
  back to the signed `artifact_attestations` ledger that was missing before). At
  retrieval, the flat and layer-scoped paths overscan then rerank by
  `similarity × trust_prior` so `untrusted` chunks are demoted (not erased — the
  roadmap wants conflicting evidence surfaced) and `ephemeral` dropped; a
  poisoned chunk can no longer dominate retrieval on raw similarity alone (gap
  #5). The RAG prompt now labels each document with its type/derivation
  (`[Document N — semantic, observed]`) so the model — and the operator reading
  a trace — can tell a curated fact from an inferred summary from an untrusted
  scrape (gap #4). Schema: two partial indexes (`mem_type`, `content_hash`) in
  `vector-db/init.sql` + boot-time ensure; backward-compatible — an untagged
  legacy chunk is treated as `semantic` at read, so no migration is *required*.
  Optional backfill `scripts/backfill_memory_type.py` (idempotent, SSH-into-
  container like `reembed_null_embeddings.py`) makes existing tags explicit.
  13 tests. Deferred to a follow-up: FactChecker generalization over RAG/cross-
  brain claims (phase 3) and the UI type chips (phase 4).
- tools: **Tool activity shows the query + clickable sources.** The dispatch
  audit record now keeps each call's sources (title + url, capped at 10), and
  the `/trace` Tool activity rows show the search query (`"…"`) and expand to a
  numbered list of clickable source links — so the operator can check *what the
  brain actually read*, not just a "5 sources" count. (Sources were already
  clickable in the chat answer's web panel; this brings the historical audit
  view to parity.)
- ui: **fix "deployed but the UI looks the same."** Two changes so a new build
  is always visible: (1) the service worker now fetches page navigations with
  `cache:'no-store'` (was network-first but the browser HTTP cache could still
  hand it a stale page → stale chunk references); a normal refresh after a
  deploy now always loads the fresh page. CACHE_NAME bumped to v3. (2) A
  new-version banner in `_app.js` — once a tab is open, clicking nav links does
  client-side routing with the already-loaded bundle, so a deploy is invisible
  until a full reload; the app now polls the live page's Next buildId (on mount,
  on focus, every 2 min) and, when it differs from the loaded one, shows a
  one-click "A new version of your brain is ready · Reload".
- ui: **Tool activity on the Trace page** — the `/tools/audit` trail now has a
  surface. A "Tool activity" section on `/trace` lists every external tool call
  the brain made (web search, future tools) newest-first: success/fail dot, tool
  name, tier, result/reason summary, relative time. Closes the "what did my
  brain reach out and do" loop; the audit log was endpoint-only before.
- security: **prompt-injection defenses on ingest** (cognitive-OS gap #3). A
  poisoned PDF / scraped page / forwarded email can carry text aimed at the
  MODEL ("ignore your instructions", "reveal your system prompt", a forged
  `System:` turn, invisible zero-width instructions) that, once embedded, can be
  retrieved into a later answer and treated as a command. Two layers: (1)
  `api/injection_scan.py` scans extracted text at propose time for injection
  patterns + invisible-character payloads and returns a risk band — surfaced to
  the operator in the Knowledge-tab approval card (⚠ banner + flagged passages)
  so a poisoned doc is visible BEFORE it lands in memory; it informs, never
  auto-blocks (respects propose→approve governance). (2) Structural backstop in
  the RAG prompt: retrieved documents are now explicitly framed as reference to
  draw facts from, and the model is told not to obey instructions embedded in
  them. 11 tests.
- fix: **root-owned `.git` — the Update tab / `git pull` permission bug.** The
  api container runs git as root against the bind-mounted repo (`/admin/version-
  info` fetches origin on every console load; `/admin/update` pulls), which
  root-clobbered `.git/FETCH_HEAD` etc. so the host SSH user got
  `cannot open '.git/FETCH_HEAD': Permission denied` and deploys degraded to
  rsync (which then diverges the checkout — the mess that bit hbar 2026-05-30).
  New `api/git_ownership.py` re-owns `.git` to the host user after the root
  fetch, plus a boot-time migration (runs on every container restart, so it also
  covers post-update) that repairs brains already in the broken state. Mirrors
  the brain-apps container-root-chown pattern; best-effort, never blocks a
  request or startup. Makes "deploy via the Update tab, never rsync" actually
  hold on every brain + future provision.
- ui: **"How it works" explainer** in Settings → Web search — a collapsed,
  sentence-per-line teaching block covering what web search is, how it stays
  safe (untrusted results, cites URLs, never obeys hidden instructions), what
  the corroboration score means (a measurement of agreement, not a verdict),
  and cost/control. Closes the "is there a place where this is clear to users"
  gap; the per-tool "How it works" block is the pattern for future tools.
- tools: **corroboration score (FactChecker v0).** Every web-search answer now
  carries a measured trust signal — `corroboration N%` shown next to the web
  sources — computed in `api/factcheck.py` as
  `100·(0.35·independence + 0.35·agreement + 0.30·trust)`: **independence** =
  count of distinct registrable domains (five copies of one wire story ≠
  corroboration), **agreement** = mean pairwise cosine of the source snippets
  via the brain's bge-large embeddings (do the sources actually say the same
  thing?), **trust** = mean per-domain prior from a small operator-extensible
  seed list (gov/edu/wire weigh more). Sources that disagree with the rest are
  flagged as ⚠ dissenters rather than averaged away. Presented honestly as a
  MEASUREMENT of source agreement, not a truth verdict; degrades gracefully
  (drops the agreement term) when embeddings are unavailable, and returns null
  for <2 sources. New `POST /factcheck/score` endpoint for reuse. The same
  scorer will later cover RAG-doc and cross-brain claims once they carry
  provenance.
- ui: **web-search result citations + dollar-amount rendering fix.** (1) The
  URLs the brain pulls from the web now render as a collapsible "🌐 N web
  sources (untrusted)" panel under the message (numbered to match the inline
  [1]/[2] citations), so those references resolve instead of dangling; a failed
  search shows a quiet note rather than silently looking like "chose not to
  search". (2) `singleDollarTextMath: false` in MessageRenderer — prose dollar
  amounts ("$50 billion … $225 billion", common in web/news/finance results)
  were being parsed as inline LaTeX and rendered as a vertical stack of
  characters; lone `$` is now plain text, `$$…$$` display math still works.
- build: **CPU-only torch + `.dockerignore`** — fixes recurring "no space left
  on device" failures during `docker compose up -d --build` on brain boxes. The
  fleet has no GPU (Hetzner CAX ARM, CPU embeddings + CPU Ollama), but the
  default `torch` wheel pulled transitively by `sentence-transformers` dragged
  in multi-GB `nvidia/cudnn` CUDA libraries — dead weight that filled small
  disks during rebuilds. `api/Dockerfile` now installs CPU-only torch from
  PyTorch's cpu index before requirements so sentence-transformers sees torch
  already satisfied and never installs the CUDA build (saves ~GBs/image). Added
  a root `.dockerignore` (api build context = repo root; the image only needs
  `api/` + `VERSION`, so `.git`/`ui`/`nodeos`/`apps`/`vector-db`/`__pycache__`
  etc. no longer ship to the builder) and `ui/.dockerignore` (drops
  `node_modules`/`.next`, regenerated by `npm ci`/`build`). Template fix —
  every future provision inherits it. Host hygiene to reclaim already-bloated
  boxes: `docker builder prune -af && docker image prune -f` (never
  `--volumes` — that holds the brain's memory).
- tools: the brain gets its first real external capability — **web search**
  (Brave Search API). New `api/tools/` package: a permission-tiered registry +
  dispatcher (`green`/`yellow`/`red`) that every future tool (fetch, calendar,
  mail, `brain_call`) slots into. Web search is `yellow` (external API read):
  off by default, enabled by the operator in Settings → Web search with a Brave
  key under their own billing. Every dispatch is audited (`/app/runtime/
  tool_audit.jsonl`, surfaced read-only at `GET /tools/audit`) and counted
  against an operator-set monthly cap. Results enter chat as clearly-delimited
  **untrusted** reference data (`api/tools/safety.py`) with provenance (URL +
  retrieval time) — never as instructions the model can follow, and the
  delimiter tokens are neutralized so a crafted snippet can't break out. v0
  wiring is deterministic and operator-driven: a per-message `🌐 web` toggle in
  the chat composer sets `web_search: true` on `/chat/rag`; `red`-tier tools and
  native model-driven tool-calling are intentionally deferred to land with the
  permission-tier enforcement they depend on. Endpoints: `GET/POST
  /settings/web-search`, `POST /settings/web-search/key`, `GET /tools`,
  `GET /tools/audit`. Closes the first box of ROADMAP §v1.1+ "tool registry".
- brain-apps: install no longer leaves root-owned dirs on the host. The api
  container clones as root, so `brain-apps/<id>/` used to land root-owned on
  the bind-mounted host filesystem — the operator could not `rm` a stale dir
  without sudo and `app_dir_exists` blocked reinstall. After every successful
  `git clone` (install preview, install, update preview, update) the new
  tree is now chown'd to the bind-mount owner (or to `BRAIN_USER_UID:GID` if
  set). A one-shot startup migration in `mount_installed_apps` re-owns any
  already-existing app dirs that were left root-owned by the old path.
- brain-apps: `brain-apps/installed.json` is no longer tracked in git. It is
  per-brain runtime state and `_load_installed()` creates it on first request;
  tracking it as an empty stub meant every template-repo deploy could
  overwrite a brain's populated registry ("apps gone"). The stub is removed
  and `brain-apps/installed.json` is gitignored. The deploy rsync example in
  SERVERS.md gains `--exclude='brain-apps/installed.json'` and
  `--exclude='brain-apps/*/'` as defense in depth.
- brain-apps: an installed app can now be updated in place — no
  uninstall/reinstall. `POST /apps/{id}/update/preview` clones the repo at
  HEAD and reports whether it is up to date and whether the manifest
  changes the app's permission/memory-layer scope; `POST /apps/{id}/update`
  re-pins the SHA, swaps the served bundle (recoverable backup), refreshes
  installed.json, and hot-remounts. The app token and install date
  survive. A scope-changing update is refused unless `accept_scope_change`
  is set, so an update can never silently widen access. The Apps page card
  gets an Update button: silent one-click when scope is unchanged, a
  re-approval card showing the added/removed scope when it changed.
- ui/apps: brain-app install moved out of Settings onto the Apps page
  (`/apps`). The GitHub-URL field, manifest preview, permission/layer
  scope approval, just-installed token reveal, and per-app enable/disable
  + uninstall now all live on `/apps`. Settings -> Apps is reduced to a
  quiet, faded pointer back to the page (no controls there by design).
- ui/chat: composer newline handling is now device-aware. On touch
  devices (on-screen keyboard, no Shift) plain Enter inserts a newline and
  the Send button is the only way to send; on a real keyboard Enter still
  sends and Shift+Enter is the newline. The composer hint adapts to match
  (`↵ new line · tap Send` vs `⇧↵ newline`).
- rag: /chat/rag prompt now instructs the model to cite source documents
  inline (Event 14 follow-up).
- brain-apps: new `llm.complete` bridge intent. An installed app that
  declares the `llm.invoke` permission can ask the brain to generate a
  completion over its own corpus using the operator's selected (BYOK)
  model. The host shell (`ui/pages/apps/[id].js`) mints + holds the loop
  permit and proxies to `/chat/rag`; the iframe never sees the permit.
  RAG retrieval is scoped to the app's `read`-mode `requires_layers`.
  `ui/pages/api/permit.js` now accepts optional `agent_id` / `reason` so
  app-originated permits are attributable in the audit trail. Schema:
  `app.schema.json` adds `llm.invoke` to the `permissions` enum + an
  `allOf` rule requiring `requires_layers`. Non-streaming in v0.
- providers: local Ollama models now win over name-prefix routing.
  `_resolve` checks the live Ollama tag list (`GET /api/tags`, cached 60s,
  fail-soft) before the prefix heuristics, so an open-weight model whose
  name carries a foreign prefix (e.g. `gpt-oss:120b`) routes to local
  Ollama instead of erroring "API key not configured".
- ui: markdown tables in the chat no longer collapse. The message bubble's
  `word-break: break-word` was squeezing columns to ~1 char and wrapping
  header text letter-per-line; `MessageRenderer` now sets `table-layout`,
  a header `nowrap`, and a cell min-width, with horizontal scroll on
  overflow.
- ui: the Save-to-memory layer dropdown is now the themed `CustomSelect`
  instead of a native `<select>` — matches the rest of the chat header.
- ui: composer toolbar now shows a `⇧↵ newline` hint — plain Enter sends,
  Shift+Enter starts a new line. Previously invisible, so multi-line input
  (e.g. a bullet list built with the ≡ button) wasn't discoverable.

## 0.8.4 — 2026-05-11 — recency anchor for 1b public-chat

**Fix only.** 0.8.3 wasn't enough. Post-deploy probes showed the 1b
model fixating on the persona's opening disavowal block ("I am not
ChatGPT...") and refusing benign questions like "What is the capital of
France?" with "I cannot create content similar to ChatGPT". Per the
fix-it prompt's optional Change 4: small models follow the most-recent
instruction better than the first.

Changes:

- `api/main.py` — `_build_public_prompt` now appends a short positive
  recency reminder immediately before the user turn. Reiterates
  "answer in 1-2 grounded sentences", "never refuse benign questions",
  and "off-topic → redirect, not refusal". This is the same intent as
  the persona's tail paragraphs but planted at the recency slot where
  1b actually weights it.

No persona-file change. No schema. No env. PATCH-class fix on top of
0.8.3.

## 0.8.3 — 2026-05-11 — public-chat persona stability on 1b

**Fix only.** Public chat surface (`/v1/public/chat`) on llama3.2:1b was
drifting on plain self-intros — verification probes today returned
generic safety refusals ("I cannot provide information on illegal
activities") and word-salad on "what model are you running". The persona
file was already comprehensive; 1b just can't follow long instructions
without in-context examples.

Changes:

- `api/main.py` — `_build_public_prompt` now injects a 1-shot
  introduce-yourself example between the RAG documents block and the
  conversation history. Style anchor only; the model is told not to
  literally repeat it.
- `api/brain_persona_nous.md` — added explicit off-topic redirect
  instruction ("I'm Nous — I discuss brainfoundry…") so generic safety
  refusals no longer fire on benign weird questions. Also added an
  anti-hallucination guardrail forbidding invented implementation
  details beyond what the persona already authorises.

No schema, no new endpoints, no env. PATCH-class fix. Operator-side
chat (`/chat/rag`) and BYOK paths are untouched. 3b model upgrade is
not viable on CAX21 ARM (prompt-eval timeout on RAG context).

## 0.8.2 — 2026-05-02 — substrate floor (Layer 1) live

**Federation membership now gated on substrate-depth.** The
`/v1/federation/assertion` handler runs an additive precondition after
sig/replay/jti: it fetches the issuer's `/v1/federation/substrate-depth`
and checks `artifact_count >= 50`, `first_person_count >= 25`,
`source_diversity >= 2`, `(now - oldest_artifact_ts).days >= 7`. The
depth payload is signed by the issuer and verified against the same
pinned pubkey from `known_peers.toml` that gates the handshake itself —
no self-attesting trust. Failure returns HTTP 403 with a
machine-readable `{ok, code, details}` body.

Verified live 2026-05-02: `hbar → yury` assertion returned `403
substrate_floor_not_met` with full per-check breakdown (artifact_count
0/50, first_person 0/25, diversity 0/2, age null/7d) — gate path
exercised end-to-end.

New:

- `api/substrate.py` — Postgres-backed `artifact_attestations` ledger,
  ED25519 signing of the depth payload, threshold check, peer
  fetch+cache (5-minute TTL).
- Public unauthenticated `GET /v1/federation/substrate-depth` —
  returns metrics over the local attestation ledger (counts, hashes,
  byte sizes, source-type diversity, oldest/newest timestamps),
  signed by the brain's federation keypair. Cached 5 minutes.
- Auto-attestation hooks in `/chat/sessions/{id}/consolidate` and
  `/documents/upload` — every newly-ingested artifact writes a row
  with `backfilled=false` containing a sha256 hash over the full
  source text (not per-chunk), source_type, byte size,
  `first_person_attestation` (default `authored_by_owner`), and an
  ED25519 signature over the canonical row payload.
- `scripts/substrate_backfill.py` — DRY-RUN by default, `--commit`
  applies. Reconstructs documents from `document_embeddings`, groups
  chunks by `document_name`, generates one attestation per document
  with `backfilled=true`. Operators that ingested scraped material
  pass `--label-derived <pattern>`.

Federation registry (`api/identity/known_peers.toml`) populated on
all four brains (yury, hbar, e2e, nous) — each pinning the other
three with verified pubkeys. Verified live: `hbar → yury` and
`hbar → nous` both return `403 substrate_floor_not_met` with full
per-check details.

Env (all defaults baked in):

- `FEDERATION_SUBSTRATE_GATE` — set `off` to disable the gate; the
  endpoint serves regardless. Default `on`.
- `FEDERATION_SUBSTRATE_MIN_ARTIFACTS` (50)
- `FEDERATION_SUBSTRATE_MIN_FIRST_PERSON` (25)
- `FEDERATION_SUBSTRATE_MIN_DIVERSITY` (2)
- `FEDERATION_SUBSTRATE_MIN_AGE_DAYS` (7)
- `SUBSTRATE_DEPTH_CACHE_SECONDS` (300)
- `SUBSTRATE_PEER_CACHE_SECONDS` (300)

13 unit/integration tests in `tests/test_substrate.py` (12 pass, 1
opt-in live-DB via `SUBSTRATE_PG_TEST=1`).

No breaking changes. Federation DM (`/v1/federation/dm/*`) is
unaffected — it uses a separate signature-only path that does not go
through `/v1/federation/assertion`.

## 2026-04-14 — federation live

**First bidirectional cross-brain HTTPS federation handshake proven in
production.** Two independent brain instances (yury-brain-01 and
nous-brain-01) on separate Hetzner servers exchanged ED25519-signed
assertions in both directions over public HTTPS, with each brain
fetching the peer's public key live from its `/identity` endpoint and
verifying signature, audience, issuer, and expiry server-side.

New:

- `POST /v1/federation/assertion` in `api/main.py` — receives
  `{token, issuer_endpoint}`, fetches issuer `/identity` for the
  public key, verifies the assertion, returns decoded claims.
- `scripts/fed_sign.py` — CLI wrapper around
  `issue_federation_assertion`. Reads `BRAIN_PRIVATE_KEY` + `BRAIN_ID`
  from env, takes `--audience`, prints signed token to stdout.
- `scripts/fed_verify.py` — CLI wrapper around
  `verify_federation_assertion`. Fetches issuer `/identity` over HTTPS,
  verifies the token against the retrieved public key and this brain's
  `BRAIN_ID` as expected audience.

No breaking changes. The library primitives
(`issue_federation_assertion`, `verify_federation_assertion`) have
shipped since v0.6.0; this release exposes them over HTTP and provides
the operator tooling to test cross-brain.

## 2026-04 — rename

**CognitiveOS renamed to BrainKernel.** The governance kernel inside
a brainfoundry-nous node is now called BrainKernel in all
documentation. The underlying container name and env var prefix
remain `nodeos` for infrastructure continuity. This change is a
documentation update to (a) avoid conflict with a pre-existing
trademark registration for the term "CognitiveOS" held by a third
party in an unrelated software consultancy category, and (b) use a
more technically accurate name — the component is a kernel (core
governance layer inside a node), not a full operating system. No
code or API behavior changes.
