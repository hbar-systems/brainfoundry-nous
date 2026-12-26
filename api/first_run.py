"""FIRST-RUN-2 (hbar 2026-12-22: "THIS IS BASICALLY THE ONBOARDING BENCHMARK THAT WE MUST BEAT!").

The member's first minutes, brain side. Pure parts and two small stores; the routes are in api/main.py
beside the whole-computer survey (api/laptop_survey.py), the bar is hbar.world
systems/brainfoundry/ops/2026-12-22_codex-onboarding-benchmark.md, the doc is docs/IMPORT.md "First run 2".

1. detect(): one card of what this computer holds of the AI tools (Claude Code, Codex, Cursor, the Claude
   and ChatGPT apps), each with the size found and the size the brain will store, each off by default.
2. "How I work": CLAUDE.md, AGENTS.md, Claude Code skills and Cursor rules, offered as ONE profile proposal
   (HowStore), applied into a managed block of the persona only on the person's yes. MCP configs,
   settings.json, config.toml, auth and credential files are never listed by the walkers and refused here.
3. Cursor's chat history: Cursor documents only that chats live "locally in a SQLite database"; the
   tables and keys are not documented by Cursor (2026-12-22), so the card shows Cursor's size and says
   "not verified"; nothing of its database is read or offered.
4. Size tiers: media of any size and anything over 25 MB stay on the computer; the brain keeps an index card
   (IndexCards: name, size, hash, date, one line) and fetches the file on press through the courier.
   storage_offer(): one per-member Storage Box offered in words when the inventory is over half the free
   disk, or when the person asks to keep large things while the laptop is off.
5. first_map(): the first effect, seconds after the list arrives: the person's areas guessed from their own
   folders, each guess with its source ("from 41 files in Documents/Teaching") and "Looks right?".
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath

from api import laptop_import as li

# ── tiers ──────────────────────────────────────────────────────────────────────────────────────────────
VIDEO_EXT = {"mp4", "mov", "m4v", "mkv", "avi", "webm", "mts", "m2ts", "wmv", "flv", "3gp", "mpg", "mpeg", "braw", "r3d"}
MEDIA_EXT = li.AUDIO_EXT | li.IMAGE_EXT | VIDEO_EXT
INDEX_OVER_BYTES = li.MAX_FILE_BYTES          # anything over 25 MB is an index card


def is_index(rel: str, size: int) -> bool:
    return li.extension(rel) in MEDIA_EXT or size > INDEX_OVER_BYTES


# ── "How I work": the allowlist, brain side (the walkers carry the same list: brain_import.py HOW_I_WORK) ──
HOW_LABEL = "How I work"
HOW_SUBS = {  # sub-label: (file name pattern(s), depth under the sub-label)
    "Claude Code": (("CLAUDE.md",), 1),
    "Claude Code skills": (("SKILL.md",), 2),
    "Codex": (("AGENTS.md",), 1),
    "Cursor rules": (("*.mdc", "*.md"), 1),
}
HOW_PROJECT_NAMES = {"CLAUDE.md", "AGENTS.md"}   # the same files inside a project folder of the home walk
HOW_MAX_BYTES = 256 * 1024
HOW_NEVER = ("settings", "config", "mcp", "auth", "credential", "token", "secret", "key")


def how_kind(rel: str, size: int = 1) -> bool:
    """True for a file the "How I work" proposal may take; everything else is refused."""
    parts = PurePosixPath(rel).parts
    name = parts[-1] if parts else ""
    low = name.lower()
    if not parts or any(w in low for w in HOW_NEVER) or size <= 0 or size > HOW_MAX_BYTES:
        return False
    if parts[0] == HOW_LABEL:
        if len(parts) < 3 or parts[1] not in HOW_SUBS:
            return False
        pats, depth = HOW_SUBS[parts[1]]
        return len(parts) - 2 == depth and any(fnmatchcase(name, p) for p in pats)
    return name in HOW_PROJECT_NAMES


# ── the detect card ───────────────────────────────────────────────────────────────────────────────────────
APPS = ("claude_code", "codex", "cursor", "claude_app", "chatgpt_app")
HISTORY_GROUP = {"claude_code": "Claude Code history", "codex": "Codex history"}
# What the brain keeps of a session file: the typed messages and the visible replies (MEMBERS-11 parsers),
# not tool output or thinking. Estimated share of the file's bytes before anything arrived; NOT measured on
# real sessions (the brief forbids reading hbar's own ~/.claude): docs/IMPORT.md "First run 2" says so.
HISTORY_TEXT_SHARE = 0.10


def clean_found(raw) -> dict:
    out = {}
    if isinstance(raw, dict):
        for k in APPS:
            v = raw.get(k)
            if isinstance(v, list) and len(v) >= 2 and all(isinstance(x, int) and x >= 0 for x in v[:2]):
                out[k] = [v[0], v[1]]
    return out


def detect(found: dict, groups: list) -> dict:
    """The detect card's rows, in a fixed order. how: 'bring' (a group the person may switch on), 'export'
    (the chats are on the vendor's servers: the chats card), 'not_verified' (Cursor). Every row off."""
    by_folder = {g["folder"]: g for g in groups}
    rows = []
    for key in APPS:
        f = found.get(key)
        g = by_folder.get(HISTORY_GROUP.get(key, ""))
        if f is None and g is None:
            continue
        row = {"key": key, "found_bytes": f[0] if f else g["bytes"], "found_files": f[1] if f else g["files"]}
        if g is not None:
            row.update(how="bring", group=g["id"], files=g["files"], bytes=g["bytes"],
                       store_bytes=int(g["bytes"] * HISTORY_TEXT_SHARE), store_estimate=True)
        elif key in ("claude_code", "codex"):
            row.update(how="bring", group=None, files=0, bytes=0, store_bytes=0, store_estimate=False)
        elif key == "cursor":
            row.update(how="not_verified", group=None, store_bytes=0, store_estimate=False)
        else:
            row.update(how="export", group=None, store_bytes=0, store_estimate=False)
        rows.append(row)
    how = by_folder.get(HOW_LABEL)
    how_row = None
    if how is not None:
        how_row = {"group": how["id"], "files": how["files"], "bytes": how["bytes"], "store_bytes": how["bytes"],
                   "sample": [p.split("/")[-1] if not p.startswith(HOW_LABEL + "/") else "/".join(p.split("/")[1:])
                              for p in how["paths"][:6]]}
    return {"apps": rows, "how": how_row,
            "all": [r["group"] for r in rows if r.get("group")] + ([how_row["group"]] if how_row else [])}


# ── storage offer ─────────────────────────────────────────────────────────────────────────────────────────
def storage_offer(groups: list, free_bytes, asked: bool = False) -> dict:
    """Shown only when the inventory is over half the brain's free disk, or the person asked to keep large
    things while the laptop is off. Words only: no purchase flow, no prices (the card says who to ask)."""
    total = sum(g["bytes"] for g in groups)
    large = sum(g["bytes"] for g in groups if g["kind"] == "index")
    over = free_bytes is not None and total > free_bytes / 2
    return {"show": bool(over or asked), "why": "asked" if asked else ("over_half" if over else None),
            "inventory_bytes": total, "large_bytes": large, "free_bytes": free_bytes}


# ── the first map: areas from the list alone ──────────────────────────────────────────────────────────────
CONTAINERS = {"documents", "desktop", "downloads", "(home)", "icloud drive", "dropbox", "onedrive", "box",
              "google drive", "my drive", "home", "users", "pictures", "movies", "videos", "music"}
CODE_EXT = {"py", "js", "ts", "tsx", "jsx", "sh", "c", "h", "cpp", "rs", "go", "java", "rb", "swift", "kt", "m",
            "r", "jl", "sql", "ipynb", "html", "htm", "json", "yaml", "yml", "toml", "xml"}
CLOUDS = {"iCloud Drive", "Google Drive", "Dropbox", "OneDrive", "Box"}
MAP_MIN_FILES = 3
MAP_AREAS = 7
MAP_SESSION_AREAS = 2   # at most this many Claude Code projects; the person's own folders come first


def _what(types: dict) -> str:
    """A one-word guess of what an area holds, from its file types (the UI words it: en, ru)."""
    n = sum(types.values()) or 1
    share = lambda exts: sum(c for e, c in types.items() if e in exts) / n  # noqa: E731
    if share({"tex", "bib"}) >= 0.2:
        return "papers"
    if share(li.AUDIO_EXT) >= 0.5:
        return "music"
    if share(VIDEO_EXT) >= 0.5:
        return "video"
    if share(li.IMAGE_EXT) >= 0.5:
        return "pictures"
    if share(CODE_EXT) >= 0.6:
        return "code"
    if share({"csv", "tsv"}) >= 0.4:
        return "data"
    if share({"pdf", "docx"}) >= 0.5:
        return "documents"
    return "notes"


def _project(slug: str) -> str:
    """A Claude Code project folder slug ('-Users-sam-code-site') as a short readable name ('code-site')."""
    s = re.sub(r"^-(Users|home)-[^-]+-?", "", slug)
    return s.strip("-") or slug.strip("-")


def first_map(groups: list) -> list:
    """Areas: name (the folder's own), where (the folder it came from), files, what, newest, source
    ('files' or 'sessions'). Biggest first, at most MAP_AREAS. A container folder (Documents, Desktop, a
    cloud root) is looked into one level deeper, so the guess is "Teaching", not "Documents"."""
    acc = {}
    for g in groups:
        if g["kind"] == "profile" or (g["proposal"] == "leave" and g["why"] in ("old_downloads", "screenshots")):
            continue
        meta = g.get("meta") or {}
        hist = g["folder"] in HISTORY_GROUP.values()
        if g["folder"] == "Codex history":
            continue  # its sessions name no project in their path; the tools card shows Codex
        for p in g["paths"]:
            parts = PurePosixPath(p).parts
            if hist:
                if g["folder"] != "Claude Code history" or len(parts) < 3:
                    key, where, src = g["folder"], g["folder"], "sessions"
                else:
                    key, where, src = f"cc:{parts[1]}", _project(parts[1]), "sessions"
            else:
                # a container folder (Documents, Desktop, a cloud root) is looked into, up to 3 levels
                depth = 1
                while depth < min(3, len(parts) - 1) and (parts[depth - 1].lower() in CONTAINERS
                                                          or parts[depth - 1].split(" (")[0] in CLOUDS):
                    depth += 1
                where = "/".join(parts[:depth]) if len(parts) > 1 else "(home)"
                key, src = where, "files"
            a = acc.setdefault(key, {"where": where, "files": 0, "types": {}, "newest": 0, "source": src,
                                     "tool": ("claude_code" if g["folder"] == "Claude Code history" else "codex") if hist else None})
            a["files"] += 1
            e = li.extension(p)
            a["types"][e] = a["types"].get(e, 0) + 1
            a["newest"] = max(a["newest"], int((meta.get(p) or [0, 0])[1]))
    out = []
    for key, a in acc.items():
        if a["files"] < MAP_MIN_FILES:
            continue
        name = a["where"].split("/")[-1] if a["source"] == "files" else a["where"]
        out.append({"id": re.sub(r"[^a-z0-9]+", "-", key.lower()).strip("-")[:60] or "home", "name": name,
                    "where": a["where"], "files": a["files"], "what": "chats" if a["source"] == "sessions" else _what(a["types"]),
                    "newest": a["newest"], "source": a["source"], "tool": a["tool"]})
    # what a person works on first (documents, notes, papers, code, data), then their media folders
    media = ("pictures", "video", "music")
    own = sorted((a for a in out if a["source"] == "files"), key=lambda x: (x["what"] in media, -x["files"], x["name"].lower()))
    chats = sorted((a for a in out if a["source"] == "sessions"), key=lambda x: (-x["files"], x["name"].lower()))
    chats = chats[:MAP_SESSION_AREAS]
    return (own[:MAP_AREAS - len(chats)] + chats)[:MAP_AREAS]


# ── stores ──────────────────────────────────────────────────────────────────────────────────────────────
def _write(p: Path, data) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.chmod(tmp, 0o600)
    os.replace(tmp, p)


def _read(p: Path, default):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return default


FP_PART = 65536   # the index fingerprint: first and last 64 KB and the size (brain_import.py fingerprint)
HASH_RE = re.compile(r"^(fp1:)?[0-9a-f]{64}$")


def one_line(rel: str, size: int, mtime: int) -> str:
    e = li.extension(rel)
    kind = ("video" if e in VIDEO_EXT else "audio" if e in li.AUDIO_EXT else "picture" if e in li.IMAGE_EXT
            else (e or "file"))
    folder = "/".join(rel.split("/")[:-1]) or "(home)"
    day = time.strftime("%Y-%m-%d", time.gmtime(mtime)) if mtime else "?"
    return f"{kind} in {folder}, {_human(size)}, {day}"


def _human(n: int) -> str:
    x = float(n)
    for u in ("B", "KB", "MB", "GB", "TB"):
        if x < 1024 or u == "TB":
            return f"{int(x)} {u}" if u == "B" else f"{x:.1f} {u}"
        x /= 1024
    return f"{n} B"


class IndexCards:
    """The index cards of large and media files that stay on the computer (<runtime>/index_cards.json, 600).
    One card per name: name, size, hash, mtime, line, at; fetched: {where, at, match} after a press."""

    MAX = 200000

    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.Lock()

    @staticmethod
    def card_id(name: str) -> str:
        return hashlib.sha256(name.encode("utf-8")).hexdigest()[:16]

    def add(self, rows, allowed: set) -> dict:
        """rows: [name, size, mtime, hash]; only names in `allowed` (this run's chosen index paths)."""
        now = int(time.time())
        n = bad = 0
        with self._lock:
            d = _read(self.path, {})
            for r in rows:
                if len(r) != 4:
                    bad += 1
                    continue
                name, size, mtime, h = r
                try:
                    name = li.clean_relpath(name)
                    size, mtime = int(size), int(mtime)
                except (ValueError, TypeError):
                    bad += 1
                    continue
                if name not in allowed or not HASH_RE.match(h or "") or size < 0:
                    bad += 1
                    continue
                cid = self.card_id(name)
                old = d.get(cid) or {}
                d[cid] = {"id": cid, "name": name, "size": size, "mtime": mtime, "hash": h,
                          "line": one_line(name, size, mtime), "at": now, "fetched": old.get("fetched")}
                n += 1
            if len(d) > self.MAX:
                for k in sorted(d, key=lambda k: d[k]["at"])[: len(d) - self.MAX]:
                    d.pop(k)
            _write(self.path, d)
        return {"cards": n, "refused": bad}

    def list(self, q: str = "", limit: int = 200) -> dict:
        d = _read(self.path, {})
        rows = sorted(d.values(), key=lambda c: (-c["size"], c["name"]))
        if q:
            ql = q.lower()
            rows = [c for c in rows if ql in c["name"].lower()]
        return {"total": len(d), "bytes": sum(c["size"] for c in d.values()), "cards": rows[: max(1, min(limit, 1000))]}

    def get(self, cid: str):
        return _read(self.path, {}).get(cid)

    def fetched(self, cid: str, where: str, match: bool) -> None:
        with self._lock:
            d = _read(self.path, {})
            if cid in d:
                d[cid]["fetched"] = {"where": where, "at": int(time.time()), "match": bool(match)}
                _write(self.path, d)


# ── "How I work": the proposal and the managed persona block ──────────────────────────────────────────────
HOW_BEGIN = "<!-- how-i-work:begin (from your AI tools' instructions; change it at /persona) -->"
HOW_END = "<!-- how-i-work:end -->"
HOW_FILE_CAP = 8000
HOW_TOTAL_CAP = 24000


def _clean(text: str) -> str:
    """Instructions as plain text: our markers and HTML comments out, frontmatter kept short."""
    t = text.replace("\r\n", "\n")
    t = re.sub(r"<!--.*?-->", "", t, flags=re.S)
    t = t.replace("how-i-work:begin", "").replace("how-i-work:end", "")
    return t.strip()


def _skill_line(rel: str, text: str) -> str:
    """A skill as one line: its name and description from the SKILL.md frontmatter (not its whole body)."""
    name = rel.split("/")[-2] if "/" in rel else rel
    desc = ""
    m = re.match(r"^---\n(.*?)\n---", text, flags=re.S)
    if m:
        for line in m.group(1).splitlines():
            k, _, v = line.partition(":")
            if k.strip() == "name" and v.strip():
                name = v.strip().strip("'\"")
            if k.strip() == "description":
                desc = v.strip().strip("'\"")
    return f"- {name}: {desc[:300]}" if desc else f"- {name}"


def build_block(files: dict) -> str:
    """The managed block from the received files ({rel: text}). Sections: instructions (CLAUDE.md,
    AGENTS.md, project ones), Cursor rules, skills as one line each. Each section names its source."""
    instr, rules, skills = [], [], []
    for rel in sorted(files):
        text = _clean(files[rel])
        if not text:
            continue
        parts = rel.split("/")
        if parts[0] == HOW_LABEL and len(parts) > 1 and parts[1] == "Claude Code skills":
            skills.append(_skill_line(rel, files[rel]))
        elif parts[0] == HOW_LABEL and len(parts) > 1 and parts[1] == "Cursor rules":
            rules.append(f"### {parts[-1]} (Cursor rule)\n\n{text[:HOW_FILE_CAP]}")
        else:
            src = "/".join(parts[1:]) if parts[0] == HOW_LABEL else rel
            instr.append(f"### {src}\n\n{text[:HOW_FILE_CAP]}")
    out = ["## How I work (from the instructions I gave my other AI tools)"]
    if instr:
        out += instr
    if rules:
        out += rules
    if skills:
        out.append("### Skills I set up\n\n" + "\n".join(skills))
    body = "\n\n".join(out)
    if len(body) > HOW_TOTAL_CAP:
        body = body[:HOW_TOTAL_CAP].rsplit("\n", 1)[0] + "\n\n(cut here: the rest is longer than a persona should be)"
    return f"{HOW_BEGIN}\n{body}\n{HOW_END}"


def set_block(persona: str, block: str) -> str:
    """The persona with the managed block replaced (or appended); text outside it never touched."""
    persona = persona or ""
    i, j = persona.find(HOW_BEGIN), persona.find(HOW_END)
    if i != -1 and j != -1 and j > i:
        return persona[:i] + block + persona[j + len(HOW_END):]
    if i != -1 or j != -1:
        raise ValueError("the persona's how-i-work markers are broken; fix them at /persona")
    return (persona.rstrip() + "\n\n" + block + "\n") if persona.strip() else block + "\n"


class HowStore:
    """The received "How I work" files (<runtime>/how_i_work.json, 600) and the decision on them."""

    MAX_FILES = 200

    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.Lock()

    def put(self, rel: str, text: str) -> int:
        with self._lock:
            d = _read(self.path, {"files": {}, "applied": None})
            if rel not in d["files"] and len(d["files"]) >= self.MAX_FILES:
                raise ValueError(f"over {self.MAX_FILES} instruction files")
            d["files"][rel] = text
            d["changed"] = int(time.time())
            _write(self.path, d)
            return len(d["files"])

    def proposal(self) -> dict | None:
        d = _read(self.path, {"files": {}, "applied": None})
        if not d["files"]:
            return None
        block = build_block(d["files"])
        pid = hashlib.sha256(block.encode("utf-8")).hexdigest()[:16]
        return {"id": pid, "block": block, "files": sorted(d["files"]), "applied": d.get("applied") == pid,
                "dropped": d.get("dropped") == pid}

    def mark(self, pid: str, what: str) -> None:
        with self._lock:
            d = _read(self.path, {"files": {}, "applied": None})
            d[what] = pid
            _write(self.path, d)
