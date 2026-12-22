---
created: 2026-12-22
job: FIRST-RUN-2 (item 6, "our Dot")
---

# The companion: one thread that writes first

hbar, 2026-12-22, on ChatGPT's "Dot" (a standing thread that found that his paper's code link gives 404 to a signed-out reader): our building blocks (watch, nightly, steward) exist, but nothing shows them as one voice in one place. This is that place.

## What the person sees

- On the quiet home, above everything else: the companion's pin. At rest, its name and **Open**. Nothing else on a quiet day.
- The name is the brain's own name (its identity's display name, else `BRAIN_NAME`, else `BRAIN_ID`, else "Dot"). Press the name to rename it; the thread in the list is renamed with it.
- On a day with findings: "2 things to fix today", each with its title and the fault in one or two sentences. Press one: where it is, **the fix, ready to paste**, and three buttons: **Copy the fix**, **Make it a task** (onto the brain's task list, `/tasks`), **Make it a proposal** (a turn in the companion's thread asks the reasoner for a proposal; its card is the usual Allow or Refuse, and nothing changes before that yes).
- The thread itself (Open) holds the day's message, written by the brain before the person said anything.
- The same message reaches Telegram (when the phone is paired): the faults, the fixes, the thread's link and one **Task:** press per finding (the press goes on in the companion's thread through TG-CHOICES-1's reply path). It counts in `/notify`'s 10 lines an hour.

## The rules

1. **Only real faults, each with its fix.** A finding without a non-empty fix, without a title or fault, or from a source other than `watch`, `nightly`, `steward` or `documents` is refused (400).
2. **At most three a day.** One message carries what is due; findings beyond three wait for the next day, oldest first. The day's message goes from `CC_DOT_HOUR` (default 9, the box's local time).
3. **Silence when nothing is real.** No message, no ping, no "all good".
4. **Never twice.** The same key is refused while it waits and for 30 days after it was said.

## Where findings come from

- `POST /cc/dot/finding {source, key, title, fault, fix, where}` (on the box, straight to the bridge: `/dot/finding`, like `/notify`): the box watch, the nightly pass and the setup steward post here. The caller rule is `/notify`'s: the console, the ask token (`cc-job`), or a direct call on the box from this brain's own users.

  ```
  curl -s -X POST http://127.0.0.1:7682/dot/finding -H 'Content-Type: application/json' \
    -d '{"source": "nightly", "key": "papers-page-2025", "title": "Papers page links only the 2025 draft", "fault": "The December preprint is missing above it.", "fix": "- Classical Regularization in VQE (preprint, December 2026)\n- Earlier working draft (2025)"}'
  ```

- **Their own documents: dead links** (built here, no model call). Once a day the bridge asks Knowledge (`/documents/search`, three queries for addresses, local-only chunks never asked for), takes at most 30 distinct web addresses, and asks each as an anonymous reader (HEAD, GET when HEAD is refused, 6 s each, no cookies, no key). A 404 or 410 becomes a finding whose fix is the line from the document with the address marked; a GitHub or GitLab address gets "private repository on <day>; publish a snapshot of the code and data the text cites, then put its address here". Addresses on this box, a LAN, the tailnet or `.local` are never fetched. No answer is not a finding. Each fetched host learns that someone opened that address; `CC_DOT_LINKS=0` turns the check off.

## Routes (the bridge, DOT block in cc-bridge.py)

| route | who | what |
|---|---|---|
| `GET /cc/dot` | console | name, thread, today's findings with their state, how many wait |
| `POST /cc/dot/finding` | console, ask token, this brain's programs | a finding in (400 refused, 409 duplicate) |
| `POST /cc/dot/name {name}` | console | rename (1 to 40 letters, marks dropped) |
| `POST /cc/dot/act {id, as}` | console | `task` (200) or `proposal` (202, the turn runs in the thread) |
| `POST /cc/dot/run` | console | the day's pass now, ignoring the hour (for a first look and for tests) |

Store: `~/.cc-bridge/dot.json`, mode 600 (name, thread, findings, the 30-day keys, the day lists). The thread is a brain chat session in the thread list with `via: dot`, `pinned`, `dot`. Pass every 10 minutes (`_dot_loop`). Off: `CC_DOT=0`.

Code: `scripts/cc/cc_dot.py` (pure, standard library), the DOT block in `scripts/cc/cc-bridge.py`, `ui/components/DotThread.js`, words en and ru in `ui/lib/dot.js`, mounted first on the quiet home in `ui/pages/cc.js`. Tests: `tests/test_dot.py` (pure rules, the routes on a served bridge, the pass into a pinned thread, Telegram text and presses, task and proposal, the link check against a local stand-in web server; never the internet).

## Not verified

- A real phone: the Telegram message and its Task presses were checked against a stand-in, not a paired chat.
- The link check on a real brain's Knowledge: the search queries find chunks with addresses on synthetic data only; a document whose addresses never rank in those three searches is not checked.
- The watch, nightly and steward producers on the operator's side do not post findings yet: the door is here, each of them needs one `curl` line where it already finds a fault with a fix.
- The pin was rendered from the real component (static, React 18, dark and paper themes, 390 and 1440), not in a running console build.
