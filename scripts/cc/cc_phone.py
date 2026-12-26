"""Answer from the phone with one press (TG-CHOICES-1, 2026-12-22).

hbar 2026-12-22: "add more interactivity via telegram, example choosing choices you offer; say if an autonomous
process pauses for a time, i can respond on the go."

Pure parts, no Telegram calls and no bridge state: cc-bridge.py does the sending and the presses.

1. split(reply): an answer's text without the page's blocks (<choices>, <tree>, <steer>, <pane>, <proposal>,
   <box-proposal>, <layout>, <profile>), and what each block offers, read the same way the page reads it
   (ui/lib/choices.js clean, ui/lib/steer.js cleanSteer, ui/lib/tree.js states).
2. Keys: a Telegram button carries 64 bytes, so each button holds a short random key; the press looks the key up.
   All buttons of one message share a group: one press spends the group, so a second press on the same message
   is "old". Keys live in memory: a bridge restart makes every old button "old", never a wrong action.
3. Asked: the pings already sent (a job that needs him, a card, an answer that waits), kept on disk so one ask
   reaches the phone once, across restarts.
4. security_gate(text): sudo, pushes, deletes, public copy and Update keep their yes on the page; the phone only
   links there.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import threading
import time
from pathlib import Path

MAX_CHOICES = 4                 # ui/lib/choices.js MAX_CHOICES
MAX_STEERS = 4                  # ui/lib/steer.js MAX_STEERS
MAX_TREE_BUTTONS = 4
BUTTON_TEXT = 60
KEY_TTL = 7 * 24 * 3600
KEYS_MAX = 600
ASKED_MAX = 800

_CHOICES = re.compile(r"<choices>\s*(.*?)\s*</choices>", re.S)
_TREE = re.compile(r"<tree>\s*(\{.*?\})\s*</tree>", re.S)
_STEER = re.compile(r"<steer>\s*(\{.*?\})\s*</steer>", re.S)
_PANE = re.compile(r"<pane>\s*([^<\s]*)\s*</pane>")
_PROPOSAL = re.compile(r"<proposal>.*?</proposal>", re.S)
_OTHER = re.compile(r"<box-proposal>.*?</box-proposal>|<layout>.*?</layout>|<profile>.*?</profile>|<!--pane:[^>]*-->", re.S)
_OPEN = re.compile(r"<(?:choices|tree|steer|pane|proposal|box-proposal|layout|profile)>(?![\s\S]*</)[\s\S]*$")
_SYSTEM_ID = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")     # cc_systems.ID_RE
TREE_STATES = ("done", "yours", "running", "scheduled", "later", "blocked", "killed")


def clean_choice(c) -> dict | None:
    """ui/lib/choices.js clean(): label, send, mode reply|agent, p 1..99 (a 0..1 share is read as a percentage)."""
    if not isinstance(c, dict):
        return None
    label = " ".join(str(c.get("label") or "").split())[:80]
    send = str(c.get("send") or c.get("label") or "").strip()[:2000]
    if not label or not send:
        return None
    out = {"label": label, "send": send, "mode": "agent" if c.get("mode") == "agent" else "reply"}
    try:
        p = float(c.get("p"))
    except (TypeError, ValueError):
        p = 0
    if p == p and p > 0:          # not NaN
        if p <= 1:
            p *= 100
        out["p"] = int(min(99, max(1, round(p))))
    return out


def _steer(raw: str) -> dict | None:
    try:
        o = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(o, dict):
        return None
    system = str(o.get("system") or "").strip().lower()
    say = str(o.get("say") or "").replace("\r", "").strip()
    if not _SYSTEM_ID.match(system) or not say or len(say) > 4000:
        return None
    return {"system": system, "say": say}


def _tree(raw: str) -> dict | None:
    try:
        o = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(o, dict):
        return None
    counts: dict = {}
    yours: list = []

    def walk(nodes, depth=0):
        if depth > 8 or not isinstance(nodes, list):
            return
        for n in nodes[:200]:
            if not isinstance(n, dict):
                continue
            st = str(n.get("state") or "").strip().lower()
            if st in TREE_STATES:
                counts[st] = counts.get(st, 0) + 1
            label = " ".join(str(n.get("label") or "").split())[:80]
            ask = str(n.get("ask") or "").strip()[:2000]
            if st == "yours" and label:
                yours.append({"label": label, "send": ask or label, "mode": "reply"})
            walk(n.get("children"), depth + 1)
    walk(o.get("nodes"))
    return {"title": " ".join(str(o.get("title") or "").split())[:120], "counts": counts, "yours": yours}


def split(reply: str) -> dict:
    """The answer as the phone shows it. Returns {"text", "choices", "tree", "steers", "panes", "proposal"}:
    text without any block; choices (at most 4, from the last block); tree (None or title, counts, yours);
    steers (at most 4, one per system, the last word for a system wins); panes (routes); proposal (True when a
    <proposal> block was left in the text, i.e. the bridge did not raise it as a card)."""
    s = str(reply or "")
    choices: list = []
    blocks = _CHOICES.findall(s)
    if blocks:
        try:
            v = json.loads(blocks[-1])
            if isinstance(v, list):
                choices = [c for c in (clean_choice(x) for x in v) if c][:MAX_CHOICES]
        except ValueError:
            choices = []
    s = _CHOICES.sub("", s)
    tree = None
    for raw in _TREE.findall(s):
        tree = _tree(raw) or tree
    s = _TREE.sub("", s)
    by: dict = {}
    for raw in _STEER.findall(s):
        st = _steer(raw)
        if st:
            by.pop(st["system"], None)
            by[st["system"]] = st
    s = _STEER.sub("", s)
    steers = list(by.values())[-MAX_STEERS:]
    panes = [p for p in _PANE.findall(s) if p.startswith("/") and not p.startswith("//")]
    s = _PANE.sub("", s)
    proposal = bool(_PROPOSAL.search(s))
    s = _PROPOSAL.sub("", s)
    s = _OTHER.sub("", s)
    s = _OPEN.sub("", s)
    s = re.sub(r"\n{3,}", "\n\n", s).strip()
    return {"text": s, "choices": choices, "tree": tree, "steers": steers, "panes": panes, "proposal": proposal}


def button_text(c: dict) -> str:
    """"Label · 65%", with ↗ when the press starts a thread of its own (the page's marks)."""
    tail = (f" · {c['p']}%" if c.get("p") else "") + (" ↗" if c.get("mode") == "agent" else "")
    room = BUTTON_TEXT - len(tail)
    label = c.get("label") or ""
    if len(label) > room:
        label = label[: max(1, room - 1)].rstrip() + "…"
    return label + tail


def tree_line(tree: dict) -> str:
    c = tree.get("counts") or {}
    total = sum(c.values())
    parts = ", ".join(f"{c[k]} {k}" for k in TREE_STATES if c.get(k))
    head = tree.get("title") or "This thread"
    line = f"{head}: {total} branch{'' if total == 1 else 'es'}" + (f" ({parts})" if parts else "") + "."
    if tree.get("yours"):
        line += " Yours, one press each:"
    return line


def link(host: str, path: str) -> str:
    """A full console link when the host is known, else the console path (still opens from a signed-in browser)."""
    path = path if path.startswith("/") else "/" + path
    host = (host or "").strip().rstrip("/")
    if not host:
        return path
    return (host if host.startswith("http") else "https://" + host) + path


def thread_link(host: str, thread) -> str:
    return link(host, f"/talk?thread={thread}") if thread else link(host, "/board")


# ---- the security gates that keep their yes on the page ----
_SEC = [
    ("sudo", re.compile(r"(^|[\s;&|(`$])sudo(\s|$)")),
    ("a push", re.compile(r"\bgit\s+push\b|push(?:-helper)?/push\.sh|\bpush\.sh\b|\bgh\s+pr\s+merge\b", re.I)),
    ("a delete", re.compile(r"(^|[\s;&|(`$])(rm|rmdir|shred|unlink)(\s|$)|\bgit\s+clean\b|\s-delete\b|\bdelete\b|\bdeletes\b|\bremove\b|\btrash\b", re.I)),
    ("public copy", re.compile(r"\b(publish|publishes|post|posts|tweet|deploy|deploys|vercel|public)\b", re.I)),
    ("Update", re.compile(r"/update\b|\bupdate\.sh\b|\bautoupdate\b|\bUpdate button\b")),
]


def security_gate(*texts) -> str | None:
    """Which security-relevant gate the step is ("sudo", "a push", "a delete", "public copy", "Update"), or None.
    Such a step is answered on the page only; Telegram gets a link (TG-CHOICES-1 rule 3)."""
    s = " ".join(str(t or "") for t in texts)
    for name, rx in _SEC:
        if rx.search(s):
            return name
    return None


class Keys:
    """Short keys for phone buttons. put(group, rec) -> key; peek(key) -> rec or None; spend(key) spends its group."""

    def __init__(self, clock=time.time):
        self.clock = clock
        self.items: dict = {}
        self.lock = threading.Lock()

    @staticmethod
    def group() -> str:
        return secrets.token_hex(4)

    def put(self, group: str, rec: dict) -> str:
        with self.lock:
            now = self.clock()
            if len(self.items) >= KEYS_MAX:
                for k in sorted(self.items, key=lambda x: self.items[x]["at"])[: KEYS_MAX // 3]:
                    self.items.pop(k, None)
            k = secrets.token_hex(5)
            self.items[k] = {**rec, "group": group, "at": now}
            return k

    def peek(self, key: str) -> dict | None:
        with self.lock:
            r = self.items.get(key)
            if r and self.clock() - r["at"] > KEY_TTL:
                self.items.pop(key, None)
                return None
            return dict(r) if r else None

    def spend(self, key: str) -> dict | None:
        """The record, once: every key of its message goes with it. None when it was spent or never existed."""
        with self.lock:
            r = self.items.get(key)
            if not r or self.clock() - r["at"] > KEY_TTL:
                self.items.pop(key, None)
                return None
            g = r["group"]
            for k in [k for k, v in self.items.items() if v["group"] == g]:
                self.items.pop(k, None)
            return dict(r)


class Asked:
    """The asks already sent to the phone, by key ("job:<id>", "card:<id>", "answer:<run>"), kept on disk."""

    def __init__(self, path: Path, clock=time.time):
        self.path = Path(path)
        self.clock = clock
        self.lock = threading.Lock()

    def _load(self) -> dict:
        try:
            d = json.loads(self.path.read_text())
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def has(self, key: str) -> bool:
        return key in self._load()

    def mark(self, key: str) -> None:
        with self.lock:
            d = self._load()
            d[key] = int(self.clock())
            d = dict(sorted(d.items(), key=lambda kv: kv[1])[-ASKED_MAX:])
            self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as fh:
                json.dump(d, fh)
            os.replace(tmp, self.path)
