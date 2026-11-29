created: 2026-11-29

# The member brain standard (FOUNDRY-1)

One page for a brain made for a friend or a member: what it is, the line from order to first answer, what is checked, its limits, the cautions it carries, and the maintenance clause.
The detail lives in the pages linked from each section; this page is the order they are read in.

## 1. What a member brain is

- One person, one brain: their own stack (api, ui, nodeos, public chat, postgres, redis), their own Unix users (`<m>-cc` for the bridge, `<m>-hands` for the reasoner), their own port block. Several brains may share a box; no two people ever share a brain. [MULTI_INSTANCE.md](MULTI_INSTANCE.md)
- Their reasoner is their own seat (their Claude or ChatGPT subscription), signed in from their own console. The operator never holds it. When the operator hands out an API key instead, it carries a provider spend limit. [MEMBER_LIMITS.md](MEMBER_LIMITS.md), Spend
- Ready means theirs: the member opens it, and their daily work is the first thing they can press, easier than what they did before. A green update, a sign-in or a health check never makes a brain ready on its own. [MEMBER_READY.md](MEMBER_READY.md)
- Their persona, layout and start page live outside git and survive every update.

## 2. The line, from order to first answer

| # | step | who | how | checked by |
|---|---|---|---|---|
| 1 | room on a box | operator | `member_limits.py check --plan --add 1` says the box holds one more; otherwise a new box (money: the operator's word) | the check's exit code |
| 2 | the brain | operator | `add-member.sh <m> <n> --dry-run`, then `--apply` (users, checkout, `.env` 600, override with limits, units in `brain-<m>.slice`, Update door, cron.deny, the terminal door on a unix socket) | member-ready items 1, 2 |
| 3 | the doors | operator | the Caddy block add-member prints: console behind its login, the import token paths open, DNS for both names | member-ready item 9 |
| 4 | from the record | operator | persona from the interview record, both copies (api and console); start page from the record, three rooms of their work, three starts each; the five cautions (section 5) | items 3, 5, 6; the cautions check |
| 5 | the isolation check | operator | the box's read-only isolation run: no cross-member reads, no docker socket, no shared network, only 22/80/443 public, every `.env` and `.env.bak*` owner-only | its FAIL count is 0 |
| 6 | the gift | operator | one message with the link, the sign-in step in their language, and one question from the gap in their record; never a password in the same message | the person has the link |
| 7 | their seat | member | sign in their Claude or ChatGPT on the first page | item 7 |
| 8 | their past | member | the one line on their computer, then "Bring these"; chat exports from every AI; Codex and Claude Code history | items 8, 10, 12 |
| 9 | their map | member | "Looks right" on the map of their areas | item 14 |
| 10 | the first answer | member | a question about their own work, answered from their own material | items 11, 13 |

Steps 7 to 10 are the four things only the person does. The setup period (section 6) carries everything else between them. [first-use.md](first-use.md), [IMPORT.md](IMPORT.md), [STEWARD.md](STEWARD.md)

## 3. What is checked, and when

| check | what | when | writes |
|---|---|---|---|
| `member-ready.sh [--no-turn] <m> <lang>` | the 14 items of MEMBER_READY.md | before a sitting, nightly by the operator's keeper | nothing |
| `member_limits.py check` | every tenant has a memory ceiling, CPU limit, process limit and job cap; the box holds the reservations and the disk quotas | after any member is added or changed | nothing |
| `member_limits.py disk --write-share` | each member's disk against 15 GB, the root disk keeps 10 percent | hourly timer | `disk_share.json` (numbers only) |
| the isolation run | cross reads, sudo, groups, sockets, networks, public ports, hidepid, nosuid, terminal doors, `.env` backups | after any box change | nothing |
| a render at 1440 and 390 | the first screen read as the member would | before the gift | nothing |

## 4. Limits

Each member gets the default profile (numbers in [MEMBER_LIMITS.md](MEMBER_LIMITS.md), one source: `scripts/member_limits.py`):

| what | limit | enforced by |
|---|---|---|
| memory | 6912M ceiling, 1536M kept, per tenant | container `mem_limit`, slice `MemoryMax` |
| CPU | 5.5 CPUs at most, never over 75 percent of the box | container `cpus`, slice `CPUQuota` |
| processes | 2240 per tenant | `pids_limit`, slice `TasksMax` |
| jobs at once | 3 | `CC_MAX_JOBS` in `/etc/brainfoundry/limits-<m>.env` |
| spend | none when they pay their own seat; the key's provider cap otherwise | `CC_SPEND_CAP_EUR`, the provider |
| disk | 15 GB measured, alarm over it | the hourly disk check |
| one bring-in | 8 GB on a shared box, never more than what is left of the share; 25 MB per file, 200 MB per audio file | `laptop_survey.py` |
| logs | 20m x 5 per container | `BRAIN_LOG_MAX_SIZE`, `_FILE` (applied when a container is recreated) |
| cron and at | none for `<m>-cc`, `<m>-hands` | `/etc/cron.deny`, `/etc/at.deny` |

A member added before a limit existed gets it only from the box's apply step; the limits check names every tenant that lacks one.

## 5. Cautions every brain carries

Written into the persona from the start, in the member's language. The persona is the member's text: on a running brain these lines are proposals the member accepts.

1. **Patient and health data** (members in medicine): never taken in; if pasted, said so, not kept.
2. **Other people's data** (everyone): messages, photos and documents about others are used only for the member's own work; nothing said in confidence is kept.
3. **Work data** (members with an employer or clients): an employer's or client's material stays out unless the member says it is allowed.
4. **Money** (everyone): the brain never pays, buys, subscribes or moves money; it names the cost of a step before suggesting it.
5. **Facts** (everyone): it says when it is not sure and names its sources.

The brain itself never sends, posts or spends without the member's press (permit cards), never puts a password in a message, and keeps the member's past on their own box.

## 6. Maintenance: the setup period and clause 7a

Two different permissions, both the member's own:

- **The setup period** (until the move-in is finished, at most 72 hours): a helper key the member mints with one press, scoped to counts, copies, reading in what they chose and test questions. [STEWARD.md](STEWARD.md)
- **Clause 7a, technical maintenance** (optional, a tick in the service agreement): a maintenance agent run by the provider may look after the technical side of the brain at any time without asking each time: version and updates, services and settings, sign-in state, imports in progress, errors and logs, and the readiness check. It works through the maintenance door on the brain's server; every action is written to the brain's audit log. It does not read what is inside documents, chats or answers, never sends anything anywhere, never uses it for anyone else or for training, and stops when the member unticks the box or ends the agreement. Login, password and anything the member has written stay with the member.

Without the tick, the operator's keeper gives that brain only its own Update door and read-only checks; a restart or an import resume stays a person's step.

## 7. When a member leaves

Remove, export, rotate, incident: [MEMBER_LIFECYCLE.md](MEMBER_LIFECYCLE.md).
