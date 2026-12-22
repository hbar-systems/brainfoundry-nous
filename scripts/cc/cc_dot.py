"""cc_dot: the companion thread (FIRST-RUN-2 item 6, "our Dot", 2026-12-22). Imported by cc-bridge.py.

hbar 2026-12-22, on ChatGPT's "Dot" (one standing thread that writes first and found a real 404 in his paper):
our building blocks (watch, nightly, steward) exist, "but nothing shows them as one voice in one place".

One named standing thread, pinned on the home, that writes first. Findings come in from this brain's own programs
(the box watch, the nightly pass, the setup steward, the link check of the person's own documents below); each is a
real fault in the person's own work with the fix ready to paste. At most three a day go into the thread as one
message; nothing real, nothing said. Each finding can become a task or a proposal with one press.

Pure logic and the store here (standard library only); the routes, the daily pass and Telegram are the bridge's
DOT block. docs/DOT.md.
"""
from __future__ import annotations

import ipaddress
import json
import os
import re
import tempfile
import threading
import time
import urllib.parse
from pathlib import Path

SOURCES = ("watch", "nightly", "steward", "documents")
DAILY_MAX = 3                      # findings a day in the thread, never more
DEDUPE_S = 30 * 24 * 3600          # the same key is not said twice in 30 days
KEEP = 200                         # findings kept in the store (newest)
NAME_MAX = 40
FIELD_MAX = {"key": 200, "title": 140, "fault": 600, "fix": 2000, "where": 400}
LINKS_MAX = 30                     # URLs checked a day
LINK_TIMEOUT = 6.0                 # seconds a URL may take
DEFAULT_NAME = "Dot"

_URL = re.compile(r"https?://[^\s<>()\[\]{}\"'`]+", re.I)
_TRAIL = ".,;:!?*_"


# ---------------------------------------------------------------- words (en, ru)

WORDS = {
    "en": {
        "head": lambda n: ("One thing in your work needs a fix." if n == 1 else f"{n} things in your work need a fix."),
        "fix": "The fix, ready to paste:",
        "where": "Where:",
        "from": {"watch": "from the box watch", "nightly": "from the nightly pass", "steward": "from the setup helper",
                 "documents": "from your documents"},
        "buttons": "Each one can become a task or a proposal from the pin on your home.",
        "phone_task": "Task: ",
        "phone_open": "Open in the console:",
        "dead_title": lambda host: f"A dead link to {host}",
        "dead_fault": lambda url, code, doc: f"{url} answers {code} to a reader who is not signed in. It is cited in {doc}.",
        "dead_fix_line": lambda url, day: f"{url} (offline when checked on {day}; ask the authors for a copy)",
        "dead_fix_github": lambda url, day: (f"{url} (private repository on {day}; publish a snapshot of the code and data "
                                             f"the text cites, then put its address here)"),
        "task_from": lambda name: f"from {name}",
        "proposal_ask": lambda t, fault, fix, where: (
            f"Make this finding a proposal I can allow, nothing more: {t}. {fault}"
            + (f" Where: {where}." if where else "") + f"\n\nThe fix I would paste:\n{fix}"),
    },
    "ru": {
        "head": lambda n: ("В вашей работе одно место просит исправления." if n == 1 else f"В вашей работе {n} места просят исправления."),
        "fix": "Исправление, готовое к вставке:",
        "where": "Где:",
        "from": {"watch": "от наблюдения за сервером", "nightly": "от ночного прохода", "steward": "от помощника настройки",
                 "documents": "из ваших документов"},
        "buttons": "Каждое можно сделать задачей или предложением на закрепе вашего дома.",
        "phone_task": "Задача: ",
        "phone_open": "Открыть в консоли:",
        "dead_title": lambda host: f"Мёртвая ссылка на {host}",
        "dead_fault": lambda url, code, doc: f"{url} отвечает {code} читателю без входа. Ссылка стоит в {doc}.",
        "dead_fix_line": lambda url, day: f"{url} (не открывалась при проверке {day}; копию можно запросить у авторов)",
        "dead_fix_github": lambda url, day: (f"{url} (закрытый репозиторий на {day}; опубликуйте снимок кода и данных, "
                                             f"на которые ссылается текст, и поставьте сюда его адрес)"),
        "task_from": lambda name: f"от {name}",
        "proposal_ask": lambda t, fault, fix, where: (
            f"Сделай из этой находки предложение, которое я могу разрешить, и ничего больше: {t}. {fault}"
            + (f" Где: {where}." if where else "") + f"\n\nИсправление, которое я бы вставил:\n{fix}"),
    },
}


def words(lang: str) -> dict:
    return WORDS.get(lang if lang in WORDS else "en")


# ---------------------------------------------------------------- one finding

def _one_line(s, cap: int) -> str:
    return " ".join(str(s or "").split())[:cap]


def clean_finding(body) -> dict | str:
    """A finding as posted, checked; a string says why it is refused. Only a real fault with its fix: a source this
    brain knows, a key, a title, the fault, and a non-empty fix (kept with its lines: it is pasted as it is)."""
    if not isinstance(body, dict):
        return "a finding is an object"
    src = str(body.get("source") or "").strip()
    if src not in SOURCES:
        return f"source must be one of {', '.join(SOURCES)}"
    fix = str(body.get("fix") or "").replace("\r\n", "\n").strip()
    if not fix:
        return "a finding needs its fix, ready to paste; without one it is not said"
    title = _one_line(body.get("title"), FIELD_MAX["title"])
    fault = _one_line(body.get("fault"), FIELD_MAX["fault"])
    if not title or not fault:
        return "a finding needs a title and the fault in one or two sentences"
    key = _one_line(body.get("key"), FIELD_MAX["key"]) or f"{src}:{title.lower()}"
    where = _one_line(body.get("where"), FIELD_MAX["where"])
    return {"source": src, "key": key, "title": title, "fault": fault, "fix": fix[:FIELD_MAX["fix"]], "where": where}


def clean_name(s) -> str:
    n = _one_line(re.sub(r"[<>`*_#\[\]]", "", str(s or "")), NAME_MAX)
    return n


# ---------------------------------------------------------------- the store

class DotStore:
    """<state>/dot.json (mode 600): the name, the thread, the findings and what was said when.
    findings: [{id, source, key, title, fault, fix, where, at, state (new|said|task|proposal), said_day}]
    said: {key: epoch said}  (the 30-day dedupe), days: {YYYY-MM-DD: [ids said]}."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.lock = threading.RLock()

    def load(self) -> dict:
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(d, dict):
                d.setdefault("findings", []); d.setdefault("said", {}); d.setdefault("days", {})
                return d
        except (OSError, ValueError):
            pass
        return {"name": "", "thread": None, "findings": [], "said": {}, "days": {}, "links_day": ""}

    def save(self, d: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=self.path.name + ".", suffix=".tmp", dir=str(self.path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(d, f, ensure_ascii=False, indent=1)
            os.chmod(tmp, 0o600)
            os.replace(tmp, self.path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    def name(self, fallback: str = DEFAULT_NAME) -> str:
        return self.load().get("name") or fallback or DEFAULT_NAME

    def rename(self, name) -> str | None:
        n = clean_name(name)
        if not n:
            return None
        with self.lock:
            d = self.load()
            d["name"] = n
            self.save(d)
        return n

    def set_name_once(self, name: str) -> None:
        """The brain's name on first use; a name the person gave is never replaced."""
        with self.lock:
            d = self.load()
            if not d.get("name"):
                d["name"] = clean_name(name) or DEFAULT_NAME
                self.save(d)

    def thread(self):
        return self.load().get("thread")

    def set_thread(self, tid) -> None:
        with self.lock:
            d = self.load()
            d["thread"] = tid
            self.save(d)

    def add(self, finding: dict, now: float | None = None) -> tuple[int, dict]:
        """A cleaned finding in: 200 kept, 409 when its key was said in the last 30 days or already waits."""
        now = now or time.time()
        with self.lock:
            d = self.load()
            said = d["said"].get(finding["key"])
            if said and now - float(said) < DEDUPE_S:
                return 409, {"ok": False, "duplicate": True, "error": "said in the last 30 days"}
            if any(f["key"] == finding["key"] and f.get("state") == "new" for f in d["findings"]):
                return 409, {"ok": False, "duplicate": True, "error": "already waiting for today's message"}
            fid = f"d{int(now)}{len(d['findings']) % 1000:03d}"
            while any(f["id"] == fid for f in d["findings"]):
                fid += "x"
            row = {"id": fid, **finding, "at": int(now), "state": "new", "said_day": None}
            d["findings"].append(row)
            d["findings"] = d["findings"][-KEEP:]
            self.save(d)
            return 200, {"ok": True, "id": fid}

    def due(self, day: str) -> list:
        """The findings today's message may carry: oldest first, at most what is left of today's three."""
        d = self.load()
        left = DAILY_MAX - len(d["days"].get(day) or [])
        if left <= 0:
            return []
        return [f for f in d["findings"] if f.get("state") == "new"][:left]

    def mark_said(self, ids: list, day: str, now: float | None = None) -> None:
        now = now or time.time()
        with self.lock:
            d = self.load()
            for f in d["findings"]:
                if f["id"] in ids:
                    f["state"], f["said_day"] = "said", day
                    d["said"][f["key"]] = int(now)
            d["days"].setdefault(day, []).extend(i for i in ids if i not in d["days"].get(day, []))
            # the dedupe keeps 30 days, the day list a week
            d["said"] = {k: v for k, v in d["said"].items() if now - float(v) < DEDUPE_S}
            d["days"] = dict(sorted(d["days"].items())[-7:])
            self.save(d)

    def get(self, fid: str) -> dict | None:
        return next((f for f in self.load()["findings"] if f["id"] == fid), None)

    def mark(self, fid: str, state: str) -> None:
        with self.lock:
            d = self.load()
            for f in d["findings"]:
                if f["id"] == fid:
                    f["state"] = state
            self.save(d)

    def links_day(self) -> str:
        return self.load().get("links_day") or ""

    def set_links_day(self, day: str) -> None:
        with self.lock:
            d = self.load()
            d["links_day"] = day
            self.save(d)

    def view(self, day: str) -> dict:
        """The pin: today's said findings (and the ones turned into a task or proposal today), the waiting count."""
        d = self.load()
        ids = set(d["days"].get(day) or [])
        today = [f for f in d["findings"] if f["id"] in ids]
        return {"name": d.get("name") or DEFAULT_NAME, "thread": d.get("thread"), "today": today,
                "waiting": sum(1 for f in d["findings"] if f.get("state") == "new")}


# ---------------------------------------------------------------- the message

def message(findings: list, lang: str = "en") -> str:
    """The day's message in the thread (markdown); '' when there is nothing real to say (silence)."""
    if not findings:
        return ""
    w = words(lang)
    parts = [w["head"](len(findings))]
    for i, f in enumerate(findings, 1):
        block = [f"**{i}. {f['title']}** ({w['from'].get(f['source'], f['source'])})", "", f["fault"]]
        if f.get("where"):
            block += ["", f"{w['where']} {f['where']}"]
        block += ["", w["fix"], "", "```text", f["fix"].replace("```", "'''"), "```"]
        parts.append("\n".join(block))
    parts.append(w["buttons"])
    return "\n\n".join(parts)


def phone_text(findings: list, lang: str, link: str) -> str:
    """The same message on Telegram: plain lines (no markdown), the fixes kept, and the thread's link."""
    if not findings:
        return ""
    w = words(lang)
    out = [w["head"](len(findings))]
    for i, f in enumerate(findings, 1):
        out.append(f"{i}. {f['title']}: {f['fault']}")
        out.append(f"{w['fix']} {f['fix']}")
    out.append(f"{w['phone_open']} {link}")
    return "\n".join(out)


def task_text(f: dict, name: str, lang: str = "en") -> str:
    """A finding as one task line (<= 500 characters, the bridge's cap)."""
    s = f"{f['title']}: {_one_line(f['fix'], 300)} ({words(lang)['task_from'](name)})"
    return s[:500]


def proposal_ask(f: dict, lang: str = "en") -> str:
    return words(lang)["proposal_ask"](f["title"], f["fault"], f["fix"], f.get("where") or "")


# ---------------------------------------------------------------- the producer: dead links in their own documents

def urls_in(text: str) -> list:
    out = []
    for m in _URL.finditer(text or ""):
        u = m.group(0).rstrip(_TRAIL)
        if u not in out:
            out.append(u)
    return out


def private_host(url: str) -> bool:
    """True for an address that is not on the open web (this box, a LAN, the tailnet, .local): never fetched."""
    try:
        host = (urllib.parse.urlsplit(url).hostname or "").lower()
    except ValueError:
        return True
    if not host or host == "localhost" or host.endswith((".local", ".internal", ".lan", ".home", ".ts.net")) or "." not in host:
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip in ipaddress.ip_network("100.64.0.0/10")


def line_with(text: str, url: str) -> str:
    for ln in (text or "").splitlines():
        if url in ln:
            return ln.strip()
    return url


def link_findings(chunks: list, check, day: str, lang: str = "en", cap: int = LINKS_MAX) -> list:
    """Findings for the URLs in the person's own documents that answer 404 or 410 to an anonymous request.
    chunks: [{document_name, content}] (local-only chunks never reach here: the bridge does not ask for them).
    check(url) -> HTTP status or None (no answer: not a finding, a network hiccup is not a fault)."""
    w = words(lang)
    seen, out = set(), []
    for c in chunks or []:
        doc = str(c.get("document_name") or "").strip()
        text = str(c.get("content") or "")
        for u in urls_in(text):
            if u in seen or private_host(u):
                continue
            if len(seen) >= cap:
                return out
            seen.add(u)
            code = check(u)
            if code not in (404, 410):
                continue
            host = urllib.parse.urlsplit(u).hostname or u
            gh = host in ("github.com", "www.github.com", "gitlab.com")
            old = line_with(text, u)
            new_ref = (w["dead_fix_github"] if gh else w["dead_fix_line"])(u, day)
            fix = old.replace(u, new_ref) if old != u else new_ref
            out.append({"source": "documents", "key": f"link:{u}", "title": w["dead_title"](host),
                        "fault": w["dead_fault"](u, code, doc or "a document"), "fix": fix, "where": doc})
    return out


def http_status(url: str, timeout: float = LINK_TIMEOUT) -> int | None:
    """The status an anonymous reader gets: HEAD first, GET when HEAD is refused; no cookies, no key, redirects
    followed by urllib. None when nothing answered in time."""
    import urllib.error
    import urllib.request
    for method in ("HEAD", "GET"):
        req = urllib.request.Request(url, method=method, headers={"User-Agent": "brain-link-check/1 (+the owner's own documents)"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status
        except urllib.error.HTTPError as e:
            if method == "HEAD" and e.code in (403, 405, 501):
                continue
            return e.code
        except Exception:  # noqa: BLE001
            return None
    return None
