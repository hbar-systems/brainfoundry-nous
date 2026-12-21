"""The "/" list (SEATS-2, 2026-12-21): what the seat answering this thread offers, one line each.

hbar 2026-12-21, verbatim: "most of the stuff already exists since we're using Claude code and we layer the UI on top
of it. Essentially, we should surface Claude code to terminal offers such that it can be offered now here through the
UI similarly what is offered in codex".

Typing "/" in the composer opens this list for the current seat: searchable, a line of what each does. A seat that
does not support a command does not show it. Three kinds:

- "console": the page does it itself (new thread, stop, switch seat, open a pane...). Every seat, unless `seats` says.
- "seat":    the seat's own command, run by the bridge on the thread's session without the brain's prompt around it
             (POST /cc/seat-command). Claude's are the ones that answered under `claude -p --resume` on 2026-12-21
             (CLI 2.1.325, measured in the SEATS-2 report): /context, /usage, /compact, /recap, /mcp, /goal,
             /output-style. Those that answered "isn't available in this environment" (/memory /skills /diff /status
             /hooks /tasks /rewind /btw /plan /export /permissions /branch /fork /copy /statusline) are not offered as
             seat commands; the ones the console can do another way are console commands below (plan, effort).
- "thread":  a setting held on the thread for its next turns (effort, plan), passed as the seat's own flag
             (claude --effort / --permission-mode plan; codex -c model_reasoning_effort=...). Plan mode is stricter
             than any posture, so the gate never loosens.
- "skill":   the hands' installed Claude skills (~/.claude/skills/<name>/SKILL.md), sent to the reasoner as typed.

Pure: the bridge passes the skill list it read as the hands user. Never a command line from here.
"""
from __future__ import annotations

import re

SEATS = ("claude", "codex", "local")
EFFORT = {"claude": ("low", "medium", "high", "xhigh", "max"),
          "codex": ("low", "medium", "high", "xhigh", "max")}
SEAT_COMMANDS = {"claude": ("context", "usage", "compact", "recap", "mcp", "goal", "output-style")}
ARG_OK = re.compile(r"^[^\n\r`$;|&<>]{0,300}$")    # an argument to a seat command: one plain line

# c, what it does, kind, seats (None = every seat), the words that also find it
_BASE = [
    ("/new", "start a new thread", "console", None, "clear reset fresh"),
    ("/stop", "stop the answer in progress; everything up to here stays (Esc does the same)", "console", None, "cancel interrupt"),
    ("/model", "who answers and on which model: alone it lists them; /model opus, codex, open, gpt-6", "console", None, "seat switch"),
    ("/seat", "the seat on its default model: /seat claude, codex or local", "console", None, "switch"),
    ("/effort", "how hard this thread thinks from its next turn: low, medium, high, xhigh, max; /effort default", "thread", ("claude", "codex"), "thinking reasoning think harder"),
    ("/plan", "plan first: the next turns read and plan, change nothing; /plan off to build", "thread", ("claude",), "plan mode read only"),
    ("/context", "how full this thread's memory is, by kind (Claude's own count)", "seat", ("claude",), "tokens window"),
    ("/compact", "shorten this thread to a summary so it can go on longer; /compact <what to keep>", "seat", ("claude",), "summarize summarise shrink"),
    ("/recap", "one short summary of this thread so far", "seat", ("claude",), "summary where were we"),
    ("/usage", "the plan's weekly use and what drives it (Claude's own count)", "seat", ("claude",), "cost limits spend tokens"),
    ("/goal", "keep going across turns until a condition holds: /goal <condition>, /goal clear", "seat", ("claude",), "until loop"),
    ("/mcp", "which connected tool servers this seat sees", "seat", ("claude",), "tools servers connectors"),
    ("/output-style", "list or switch how answers are written: /output-style <name>", "seat", ("claude",), "style tone"),
    ("/posture", "own-box actions: cards (every edit asks), auto (the classifier decides), judged", "console", ("claude", "codex"), "permissions allow mode"),
    ("/jobs", "what runs on the box now", "console", None, "background running tasks agents"),
    ("/threads", "the earlier conversations", "console", None, "resume history find"),
    ("/files", "open the files pane: what the brain made, what you gave it", "console", None, "attach diff"),
    ("/file", "/file <path> [where]: move an artifact from out/ or in/ into the world and commit (no push)", "console", ("claude", "codex"), "save"),
    ("/pane", "open a page beside the chat: /pane /graph", "console", None, "open"),
    ("/guide", "the guide and the tutorial beside the chat", "console", None, "help tutorial"),
    ("/talk", "speak instead of typing; /talk free on|off for hands-free", "console", None, "voice dictate mic"),
    ("/voice", "read answers aloud: /voice on, off, list, <name>", "console", None, "speak tts"),
    ("/thoughts", "just thoughts: what you say is filed to the memo tape, not acted on", "console", None, "memo"),
    ("/help", "this list", "console", None, "commands"),
]


def _item(c, d, kind, seats, words=""):
    return {"c": c, "d": d, "kind": kind, "seats": list(seats) if seats else list(SEATS), "words": words}


def parse_skill(text: str, folder: str) -> dict | None:
    """{"name","description"} from a SKILL.md's front matter; None when it is not user-invocable or has no name."""
    m = re.match(r"(?s)^---\s*\n(.*?)\n---", text or "")
    if not m:
        return None
    fm = m.group(1)

    def field(k):
        mm = re.search(rf"(?m)^{k}:\s*(.+)$", fm)
        return mm.group(1).strip().strip("\"'") if mm else ""
    if field("user-invocable").lower() == "false":
        return None
    name = field("name") or folder
    if not re.fullmatch(r"[a-z0-9][a-z0-9:_-]{0,48}", name):
        return None
    desc = field("description")
    if desc in (">", "|", ">-", "|-"):
        rest = fm[fm.index("description:"):].splitlines()[1:]
        desc = " ".join(x.strip() for x in rest if x.startswith((" ", "\t")))[:400]
    return {"name": name, "description": desc}


def first_sentence(s: str, cap: int = 110) -> str:
    s = re.sub(r"\s+", " ", s or "").strip()
    m = re.match(r"(.+?[.!?])(\s|$)", s)
    s = m.group(1) if m else s
    return s if len(s) <= cap else s[: cap - 1].rstrip() + "…"


def catalog(seat: str, skills: list[dict] | None = None) -> list[dict]:
    """The list for one seat, in order: console and thread first, then the seat's own, then its skills."""
    seat = seat if seat in SEATS else "claude"
    out = [_item(*row) for row in _BASE]
    out = [x for x in out if seat in x["seats"]]
    have = {x["c"] for x in out}
    if seat == "claude":
        for s in sorted(skills or [], key=lambda x: x["name"]):
            c = "/" + s["name"]
            if c in have:
                continue
            have.add(c)
            out.append(_item(c, first_sentence(s.get("description") or "an installed skill"), "skill", ("claude",), "skill"))
    return out


def search(items: list[dict], q: str) -> list[dict]:
    """The page's filter, here too for tests: the command's start first, then a word in it, then its line."""
    q = (q or "").lower().lstrip("/").strip()
    if not q:
        return list(items)
    a = [x for x in items if x["c"][1:].startswith(q)]
    b = [x for x in items if x not in a and q in x["c"]]
    c = [x for x in items if x not in a and x not in b and (q in x["d"].lower() or q in x.get("words", ""))]
    return a + b + c


def effort_ok(seat: str, level: str) -> bool:
    return level in EFFORT.get(seat, ())


def seat_command(seat: str, text: str) -> tuple[str, str] | None:
    """("compact", "keep the plan") for a seat command this seat runs headless, else None."""
    m = re.fullmatch(r"/([a-z][a-z-]{1,20})(?:\s+(.*))?", (text or "").strip(), re.S)
    if not m or m.group(1) not in SEAT_COMMANDS.get(seat, ()):
        return None
    arg = (m.group(2) or "").strip()
    if not ARG_OK.match(arg):
        return None
    return m.group(1), arg


def claude_flags(entry: dict | None) -> list[str]:
    """The thread's held settings as Claude CLI flags: --effort <level>; plan mode is returned separately."""
    e = ((entry or {}).get("effort") or {}).get("claude")
    return ["--effort", e] if isinstance(e, str) and effort_ok("claude", e) else []


def codex_overrides(entry: dict | None) -> list[str]:
    e = ((entry or {}).get("effort") or {}).get("codex")
    return ["-c", f'model_reasoning_effort="{e}"'] if isinstance(e, str) and effort_ok("codex", e) else []


def plan_on(entry: dict | None) -> bool:
    return bool((entry or {}).get("plan"))


def hold_effort(entry: dict, seat: str, level: str) -> dict:
    eff = dict(entry.get("effort") or {})
    if level in ("", "default", "auto"):
        eff.pop(seat, None)
    elif effort_ok(seat, level):
        eff[seat] = level
    else:
        raise ValueError(f"effort is one of {', '.join(EFFORT.get(seat, ())) or 'nothing on this seat'}")
    if eff:
        entry["effort"] = eff
    else:
        entry.pop("effort", None)
    return entry


def at_rest(entry: dict | None, seat: str, usage: dict | None, running: int) -> list[str]:
    """The few words beside the seat at rest: context used, effort and plan when held, running work. Nothing when
    there is nothing to say. usage: {"used": tokens in the last call, "window": the model's window}."""
    words = []
    u = usage or {}
    if u.get("used") and u.get("window"):
        words.append(f"{round(100 * u['used'] / u['window'])}% context")
    e = ((entry or {}).get("effort") or {}).get(seat)
    if e:
        words.append(f"effort {e}")
    if seat == "claude" and plan_on(entry):
        words.append("plan")
    if running:
        words.append(f"{running} running")
    return words
