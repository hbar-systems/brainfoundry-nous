"""cc_ask_operator: "Ask <operator> to ..." is a press that reaches the operator (ASK-OPERATOR-1, 2026-12-22).

hbar 2026-12-22, on the private brain tile of the sign-in screen: "ask hbar to turn it on should be the
link/tunnel to the msg hbar". A member is never told to go find the operator: every "ask <operator>"
sentence in a member's console is a button that sends the ask and says it was sent.

The door. POST /cc/ask-operator {"kind": "<kind>"} on the member's own bridge (operator token: only
through the member's console login). No free text: the kind picks fixed words, and the bridge adds the
member's handle and the one action that grants it. The ask travels the signed help door the console
already has (api/federation_help.py, MEMBERS-14): the bridge calls its own brain's POST /v1/help/ask with
the brain's key, the brain signs a help.request to its pinned helper brain, and on the operator's brain it
lands in Federation, Help as one card: who asks, what, the command that grants it, an answer box. No new
secret, no new record kind (the operator's brain takes it without an update), every check of the record
door in place. A brain with no helper set or pinned cannot send: the door says so in one sentence.

One open ask per kind per member: a second press while the first is unanswered (and the thing is still
not on) returns the first ask, sends nothing. The asks are kept in the bridge's state dir (asks.json), so
"Asked" survives a reload; they clear by themselves when the thing is on, or when the operator answered.

GET /cc/ask-operator -> {"name", "ready", "message", "asks": {kind: {"rid","at","delivered","answered"}}}.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

# kind -> (what the member wants, in the operator's words; the grant, {member} and {user} filled in)
KINDS = {
    "private-on": ("turn on the private brain (an open model on the box, no account)",
                   "printf 1 | BRIDGE_USER={user} bash scripts/cc/set-env.sh CC_PRIVATE && sudo systemctl restart {unit}"),
    "codex-install": ("install Codex, so they can sign in with ChatGPT",
                      "{codex_install}"),
}
SCREEN = "/cc"
PREFIX = "ASK "   # the first word of every ask's words: how the bridge finds its own asks in help status


def words(kind: str, member: str, brain: str = "", codex_install: str = "") -> str:
    """The fixed sentence the operator gets. Nothing the member typed, nothing from their files."""
    what, grant = KINDS[kind]
    who = member or brain or "this brain"
    user = f"{member}-cc" if member else "cc"
    unit = f"cc-bridge-{member}" if member else "cc-bridge"
    grant = grant.format(user=user, unit=unit, codex_install=codex_install or "bash scripts/cc/install-codex.sh" + (f" {member}" if member else ""))
    return (f"{PREFIX}{kind} from {who}: please {what}.\n"
            f"To grant it, on their box: {grant}\n"
            f"Then answer here (\"on\"). Their screen shows it by itself; they were told they will see it there.")


def pressed(kind: str) -> list[str]:
    return [f"ask:{kind}"]


class Asks:
    """The member's open asks, one per kind, in <state>/asks.json: {kind: {"rid", "at", "delivered"}}."""

    def __init__(self, path: Path):
        self.path = Path(path)

    def load(self) -> dict:
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
            return d if isinstance(d, dict) else {}
        except Exception:
            return {}

    def save(self, d: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps(d, indent=1), encoding="utf-8")
        tmp.replace(self.path)


def _answered(help_status: dict | None) -> dict:
    """rid -> answer words, for the asks the helper answered."""
    out = {}
    for a in (help_status or {}).get("asked") or []:
        if isinstance(a, dict) and a.get("answer") and str(a.get("words") or "").startswith(PREFIX):
            out[a.get("rid")] = a["answer"].get("words") if isinstance(a["answer"], dict) else ""
    return out


def state(asks: Asks, help_status: dict | None, done: dict) -> dict:
    """What the console shows. `done` is {kind: bool}: the thing is on already (the ask is over)."""
    d, changed = asks.load(), False
    answered = _answered(help_status)
    out = {}
    for kind, a in list(d.items()):
        if kind not in KINDS or not isinstance(a, dict) or done.get(kind):
            d.pop(kind, None); changed = True
            continue
        if a.get("rid") in answered:
            a = dict(a, answered=True, answer=answered[a["rid"]])
        out[kind] = {"rid": a.get("rid"), "at": a.get("at"), "delivered": bool(a.get("delivered")),
                     "answered": bool(a.get("answered")), "answer": a.get("answer")}
    if changed:
        asks.save(d)
    hs = help_status or {}
    return {"name": hs.get("name"), "ready": bool(hs.get("ready")), "message": hs.get("message"),
            "reached": help_status is not None, "asks": out, "kinds": sorted(KINDS)}


def ask(asks: Asks, kind: str, *, member: str, brain: str, done: dict, help_status: dict | None,
        send, codex_install: str = "", now=time.time) -> tuple[int, dict]:
    """Send one ask of this kind, unless one is open. `send(body)` posts to the brain's /v1/help/ask and
    returns (ok, dict). Returns (http status, body) for the bridge to send."""
    if kind not in KINDS:
        return 400, {"ok": False, "error": f"unknown kind; one of {', '.join(sorted(KINDS))}"}
    if done.get(kind):
        return 409, {"ok": False, "error": "it is on already", "on": True}
    d = asks.load()
    open_ = d.get(kind)
    if isinstance(open_, dict) and open_.get("rid") and open_.get("rid") not in _answered(help_status):
        return 200, {"ok": True, "already": True, "ask": open_}
    if help_status is not None and not help_status.get("ready"):
        return 409, {"ok": False, "error": help_status.get("message") or "no helper brain is set on this brain"}
    ok, r = send({"screen": SCREEN, "pressed": pressed(kind),
                  "words": words(kind, member, brain, codex_install), "lang": "en"})
    if not ok:
        return 502, {"ok": False, "error": (r or {}).get("error") or (r or {}).get("detail") or "the brain did not send the ask"}
    a = {"rid": r.get("rid"), "at": int(now()), "delivered": "receipt" in r}
    d[kind] = a
    asks.save(d)
    return 200, {"ok": True, "ask": a}
