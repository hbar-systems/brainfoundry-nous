"""cc_extras: files, jobs and uploads for the CC bridge. Created 2026-09-22.

Imported by cc-bridge.py (same directory). Standard library only.

- Files: list and stream files from a fixed set of roots (the work clones, the mirror,
  the reasoner's out/ and in/ folders, the brain repo). Paths are resolved and must
  stay inside a root; range requests are honoured so audio and video can seek.
- Jobs: commands that outlive a turn. Started detached (own session), logged to
  out/jobs/<id>.log, recorded in out/jobs/jobs.json. Nothing here runs sudo.
- Uploads: multipart bodies from the page, saved under in/<date>/, size-capped.
- BigUploads: files over that cap in 8 MB pieces, resumable, sha256 on finish (VIDEO-DOOR-1, 2026-11-24).
"""
from __future__ import annotations

import email.parser
import hashlib
import email.policy
import json
import mimetypes
import os
import re
import shlex
import stat as stat_mod
import subprocess
import threading
import time
from pathlib import Path

MAX_UPLOAD = 50 * 1024 * 1024
DRAIN_MAX = 256 * 1024 * 1024    # an oversized upload is read away up to this, so the refusal reaches the page
TEXT_SUFFIXES = {".md", ".markdown", ".txt", ".json", ".py", ".js", ".ts", ".sh", ".yml", ".yaml", ".toml", ".csv", ".tsv", ".log", ".css", ".ini", ".cfg",
                 # LaTeX sources read as text (FILES-ARCHIVE-1 2026-11-28: the arXiv package's .tex)
                 ".tex", ".bib", ".bbl", ".sty", ".cls", ".bst"}
# Archives list what is inside in the Files pane (FILES-ARCHIVE-1 2026-11-28, hbar: "No preview for this type"
# on regularization-arxiv.tar.gz). Matched on the end of the name, so .tar.gz is one suffix.
ARCHIVE_ENDINGS = (".tar.gz", ".tar.bz2", ".tar.xz", ".tgz", ".tbz2", ".txz", ".tar", ".zip")
ARCHIVE_MEMBER_MAX = 200 * 1024 * 1024   # one member streamed out of an archive, at most
ARCHIVE_LIST_MAX = 5000                  # entries listed; the count line still counts them all
KIND_BY_SUFFIX = {
    **{s: "audio" for s in (".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aiff", ".aif")},
    **{s: "video" for s in (".mp4", ".webm", ".mov", ".m4v")},
    **{s: "image" for s in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg")},
    ".pdf": "pdf", ".html": "html", ".htm": "html",
    # Office files open as a page made by cc_office (hbar 2026-11-22: "No preview for this type" on a deck)
    **{s: "office" for s in (".pptx", ".docx", ".xlsx", ".ppt", ".doc", ".xls", ".odt", ".odp", ".ods", ".key", ".pages", ".numbers")},
}


# ── writes into folders another user owns (audit 2026-11-13, cc-bridge-writes-follow-hands-planted-links) ──
# After the split the hands own out/ and in/; the bridge writes there (job logs, the jobs registry, saves,
# uploads). Every such write goes through a directory descriptor reached with O_NOFOLLOW and creates its
# file with O_CREAT|O_EXCL|O_NOFOLLOW, so a link the hands plant (at a file name or at a folder on the way)
# is refused instead of followed into the bridge's own files.

class UnsafePath(PermissionError):
    """A link on the way that someone other than root or the bridge planted."""


def _link_trusted(st_link, parent_fd: int) -> bool:
    """A symlink is followed only when root or this user made it, in a folder nobody else may write."""
    me = os.getuid()
    if st_link.st_uid not in (0, me):
        return False
    pst = os.fstat(parent_fd)
    return pst.st_uid in (0, me) and not (pst.st_mode & 0o022)


def open_dir(path, create: bool = False, mode: int = 0o777) -> int:
    """A descriptor on the folder `path`, walked from / one part at a time without following a link a
    third party could have planted (see _link_trusted). create=True makes the missing parts (mode & ~umask).
    Raises UnsafePath on a planted link, NotADirectoryError / FileNotFoundError as usual."""
    parts = [x for x in os.path.abspath(str(path)).split(os.sep) if x]
    fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in parts:
            try:
                st = os.stat(part, dir_fd=fd, follow_symlinks=False)
            except FileNotFoundError:
                if not create:
                    raise
                try:
                    os.mkdir(part, mode, dir_fd=fd)
                except FileExistsError:
                    pass
                st = os.stat(part, dir_fd=fd, follow_symlinks=False)
            if stat_mod.S_ISLNK(st.st_mode):
                if not _link_trusted(st, fd):
                    raise UnsafePath(f"refused: {part} in {path} is a link another user made")
                nfd = os.open(part, os.O_RDONLY | os.O_DIRECTORY, dir_fd=fd)
            else:
                nfd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = nfd
        return fd
    except BaseException:
        os.close(fd)
        raise


_NEW = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)


def create_new(dir_fd: int, name: str, mode: int = 0o664) -> int:
    """A new file `name` in the folder; never an existing one, never through a link. Mode is set on the
    descriptor (fchmod), so the umask does not narrow it and no path is chmodded."""
    fd = os.open(name, _NEW, mode, dir_fd=dir_fd)
    try:
        os.fchmod(fd, mode)
    except OSError:
        pass
    return fd


def replace_file(dir_fd: int, name: str, data: bytes, mode: int = 0o664) -> None:
    """Write `name` in the folder atomically: a new temp file with an unguessable name, then rename over
    `name` (a rename replaces a planted link itself, it does not write through it)."""
    for _ in range(20):
        tmp = f".{name}.saving-{os.urandom(6).hex()}"
        try:
            fd = create_new(dir_fd, tmp, mode)
            break
        except FileExistsError:
            continue
    else:
        raise FileExistsError(name)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, name, src_dir_fd=dir_fd, dst_dir_fd=dir_fd)
    except BaseException:
        try:
            os.unlink(tmp, dir_fd=dir_fd)
        except OSError:
            pass
        raise


def read_file(dir_fd: int, name: str) -> bytes:
    """A file in the folder, never through a link."""
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0), dir_fd=dir_fd)
    with os.fdopen(fd, "rb") as f:
        return f.read()


# ── a desk page's own files, inlined by the raw door (NO-SIGNIN-1, 2026-12-22) ──
# hbar 2026-12-22: "really annoying to be having sign in when i am mid working already just because of a page."
# Every desk HTML from /cc/files/raw carries the sandbox CSP (opaque origin, audit 2026-11-13; it stays). The
# browser sends a sandboxed page's sub-requests (img src="shots/a.png") without the console's basic-auth login,
# so the front answered 401 + WWW-Authenticate and the browser raised its own sign-in box over the console.
# Until now every page was fixed by hand with the world's scripts/html-inline.py. Here the door does it for
# desk page: its scripts, stylesheets, images, icons and fonts that lie inside the page's own folder
# (subfolders included, nothing above it, no dot files, symlinks resolved and checked against the door's
# roots) go into the response as data: URIs or style text.
# Who gets what (security review 2026-12-22: inlining hands the PAGE's script readable copies of its folder,
# which an untrusted page could send off-site): only a page in a folder of its own on the desk,
# <out>/<date>/<folder>/...html, is inlined. Only the reasoner and the owner write there; an app's files.save
# writes <out>/<date>/<name> (one level up, never inlined), uploads and attachments land in in/ (never
# inlined), and the world/work/brain roots are never inlined. Those authors can already read the files they
# would inline. Only image, css, js and font files are taken (INLINE_SUFFIXES), never notes, data or keys.
# Not inlined (residual): fetch()/XHR made by the page's script at run time, media in <video>/<audio>, ES
# module imports, files over INLINE_ASSET_MAX, anything outside the page's folder. Those still fail; the
# front's quiet 401 (docs/CC.md "No sign-in box") makes them fail without a box.
INLINE_PAGE_MAX = 5 * 1024 * 1024        # the page itself; bigger pages stream as they are
INLINE_ASSET_MAX = 8 * 1024 * 1024       # one inlined file
INLINE_TOTAL_MAX = 64 * 1024 * 1024      # everything inlined into one page
INLINE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif", ".bmp", ".ico", ".svg",
                   ".css", ".js", ".mjs", ".woff", ".woff2", ".ttf", ".otf"}
_INLINE_MIME = {".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css", ".woff": "font/woff",
                ".woff2": "font/woff2", ".ttf": "font/ttf", ".otf": "font/otf", ".svg": "image/svg+xml",
                ".avif": "image/avif", ".webp": "image/webp", ".ico": "image/x-icon"}
_NONLOCAL = re.compile(r"^(?:[a-zA-Z][a-zA-Z0-9+.-]*:|//|#)")


def inline_scope(page: Path, out_root: Path | None, other_roots=()) -> bool:
    """True only for <out>/<date>/<folder>/.../page.html: a folder of its own on the desk, not inside
    another root (in/ on the same volume)."""
    if out_root is None:
        return False
    try:
        page = page.resolve()
        rel = page.relative_to(out_root)
    except (OSError, ValueError):
        return False
    if len(rel.parts) < 3 or any(x.startswith(".") for x in rel.parts):
        return False
    for r in other_roots:
        if r != out_root and r.is_relative_to(out_root) and page.is_relative_to(r):
            return False            # another root (in/) nested inside the desk
    return True


def _attr_text(v: str) -> str:
    return v.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;").replace(">", "&gt;")


def inline_page(raw: bytes, page: Path, resolve) -> tuple[bytes, int]:
    """(new bytes, files inlined). `resolve` is the door's own check (Files.resolve). Pages with a <base>
    or that do not decode as utf-8 come back unchanged (0). The caller decides whether the page may be
    inlined at all (inline_scope)."""
    import base64
    from urllib.parse import unquote
    try:
        html = raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw, 0
    if re.search(r"<base\b", html, re.I):
        return raw, 0
    try:
        folder = page.resolve().parent
    except OSError:
        return raw, 0
    state = {"n": 0, "total": 0}

    def asset(ref: str, base: Path) -> Path | None:
        ref = (ref or "").strip()
        if not ref or _NONLOCAL.match(ref) or ref.startswith("/"):
            return None
        name = unquote(ref.split("#", 1)[0].split("?", 1)[0])
        if not name or "\x00" in name or "\\" in name:
            return None
        try:
            p = (base / name).resolve()
            rel = p.relative_to(folder)
        except (OSError, ValueError):
            return None
        if any(x.startswith(".") for x in rel.parts) or p.suffix.lower() not in INLINE_SUFFIXES:
            return None
        if resolve(str(p)) != p or not p.is_file() or not os.access(p, os.R_OK):
            return None
        try:
            size = p.stat().st_size
        except OSError:
            return None
        if size > INLINE_ASSET_MAX or state["total"] + size > INLINE_TOTAL_MAX:
            return None
        return p

    def take(p: Path) -> bytes:
        data = p.read_bytes()
        state["n"] += 1
        state["total"] += len(data)
        return data

    def data_uri(ref: str, base: Path) -> str | None:
        p = asset(ref, base)
        if p is None:
            return None
        mt = _INLINE_MIME.get(p.suffix.lower()) or mimetypes.guess_type(p.name)[0] or "application/octet-stream"
        return f"data:{mt};base64,{base64.b64encode(take(p)).decode('ascii')}"

    def css_urls(css: str, base: Path) -> str:
        def one(m):
            q, ref = m.group(1) or "", m.group(2)
            d = data_uri(ref, base)
            return f"url({q}{d}{q})" if d else m.group(0)
        return re.sub(r"""url\(\s*(['"]?)([^'")]+)\1\s*\)""", one, css)

    def attr(tag: str, name: str) -> re.Match | None:
        return re.search(r"""\s%s\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+))""" % name, tag, re.I)

    def attr_val(m: re.Match) -> str:
        return m.group(1) if m.group(1) is not None else (m.group(2) if m.group(2) is not None else m.group(3))

    def set_attr(tag: str, m: re.Match, value: str) -> str:
        return tag[:m.start()] + f' {m.group(0).strip().split("=", 1)[0].strip()}="{_attr_text(value)}"' + tag[m.end():]

    def script(m):
        # the script keeps its place and its attributes (defer, async, type=module); only src becomes data:
        tag = m.group(1)
        a = attr(tag, "src")
        if not a:
            return m.group(0)
        d = data_uri(attr_val(a), folder)
        if d is None:
            return m.group(0)
        return set_attr(tag, a, d) + "</script>"

    def link(m):
        tag = m.group(0)
        rel = attr(tag, "rel")
        href = attr(tag, "href")
        if not rel or not href:
            return tag
        rels = attr_val(rel).lower().split()
        if "stylesheet" in rels:
            p = asset(attr_val(href), folder)
            if p is None:
                return tag
            try:
                css = take(p).decode("utf-8")
            except UnicodeDecodeError:
                return tag
            media = attr(tag, "media")
            m_attr = f' media="{_attr_text(attr_val(media))}"' if media else ""
            css = re.sub(r"</(style)", r"<\\/\1", css_urls(css, p.parent), flags=re.I)
            return "<style" + m_attr + ">\n" + css + "\n</style>"
        if any(r in rels for r in ("icon", "apple-touch-icon", "preload", "image_src")):
            d = data_uri(attr_val(href), folder)
            return set_attr(tag, href, d) if d else tag
        return tag

    def media_tag(m):
        tag, name = m.group(0), m.group(1).lower()
        if name in ("video", "audio"):
            p = attr(tag, "poster")
            if p:
                d = data_uri(attr_val(p), folder)
                if d:
                    tag = set_attr(tag, p, d)
            return tag
        for an in ("src", "href", "xlink:href"):
            a = attr(tag, an)
            if a:
                d = data_uri(attr_val(a), folder)
                if d:
                    tag = set_attr(tag, a, d)
                break
        s = attr(tag, "srcset")
        if s:
            parts = []
            for item in attr_val(s).split(","):
                bits = item.strip().split(None, 1)
                if not bits:
                    continue
                d = data_uri(bits[0], folder)
                parts.append(" ".join([d or bits[0]] + bits[1:]))
            tag = set_attr(tag, attr(tag, "srcset"), ", ".join(parts))
        return tag

    def style_attr(m):
        q, val = m.group(1), m.group(2)
        return f" style={q}{css_urls(val, folder)}{q}"

    # scripts and style blocks first, so their bodies are not read as tags
    out, pos = [], 0
    for blk in re.finditer(r"(<script\b[^>]*>)(.*?)</script\s*>|(<style\b[^>]*>)(.*?)</style\s*>", html, re.I | re.S):
        out.append(("html", html[pos:blk.start()]))
        if blk.group(1) is not None:
            if blk.group(2).strip() == "":
                out.append(("raw", script(blk)))
            else:
                out.append(("raw", blk.group(0)))
        else:
            out.append(("raw", blk.group(3) + css_urls(blk.group(4), folder) + "</style>"))
        pos = blk.end()
    out.append(("html", html[pos:]))
    res = []
    for kind, chunk in out:
        if kind == "html":
            chunk = re.sub(r"<link\b[^>]*>", link, chunk, flags=re.I)
            chunk = re.sub(r"<(img|source|image|input|video|audio|track|embed)\b[^>]*>", media_tag, chunk, flags=re.I)
            chunk = re.sub(r"""\sstyle=(["'])(.*?)\1""", style_attr, chunk, flags=re.I | re.S)
        res.append(chunk)
    if not state["n"]:
        return raw, 0
    return "".join(res).encode("utf-8"), state["n"]


class Files:
    def __init__(self, roots: dict[str, str]):
        # label -> absolute path; only existing directories count
        self.roots = {k: Path(v).resolve() for k, v in roots.items() if v and Path(v).is_dir()}

    def resolve(self, raw: str) -> Path | None:
        """A path inside one of the roots, or None. Symlinks are followed before the check."""
        if not raw:
            return None
        try:
            p = Path(raw).expanduser()
            # a relative name ("world-map.html", "ops/x.md") is a path in the world, not in the bridge's cwd
            if not p.is_absolute() and "world" in self.roots:
                p = self.roots["world"] / p
            p = p.resolve()
        except Exception:
            return None
        for root in self.roots.values():
            try:
                p.relative_to(root)
                return p
            except ValueError:
                continue
        return None

    @staticmethod
    def kind(p: Path) -> str:
        if p.name.lower().endswith(ARCHIVE_ENDINGS):
            return "archive"
        s = p.suffix.lower()
        if s in KIND_BY_SUFFIX:
            return KIND_BY_SUFFIX[s]
        if s in TEXT_SUFFIXES or not s:
            return "text"
        return "other"

    # The markdown is the input, a visual is the output (hbar rule 2026-10-09). A note may have a
    # sidecar next to it, `<name>.view.html` (or `<name>.md.view.html`); the Files pane shows it first.
    @staticmethod
    def sidecar(p: Path) -> str | None:
        if p.suffix.lower() not in (".md", ".markdown"):
            return None
        for n in (p.with_suffix("").name + ".view.html", p.name + ".view.html"):
            c = p.with_name(n)
            try:
                if c.is_file():
                    return str(c)
            except OSError:
                pass
        return None

    # ---- finding the file a link means (hbar 2026-10-09: ops/<date>_hackathon-...-brief.md answered
    # 'not a path the reasoner can reach' from a link in an answer). resolve() stays strict (it is the
    # security check); locate() is the forgiving front door: it cleans what a message wraps around a
    # path, then tries every root, then a case-insensitive walk, then a bounded search by name.
    SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", ".next", "dist", "build", ".cache", "site-packages", "target", ".mypy_cache", ".pytest_cache"}
    SEARCH_ENTRIES = 80000
    SEARCH_SECONDS = 2.5

    @staticmethod
    def clean_ref(raw: str) -> str:
        s = (raw or "").strip()
        for _ in range(3):
            before = s
            s = s.strip().strip("`'\"<>").strip()
            if s.lower().startswith("file://"):
                s = s[7:]
            s = re.sub(r"#[^/]*$", "", s) if re.search(r"\.[A-Za-z0-9]{1,6}#[^/]*$", s) else s   # x.md#heading
            s = re.sub(r"(?<=[A-Za-z0-9_\]\)]):\d+(?::\d+)?$", "", s)                         # x.md:12 or :12:3
            s = s.rstrip(".,;:)]}>!?'\"*`")
            if s.startswith("./"):
                s = s[2:]
            if s == before:
                break
        return s

    def _ok(self, p: Path) -> Path | None:
        try:
            q = self.resolve(str(p))
            return q if q is not None and q.exists() else None
        except OSError:
            return None

    @staticmethod
    def _ci_child(base: Path, part: str) -> Path | None:
        c = base / part
        if c.exists():
            return c
        try:
            low = part.lower()
            for e in base.iterdir():
                if e.name.lower() == low:
                    return e
        except OSError:
            pass
        return None

    def _ci_under(self, base: Path, parts: list[str]) -> Path | None:
        cur = base
        for part in parts:
            if part in ("", "."):
                continue
            if part == "..":
                return None
            cur = self._ci_child(cur, part)
            if cur is None:
                return None
        return cur

    def _search(self, rel: str) -> Path | None:
        """A file whose path ends with `rel` (a bare name or a short relative path), found by a
        bounded walk, root by root; within a root the shallowest, then the newest."""
        want = rel.strip("/").lower()
        if not want or ".." in want.split("/"):
            return None
        deadline = time.monotonic() + self.SEARCH_SECONDS
        seen = 0
        order = [k for k in ("world", "work", "in", "out", "brain") if k in self.roots] + [k for k in self.roots if k not in ("world", "work", "in", "out", "brain")]
        for label in order:
            root = self.roots[label]
            best = None
            for dirpath, dirnames, filenames in os.walk(root):
                dirnames[:] = [d for d in dirnames if d not in self.SKIP_DIRS]
                seen += len(filenames) + len(dirnames)
                for fn in filenames:
                    if fn.lower() == want.rsplit("/", 1)[-1]:
                        fp = Path(dirpath) / fn
                        if ("/" + str(fp).lower()).endswith("/" + want):
                            try:
                                key = (len(fp.parts), -fp.stat().st_mtime)
                            except OSError:
                                continue
                            if best is None or key < best[0]:
                                best = (key, fp)
                if seen > self.SEARCH_ENTRIES or time.monotonic() > deadline:
                    break
            if best is not None:
                q = self._ok(best[1])
                if q is not None:
                    return q
            if seen > self.SEARCH_ENTRIES or time.monotonic() > deadline:
                break
        return None

    def locate(self, raw: str) -> Path | None:
        """Where a reference in a message points, or None. Always inside a root."""
        if not raw or not str(raw).strip():
            return None
        for c in dict.fromkeys([raw, self.clean_ref(raw)]):
            if not c:
                continue
            p = self.resolve(c)
            if p is not None and p.exists():
                return p
        c = self.clean_ref(raw)
        if not c:
            return None
        if c.startswith("~"):
            c = os.path.expanduser(c)
        parts = [x for x in c.split("/") if x]
        if c.startswith("/"):
            # a path from another machine ("/Users/hbar/hbar.world/ops/x.md", "/home/cc/world/ops/x.md"):
            # the longest tail that exists under one of our roots
            for i in range(1, len(parts)):
                for root in self.roots.values():
                    q = self._ok(root.joinpath(*parts[i:]))
                    if q is not None:
                        return q
            for i in range(0, len(parts)):
                for root in self.roots.values():
                    q = self._ci_under(root, parts[i:])
                    q = self._ok(q) if q is not None else None
                    if q is not None:
                        return q
            # the page joined a bare name to the wrong folder of the message (LINK-FIX-1, 2026-11-28:
            # every file of an answer pointed into the last folder it named): the file by its own
            # name, with as much of its folder as still matches, anywhere in the roots
            if len(parts) > 1 and Path(c).suffix:
                for k in dict.fromkeys(min(n, len(parts) - 1) for n in (3, 2, 1)):
                    q = self._search("/".join(parts[-k:]))
                    if q is not None:
                        return q
            return None
        order = [k for k in ("world", "work", "out", "in", "brain") if k in self.roots]
        for label in order:
            root = self.roots[label]
            q = self._ok(root.joinpath(*parts))
            if q is not None:
                return q
            if parts and parts[0].lower() in (label, root.name.lower(), "hbar.world") and len(parts) > 1:
                q = self._ok(root.joinpath(*parts[1:]))
                if q is not None:
                    return q
        for label in order:
            root = self.roots[label]
            q = self._ci_under(root, parts)
            q = self._ok(q) if q is not None else None
            if q is not None:
                return q
            if parts and parts[0].lower() in (label, root.name.lower(), "hbar.world") and len(parts) > 1:
                q = self._ci_under(root, parts[1:])
                q = self._ok(q) if q is not None else None
                if q is not None:
                    return q
        if not parts:
            return None
        # the page guessed a folder for a bare name and missed: find the file by its name anywhere
        # in the roots (world first, then the desk), with as much of the path as was given
        for tail in (parts, parts[-1:]):
            q = self._search("/".join(tail))
            if q is not None:
                return q
        # a fragment of a name (a link or a selection cut a name short: "ularization_2026-11-28.pdf"):
        # the one file whose name ends with it; two or more, or none, is no answer
        if len(parts) == 1:
            return self._suffix_search(parts[0])
        return None

    def _suffix_search(self, frag: str) -> Path | None:
        want = (frag or "").lower()
        if len(want) < 8 or "." not in want or "/" in want:
            return None
        deadline = time.monotonic() + self.SEARCH_SECONDS
        seen, hits = 0, []
        for root in self.roots.values():
            for dirpath, dirnames, filenames in os.walk(root):
                dirnames[:] = [d for d in dirnames if d not in self.SKIP_DIRS]
                seen += len(filenames) + len(dirnames)
                for fn in filenames:
                    if fn.lower().endswith(want) and fn.lower() != want:
                        hits.append(Path(dirpath) / fn)
                if len(hits) > 1 or seen > self.SEARCH_ENTRIES or time.monotonic() > deadline:
                    break
            if len(hits) > 1 or seen > self.SEARCH_ENTRIES or time.monotonic() > deadline:
                break
        if len(hits) != 1 or seen > self.SEARCH_ENTRIES or time.monotonic() > deadline:
            return None
        return self._ok(hits[0])

    def listing(self, raw: str | None) -> dict:
        if not raw:
            return {"path": None, "roots": [{"label": k, "path": str(v)} for k, v in self.roots.items()], "entries": []}
        p = self.locate(raw)
        if p is None or not p.exists():
            return {"error": "not a path the reasoner can reach"}
        if p.is_file():
            st = p.stat()
            d = {"path": str(p), "file": True, "size": st.st_size, "mtime": int(st.st_mtime), "kind": self.kind(p)}
            v = self.sidecar(p)
            if v:
                d["view"] = v
            return d
        entries = []
        try:
            for c in sorted(p.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower())):
                if c.name.startswith(".") and c.name not in (".hbar",):
                    continue
                try:
                    st = c.stat()
                except OSError:
                    continue
                ent = {"name": c.name, "dir": c.is_dir(), "size": 0 if c.is_dir() else st.st_size,
                       "mtime": int(st.st_mtime), "kind": "dir" if c.is_dir() else self.kind(c)}
                v = None if ent["dir"] else self.sidecar(c)
                if v:
                    ent["view"] = v
                entries.append(ent)
        except PermissionError:
            return {"error": "no permission to read this folder"}
        parent = str(p.parent) if self.resolve(str(p.parent)) else None
        return {"path": str(p), "parent": parent, "entries": entries[:2000],
                "roots": [{"label": k, "path": str(v)} for k, v in self.roots.items()]}

    # Files the person may rewrite from the console (2026-09-28): text inside the world, out or in,
    # never the brain repo, never .env or anything under .git, never a secret. A silent save: the
    # person's own edit of the person's own file needs no permit. Written atomically; group-writable
    # so the hands (a different user after the split) can rewrite what the bridge wrote.
    WRITE_ROOTS = ("world", "out", "in", "work")
    NEVER_NAMES = (".env", ".env.local", ".env.example", "git-credentials", ".netrc")
    WRITE_MAX = 4_000_000

    def writable(self, raw: str) -> tuple[Path | None, str]:
        p = self.resolve(raw)
        if p is None:
            return None, "not a path the reasoner can reach"
        if not any(p == r or r in p.parents for k, r in self.roots.items() if k in self.WRITE_ROOTS):
            return None, "only files in the world, out or in can be edited here"
        parts = p.parts
        if ".git" in parts or any(n in self.NEVER_NAMES or n.endswith(".secret") or n.endswith(".pem") or n.endswith(".key") for n in parts):
            return None, "not editable here: secrets and git internals stay closed"
        if p.exists() and not p.is_file():
            return None, "that is a folder"
        if self.kind(p) != "text":
            return None, "only text files are edited here"
        return p, ""

    def write(self, raw: str, text: str, expect_mtime: int | None = None) -> dict:
        p, why = self.writable(raw)
        if p is None:
            return {"ok": False, "error": why}
        if len(text.encode("utf-8")) > self.WRITE_MAX:
            return {"ok": False, "error": "too large to save from here"}
        if expect_mtime is not None and p.exists() and int(p.stat().st_mtime) != int(expect_mtime):
            return {"ok": False, "error": "changed on disk since you opened it; reload, then edit again", "conflict": True,
                    "mtime": int(p.stat().st_mtime)}
        if not p.parent.is_dir():
            return {"ok": False, "error": "the folder does not exist"}
        try:
            dfd = open_dir(p.parent)
            try:
                replace_file(dfd, p.name, text.encode("utf-8"), 0o664)
            finally:
                os.close(dfd)
        except OSError as e:
            return {"ok": False, "error": f"could not save: {e.strerror or e}"}
        st = p.stat()
        return {"ok": True, "path": str(p), "size": st.st_size, "mtime": int(st.st_mtime)}

    def recent(self, root_label: str = "out", n: int = 30) -> list:
        """Newest files under one root (the reasoner's outputs by default), for the pane's
        first view: what was just made, without hunting through folders."""
        root = self.roots.get(root_label)
        if root is None:
            return []
        found = []
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if not d.startswith(".") and d != "jobs"]
            for fn in filenames:
                if fn.startswith("."):
                    continue
                fp = Path(dirpath) / fn
                try:
                    st = fp.stat()
                except OSError:
                    continue
                found.append((st.st_mtime, fp, st.st_size))
        found.sort(key=lambda x: -x[0])
        out = []
        for mt, fp, sz in found[:n]:
            e = {"path": str(fp), "name": fp.name, "dir": str(fp.parent), "size": sz, "mtime": int(mt), "kind": self.kind(fp)}
            v = self.sidecar(fp)
            if v:
                e["view"] = v
            out.append(e)
        return out

    def office(self, handler, raw: str) -> None:
        """An Office file (pptx, docx, xlsx) as one self-contained page; no scripts may run in it."""
        import cc_office
        p = self.resolve(raw)
        if p is None or not p.is_file() or self.kind(p) != "office":
            body = b'{"error": "not an office file the reasoner can reach"}'
            handler.send_response(404); handler.send_header("Content-Type", "application/json")
            handler.send_header("Content-Length", str(len(body))); handler.end_headers(); handler.wfile.write(body)
            return
        if not os.access(p, os.R_OK):
            body = b'{"error": "the reasoner wrote this file closed to the bridge; ask it: open the file to the group (chmod g+r)"}'
            handler.send_response(403); handler.send_header("Content-Type", "application/json")
            handler.send_header("Content-Length", str(len(body))); handler.end_headers(); handler.wfile.write(body)
            return
        body = cc_office.to_html(p)
        handler.send_response(200)
        handler.send_header("Content-Type", "text/html; charset=utf-8")
        handler.send_header("Content-Length", str(len(body)))
        handler.send_header("Cache-Control", "no-store")
        handler.send_header("X-Content-Type-Options", "nosniff")
        # pictures are inline data; nothing loads from elsewhere and nothing runs
        handler.send_header("Content-Security-Policy", "sandbox; default-src 'none'; img-src data:; style-src 'unsafe-inline'")
        handler.end_headers()
        handler.wfile.write(body)

    def serve(self, handler, raw: str) -> None:
        """Stream a file with the right type; honour a single byte range."""
        p = self.resolve(raw)
        if p is None or not p.is_file():
            body = b'{"error": "not a file the reasoner can reach"}'
            handler.send_response(404); handler.send_header("Content-Type", "application/json")
            handler.send_header("Content-Length", str(len(body))); handler.end_headers(); handler.wfile.write(body)
            return
        if not os.access(p, os.R_OK):
            # the hands wrote it closed; the post-write hook opens new files, this covers older ones (2026-10-01)
            body = b'{"error": "the reasoner wrote this file closed to the bridge; ask it: open the file to the group (chmod g+r)"}'
            handler.send_response(403); handler.send_header("Content-Type", "application/json")
            handler.send_header("Content-Length", str(len(body))); handler.end_headers(); handler.wfile.write(body)
            return
        try:
            f = open(p, "rb")
        except OSError:
            body = b'{"error": "could not open the file"}'
            handler.send_response(404); handler.send_header("Content-Type", "application/json")
            handler.send_header("Content-Length", str(len(body))); handler.end_headers(); handler.wfile.write(body)
            return
        with f:
            if (p.suffix.lower() in (".html", ".htm") and not handler.headers.get("Range")
                    and inline_scope(p, self.roots.get("out"), self.roots.values())):
                size = p.stat().st_size
                if size <= INLINE_PAGE_MAX:
                    body, n = inline_page(f.read(), p, self.resolve)
                    if n:
                        import io
                        self._stream(handler, p.name, len(body), io.BytesIO(body))
                        return
                    f.seek(0)
            self._stream(handler, p.name, p.stat().st_size, f)

    def _stream(self, handler, name: str, size: int, f) -> None:
        """Send an open, seekable file object as `name` (its type from the name): one byte range honoured,
        html and svg sandboxed. The raw door and the archive door both send through here, so a member out
        of an archive carries exactly the headers the same file on disk would."""
        ctype = mimetypes.guess_type(name)[0] or ("text/plain; charset=utf-8" if self.kind(Path(name)) == "text" else "application/octet-stream")
        start, end = 0, size - 1
        rng = handler.headers.get("Range", "")
        m = re.match(r"bytes=(\d*)-(\d*)$", rng.strip())
        partial = False
        if m and size > 0:
            a, b = m.group(1), m.group(2)
            if a:
                start = int(a); end = int(b) if b else size - 1
            elif b:
                start = max(0, size - int(b))
            start = min(start, size - 1); end = min(end, size - 1)
            partial = True
        length = max(0, end - start + 1)
        safe_name = re.sub(r'["\\\r\n]', "_", name)
        handler.send_response(206 if partial else 200)
        handler.send_header("Content-Type", ctype)
        handler.send_header("Accept-Ranges", "bytes")
        handler.send_header("Content-Length", str(length))
        handler.send_header("Cache-Control", "no-store")
        handler.send_header("Content-Disposition", f'inline; filename="{safe_name}"')
        handler.send_header("X-Content-Type-Options", "nosniff")
        if ctype.split(";")[0].strip() in ("text/html", "application/xhtml+xml", "image/svg+xml"):
            # audit 2026-11-13 (app-files-save-html-runs-unsandboxed-on-console-origin): a desk page opened
            # top level (a Telegram link, a new tab) runs in an opaque origin and cannot read the console.
            handler.send_header("Content-Security-Policy", "sandbox allow-scripts allow-popups allow-downloads")
        if partial:
            handler.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        handler.end_headers()
        try:
            if start:
                f.seek(start)
            left = length
            while left > 0:
                chunk = f.read(min(1 << 16, left))
                if not chunk:
                    break
                handler.wfile.write(chunk)
                left -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass

    # ---- archives (FILES-ARCHIVE-1, 2026-11-28) ----
    # GET /cc/files/archive?path=<archive>: what is inside, read with the standard library, nothing extracted.
    # GET /cc/files/member?path=<archive>&name=<member>: that ONE member streamed out of the archive, with the
    # raw door's headers. The archive passes resolve() like any served file; a member name is only looked up,
    # never joined to a path on disk, and one with an absolute path, a "..", a link or a device is refused.

    @staticmethod
    def _member_name_ok(name: str) -> bool:
        if not name or len(name) > 1024 or "\x00" in name:
            return False
        n = name.replace("\\", "/")
        if n.startswith("/") or re.match(r"^[A-Za-z]:", n):
            return False
        return ".." not in n.split("/")

    def _archive_path(self, raw: str) -> tuple[Path | None, int, str]:
        p = self.resolve(raw)
        if p is None or not p.is_file():
            return None, 404, "not a file the reasoner can reach"
        if self.kind(p) != "archive":
            return None, 400, "not an archive (tar, tar.gz, tgz, tar.bz2, tar.xz or zip)"
        if not os.access(p, os.R_OK):
            return None, 403, "the reasoner wrote this file closed to the bridge; ask it: open the file to the group (chmod g+r)"
        return p, 200, ""

    @staticmethod
    def _damaged(e: Exception) -> str:
        return f"this archive could not be read; it looks damaged or cut short ({type(e).__name__}: {str(e)[:160] or 'no detail'})"

    def archive_list(self, raw: str) -> tuple[int, dict]:
        """(status, {path, size, mtime, files, bytes, entries:[{name, size, dir, kind, link?}], more})."""
        import tarfile, zipfile, zlib
        p, code, why = self._archive_path(raw)
        if p is None:
            return code, {"error": why}
        entries, files, total, seen = [], 0, 0, 0
        try:
            if p.name.lower().endswith(".zip"):
                with zipfile.ZipFile(p) as z:
                    for i in z.infolist():
                        isdir = i.is_dir()
                        mode = (i.external_attr >> 16) & 0xFFFF
                        # no type bits (a zip made off unix) reads as a plain file; a link or device is marked
                        link = bool(stat_mod.S_IFMT(mode)) and not (stat_mod.S_ISREG(mode) or stat_mod.S_ISDIR(mode))
                        seen += 1
                        if not isdir:
                            files += 1; total += i.file_size
                        if len(entries) < ARCHIVE_LIST_MAX:
                            entries.append({"name": i.filename, "size": i.file_size, "dir": isdir,
                                            "kind": "dir" if isdir else ("link" if link else self.kind(Path(i.filename.rstrip("/") or "x")))})
            else:
                with tarfile.open(p, "r:*") as t:
                    for m in t:
                        isdir = m.isdir()
                        link = not (m.isreg() or isdir)
                        seen += 1
                        if m.isreg():
                            files += 1; total += m.size
                        if len(entries) < ARCHIVE_LIST_MAX:
                            entries.append({"name": m.name + ("/" if isdir and not m.name.endswith("/") else ""), "size": m.size if m.isreg() else 0,
                                            "dir": isdir, "kind": "dir" if isdir else ("link" if link else self.kind(Path(m.name or "x")))})
        except (tarfile.TarError, zipfile.BadZipFile, zipfile.LargeZipFile, EOFError, zlib.error, OSError, ValueError, NotImplementedError) as e:
            return 422, {"error": self._damaged(e), "path": str(p)}
        for e in entries:
            if not self._member_name_ok(e["name"].rstrip("/")):
                e["unsafe"] = True
        st = p.stat()
        return 200, {"path": str(p), "size": st.st_size, "mtime": int(st.st_mtime), "files": files, "bytes": total,
                     "entries": entries, "more": seen - len(entries)}

    def archive_member(self, handler, raw: str, name: str) -> None:
        """Stream one member of an archive (see above)."""
        import tarfile, zipfile, zlib
        def refuse(code: int, msg: str) -> None:
            body = json.dumps({"error": msg}).encode()
            handler.send_response(code); handler.send_header("Content-Type", "application/json")
            handler.send_header("Content-Length", str(len(body))); handler.end_headers(); handler.wfile.write(body)
        p, code, why = self._archive_path(raw)
        if p is None:
            return refuse(code, why)
        if not self._member_name_ok(name or ""):
            return refuse(400, "refused: a member name with an absolute path or '..' is never streamed")
        try:
            if p.name.lower().endswith(".zip"):
                with zipfile.ZipFile(p) as z:
                    try:
                        i = z.getinfo(name)
                    except KeyError:
                        return refuse(404, "no such file in this archive")
                    mode = (i.external_attr >> 16) & 0xFFFF
                    if i.is_dir():
                        return refuse(400, "that is a folder in the archive")
                    if stat_mod.S_IFMT(mode) and not stat_mod.S_ISREG(mode):
                        return refuse(400, "refused: links and devices inside an archive are never streamed")
                    if i.file_size > ARCHIVE_MEMBER_MAX:
                        return refuse(413, f"too large to stream out of the archive ({i.file_size // 1048576} MB, the cap is {ARCHIVE_MEMBER_MAX // 1048576} MB); download the archive")
                    with z.open(i) as f:
                        self._stream(handler, name.rsplit("/", 1)[-1], i.file_size, f)
            else:
                with tarfile.open(p, "r:*") as t:
                    try:
                        m = t.getmember(name)
                    except KeyError:
                        return refuse(404, "no such file in this archive")
                    if m.isdir():
                        return refuse(400, "that is a folder in the archive")
                    if not m.isreg():
                        return refuse(400, "refused: links and devices inside an archive are never streamed")
                    if m.size > ARCHIVE_MEMBER_MAX:
                        return refuse(413, f"too large to stream out of the archive ({m.size // 1048576} MB, the cap is {ARCHIVE_MEMBER_MAX // 1048576} MB); download the archive")
                    f = t.extractfile(m)
                    if f is None:
                        return refuse(400, "refused: not a regular file")
                    with f:
                        self._stream(handler, name.rsplit("/", 1)[-1], m.size, f)
        except (tarfile.TarError, zipfile.BadZipFile, zipfile.LargeZipFile, EOFError, zlib.error, ValueError, NotImplementedError) as e:
            return refuse(422, self._damaged(e))
        except (BrokenPipeError, ConnectionResetError):
            pass


# Working pages on the console origin (2026-11-16, COURT-8). The 2026-11-13 audit fix sandboxes every desk HTML
# file under /cc/files/raw, so a page the brain's own scripts build (the court, which reads state.json every 3 s
# and posts rulings to /cc/chat) ran in an opaque origin: its fetches carried Origin null and foreign_page refused
# them, and its localStorage outbox threw. /cc/page/<name>/ serves only <out>/<name>/index.html for a name on a
# fixed list, behind the console login, without the sandbox header. Nothing in the URL is a path: the name is one
# lowercase word, the file is fixed per name. /cc/page/<name>/<file> serves a sibling from that page's own folder
# (one segment, no dot files, read-only); a sibling html or svg keeps the sandbox, so only index.html is active
# on the console origin. An app's files.save lands in out/<date>/, never in a page folder.
PAGE_NAMES = ("court", "sky", "replay", "film", "visits", "rooms")   # film: FILM-PAGE-1 2026-11-18, free writing to a cut film; rooms: ART-1 2026-11-23, /cc/page/rooms/<track>/
PAGE_NAME_RE = re.compile(r"[a-z][a-z0-9-]{0,31}")
PAGE_FILE_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")
PAGE_ACTIVE = ("text/html", "application/xhtml+xml", "image/svg+xml")


class Pages:
    def __init__(self, out_dir, names=None):
        self.out = Path(out_dir)
        env = (os.environ.get("CC_PAGES") or "").strip()
        raw = names if names is not None else ([n.strip() for n in env.split(",")] if env else PAGE_NAMES)
        # CC_PAGES_EXTRA (EXTEND-1, 2026-12-19): an instance adds its own working pages to the shipped list
        # without repeating it (CC_PAGES still replaces the whole list). Same name rule, same folder rule.
        extra = (os.environ.get("CC_PAGES_EXTRA") or "").strip() if names is None else ""
        if extra:
            raw = tuple(raw) + tuple(n.strip() for n in extra.split(","))
        self.names = tuple(dict.fromkeys(n for n in raw if PAGE_NAME_RE.fullmatch(n or "")))

    def path(self, name: str, sub: str = "") -> Path | None:
        """The file for /cc/page/<name>[/<sub>], or None. Symlinks out of the page folder are refused."""
        if name not in self.names or not PAGE_NAME_RE.fullmatch(name):
            return None
        sub = sub or "index.html"
        # INLINE-1 (2026-11-23): one folder level inside a page, so <out>/court/tasks/index.html is the page
        # /cc/page/court/tasks/ on the console origin (talk in place needs the console's doors; /cc/files/raw
        # stays an opaque origin). The folder is the page's own, written by the same hands as the page.
        folder, _, leaf = sub.rpartition("/")
        if folder and not leaf:
            leaf, sub = "index.html", folder + "/index.html"
        if folder and not PAGE_NAME_RE.fullmatch(folder):
            return None
        if folder and not (self.out / name / folder / "index.html").is_file():
            return None   # only a sub-page (a folder with its own index.html); a data folder like court/d/ stays closed
        if not PAGE_FILE_RE.fullmatch(leaf) or ".." in leaf:
            return None
        try:
            real_folder = (self.out / name / folder).resolve(strict=True) if folder else (self.out / name).resolve(strict=True)
            real = (self.out / name / sub).resolve(strict=True)
        except (OSError, RuntimeError):
            return None
        want = self.out.resolve() / name / folder if folder else self.out.resolve() / name
        if real_folder != want or real.parent != real_folder or not real.is_file():
            return None
        return real

    def is_folder(self, name: str, folder: str) -> bool:
        """A sub-page folder of a page (it has its own index.html)."""
        return bool(PAGE_NAME_RE.fullmatch(folder or "")) and self.path(name, folder + "/index.html") is not None

    def serve(self, handler, name: str, sub: str = "") -> None:
        p = self.path(name, sub)
        if p is None:
            body = b'{"error": "no such page"}'
            handler.send_response(404); handler.send_header("Content-Type", "application/json")
            handler.send_header("Content-Length", str(len(body))); handler.end_headers(); handler.wfile.write(body)
            return
        try:
            data = p.read_bytes()
        except OSError:
            body = b'{"error": "the page is closed to the bridge (chmod g+r)"}'
            handler.send_response(403); handler.send_header("Content-Type", "application/json")
            handler.send_header("Content-Length", str(len(body))); handler.end_headers(); handler.wfile.write(body)
            return
        ctype = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype == "application/json":
            ctype += "; charset=utf-8"
        handler.send_response(200)
        handler.send_header("Content-Type", ctype)
        handler.send_header("Content-Length", str(len(data)))
        handler.send_header("Cache-Control", "no-store")
        handler.send_header("X-Content-Type-Options", "nosniff")
        if ((sub or "index.html").rpartition("/")[2] or "index.html") != "index.html" and ctype.split(";")[0] in PAGE_ACTIVE:
            # a sibling page stays an ordinary desk page: opaque origin
            handler.send_header("Content-Security-Policy", "sandbox allow-scripts allow-popups allow-downloads")
        else:
            # the page itself: same origin, never framed by another site
            handler.send_header("Content-Security-Policy", "frame-ancestors 'self'")
            handler.send_header("X-Frame-Options", "SAMEORIGIN")
        handler.end_headers()
        try:
            handler.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass


# A finished job's result (2026-11-13, JOBCARD-1, hbar: "I WANT LINK/VISUAL/RESULT SEEN IMMEDIATELY AFTER
# AGENTS COMPLETE"): its final text, rc, measured seconds and the files it made, so the card shows it at
# once and nobody has to ask a reasoner to read the log. A claude job sends its answer to a file with
# `> /home/hands/out/<date>/<tag>.out`; on finish the bridge appends that file to the job's log under
# RESULT_MARK, so the log alone holds the result even when the file moves.
RESULT_MARK = "# result from "
RESULT_CHARS = 1500            # the text kept on the record (the card shows its first lines; "more" reads the rest)
RESULT_FULL = 200_000          # "more" reads this much
RESULT_FILES = 6
_ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
# lines the claude CLI writes to stderr before its answer (a settings rule it warns about); not the result
_PRELUDE = re.compile(r"^(Permission (allow|deny|ask) rule \(|Warning: )")
# JOBS-SURVIVE 2026-11-16: the Claude Code warnings a job prints before its own output; never a job's error line
JOB_NOISE = re.compile(r"^Permission (allow|deny|ask) rule \(.*is not matched by file permission checks")
# the cc-job header line, also when a byte-cut tail starts inside it and its "# " is gone
_JOB_HEADER = re.compile(r"^(# )?J\d+ \d{4}-\d\d-\d\dT[\d:]+Z in ")
_ERRORISH = re.compile(r"(error|traceback|fatal|failed|refused|denied|not found|no such|exception)", re.I)


# MODELS-1 (2026-12-22): the same words cc_open.RAW_ERROR catches in a turn; a job's visible line says the plain one.
MODEL_NOT_AVAILABLE = "That model is not available on this seat."
_MODEL_ERR = re.compile(r"issue with the selected model|may not exist or you may not have access|"
                        r"--model to pick a different model|model[_ ]not[_ ]found|model is not supported when using Codex",
                        re.IGNORECASE)


def job_lines(tail: str) -> list:
    """A job's output lines worth showing: no blank lines, no cc-job header ("# ..."), no known warnings."""
    return [l for l in str(tail or "").splitlines()
            if l.strip() and not l.startswith("# ") and not JOB_NOISE.match(l.strip()) and not _JOB_HEADER.match(l)]


def job_error_line(lines: list) -> str:
    """The first line that reads as an error, else the last line, else ""."""
    for l in lines:
        if _ERRORISH.search(l):
            return l
    return lines[-1] if lines else ""


def job_redirect(command: str, out_dir: Path) -> Path | None:
    """The file a command sends its stdout to, when it has exactly one `> <path>` (or `>> <path>`) and the
    path is under out_dir; None otherwise. `2>`, `&>` and `>&` are not stdout redirects of that kind."""
    try:
        toks = shlex.split(command or "", posix=True)
    except ValueError:
        return None
    hits = []
    for i, t in enumerate(toks):
        m = re.fullmatch(r"(>>?)(.*)", t)
        if not m:
            continue
        target = m.group(2) or (toks[i + 1] if i + 1 < len(toks) else "")
        if target.startswith("&") or not target:
            continue
        hits.append(target)
    if len(hits) != 1:
        return None
    try:
        p = Path(hits[0]).expanduser().resolve()
        root = Path(out_dir).resolve()
    except OSError:
        return None
    return p if p == root or root in p.parents else None


def _clean(text: str) -> str:
    """Terminal output as it would read: escapes gone, a line rewritten with \\r keeps its last state."""
    lines = []
    for ln in _ANSI.sub("", text).split("\n"):
        parts = [x for x in ln.split("\r") if x.strip()]
        lines.append(parts[-1] if parts else ("" if "\r" in ln else ln))
    return "\n".join(lines).strip()


def _read(p: Path, n: int, tail: bool = False) -> tuple[str, int]:
    try:
        # audit 2026-11-13: never follow a link the hands planted where a log or a result should be
        fd = os.open(str(p), os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd, "rb") as f:
            size = os.fstat(f.fileno()).st_size
            if tail and size > n:
                f.seek(size - n)
            data = f.read(n)
        return data.decode("utf-8", "replace"), size
    except OSError:
        return "", 0


def job_files(started: float, ended: float, out_dir: Path, prefer: str = "", exclude=(), n: int = RESULT_FILES,
              walk_max: int = 20000) -> list:
    """Up to n files written under out/<date>/ between a job's start and end, images first, then newest;
    only the job's own folder (out/<date>/<prefer>/) when it wrote there. `exclude`: paths not to list
    (its own result file, other jobs' result files)."""
    out_dir = Path(out_dir)
    lo, hi = float(started) - 2, float(ended) + 2
    days = {time.strftime("%Y-%m-%d", time.gmtime(t)) for t in (lo, hi)}
    skip = {os.path.realpath(str(x)) for x in exclude}
    seen, found = 0, []
    for day in sorted(days):
        stack = [out_dir / day]
        while stack and seen < walk_max:
            d = stack.pop()
            try:
                it = list(os.scandir(d))
            except OSError:
                continue
            for e in it:
                seen += 1
                if e.name.startswith("."):
                    continue
                try:
                    if e.is_dir(follow_symlinks=False):
                        stack.append(Path(e.path))
                        continue
                    if not e.is_file(follow_symlinks=False):
                        continue
                    st = e.stat(follow_symlinks=False)
                except OSError:
                    continue
                if lo <= st.st_mtime <= hi and os.path.realpath(e.path) not in skip:
                    found.append((e.path, st.st_mtime, st.st_size))
    own = tuple(str(out_dir / d / prefer) + os.sep for d in days) if prefer else ()

    def mine(path: str) -> bool:
        return bool(own) and path.startswith(own)

    found = [x for x in found if mine(x[0])] or found   # its own folder, when it wrote there; others ran beside it
    found.sort(key=lambda x: (Files.kind(Path(x[0])) != "image", -x[1]))
    return [{"path": p, "name": os.path.basename(p), "kind": Files.kind(Path(p)), "size": s,
             "mtime": int(m)} for p, m, s in found[:n]]


def job_result(rec: dict, out_dir: Path, full: bool = False, exclude=()) -> dict:
    """{text, more, source, rc, secs, files}: the job's final text (what its command redirected, else its
    log without the two header lines; the start of a redirected answer, the end of a plain log), its exit
    code, measured seconds, and the files it made. `full`: up to RESULT_FULL characters instead of RESULT_CHARS."""
    out_dir = Path(out_dir)
    cap = RESULT_FULL if full else RESULT_CHARS
    log = Path(str(rec.get("log") or ""))
    # the record keeps 1000 characters of the command; the redirect found at start is kept beside it
    redir = Path(rec["out_file"]) if rec.get("out_file") else job_redirect(str(rec.get("command") or ""), out_dir)
    text, source, from_log_tail = "", "", False
    raw, _ = _read(log, RESULT_FULL * 2, tail=True) if rec.get("log") else ("", 0)
    if RESULT_MARK in raw:                      # the bridge copied the redirected answer into the log
        head, _, rest = raw.rpartition(RESULT_MARK)
        first, _, body = rest.partition("\n")
        text, source = body, first.strip()
    elif redir is not None and redir.is_file():
        text, _ = _read(redir, RESULT_FULL)
        source = str(redir)
    elif raw:
        lines = raw.split("\n")
        if len(lines) > 1 and lines[0].startswith("# ") and lines[1].startswith("# "):
            lines = lines[2:]               # the header cc-job wrote: id, time, folder; the command
        text, source, from_log_tail = "\n".join(lines), str(log), True
    text = _clean(text)
    while _PRELUDE.match(text):
        text = text.partition("\n")[2].lstrip("\n")
    more = len(text) > cap
    if more:
        text = ("…" + text[-cap:]) if from_log_tail else (text[:cap] + "…")
    started, ended = rec.get("started"), rec.get("ended")
    secs = int(float(ended) - float(started)) if started and ended else None
    files = []
    if started and ended:
        skip = set(str(x) for x in exclude) | {str(log)} | ({str(redir)} if redir else set())
        files = job_files(started, ended, out_dir, prefer=redir.stem if redir else "", exclude=skip)
    return {"text": text, "more": more, "source": source, "rc": rec.get("rc"), "secs": secs, "files": files}


class Jobs:
    """Commands that outlive a turn. One registry file; one log per job.

    Each job carries the thread whose hands started it (2026-10-11): cc-job sends CC_THREAD_ID
    and CC_RUN_ID from the reasoner's environment (the bridge sets both when it spawns a turn).
    A thread is only known once its first turn has been recorded, so a job started in a brand new
    conversation arrives with the run id alone; `resolve(run_id)` asks the bridge's run registry
    for the thread later, on finish and on every read. A finished job is handed to its own
    thread's page once (`take_unseen(thread)`); other pages only see it in `unseen_others`,
    never as a tile in their conversation. The board lists every job regardless."""

    UNKNOWN = "unknown"
    UNSEEN_TTL = 24 * 3600      # a finished job nobody took stops being "unseen" after a day

    def __init__(self, out_dir: Path, env_fn, wrap=None, resolve=None, on_end=None, guard=None, max_running=None):
        self.on_end = on_end      # called with the finished record (the spend meter, 2026-10-17)
        # jobs running at once (2026-11-06, docs/MEMBER_LIMITS.md): CC_MAX_JOBS, set for a member on a shared
        # box by root's limits-<m>.env; 0 or unset = no cap (a brain alone on its box, as before)
        try:
            self.max_running = int(os.environ.get("CC_MAX_JOBS") or 0) if max_running is None else int(max_running)
        except ValueError:
            self.max_running = 1      # a cap that does not parse is the strictest one, not none
        # command -> the command to run, or raises with the reason (2026-10-19: a claude started by a
        # job gets the turn's permission hook and may not loosen the owner's posture; cc_guard.check_job)
        self.guard = guard
        self.out = Path(out_dir)
        self.dir = out_dir / "jobs"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.reg = self.dir / "jobs.json"
        self.env_fn = env_fn
        self.wrap = wrap or (lambda argv: argv)   # runs the job as another user when the bridge says so
        self.resolve = resolve or (lambda run_id: None)   # run id -> thread id, when the bridge knows it by now
        self.lock = threading.Lock()
        self.unseen: set[str] = set()
        self.results: dict = {}      # id -> result read for a record that has none stored
        self.watching: set[str] = set()   # ids a thread of this bridge waits on (started here, or adopted)
        self.settled: set[str] = set()    # ids whose end this bridge has handed on

    @classmethod
    def known(cls, thread) -> bool:
        return bool(thread) and str(thread) != cls.UNKNOWN

    def _load(self) -> list:
        """The registry's records. JOBS-CACHE-1 (2026-12-07): the file is parsed once per version of it, not once
        per read. At 1228 jobs (2.4 MB) one parse took 43 ms with the lock held, every /cc/health, /cc/activity
        and /cc/jobs poll paid it at least once, and with a few pages open the bridge fell behind: /cc/health
        answered after more than a minute and the chat page said the bridge was not answering. The version is the
        file's inode, size and mtime (every writer here replaces the file, so the inode changes); each caller
        gets its own copies of the records, so a record changed and not saved never reaches the next reader."""
        try:
            fd = open_dir(self.dir)
            try:
                st = os.stat(self.reg.name, dir_fd=fd, follow_symlinks=False)
                key = (st.st_ino, st.st_size, st.st_mtime_ns)
                hit = getattr(self, "_reg_cache", None)
                if hit is not None and hit[0] == key:
                    return [dict(r) for r in hit[1]]
                items = json.loads(read_file(fd, self.reg.name))
            finally:
                os.close(fd)
            items = [r for r in items if isinstance(r, dict) and self.ID.match(str(r.get("id") or ""))] \
                if isinstance(items, list) else []
            # a file younger than 2 s is not kept: a rewrite in place within the mtime's grain could hide behind it
            if time.time() - st.st_mtime > 2:
                self._reg_cache = (key, items)
            return [dict(r) for r in items]
        except Exception:
            return []

    def _save(self, items: list) -> None:
        fd = open_dir(self.dir, create=True)
        try:
            replace_file(fd, self.reg.name, json.dumps(items, indent=1).encode(), 0o664)
        finally:
            os.close(fd)

    ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")   # a log name in the jobs folder, never a path

    def _log_path(self, jid: str) -> Path:
        """A job's log is named by its id in the jobs folder; never the "log" field of the hands-writable registry."""
        return self.dir / f"{jid}.log"

    def _fill(self, rec: dict) -> dict:
        """The record with its thread resolved through the run, when it was unknown at start."""
        if not self.known(rec.get("thread")) and rec.get("run"):
            t = None
            try:
                t = self.resolve(rec["run"])
            except Exception:  # noqa: BLE001
                t = None
            if t:
                rec = dict(rec, thread=str(t))
        return rec

    # A job's own system (SEQ-1113, 2026-11-28): `cc-job run -s <system>` files the job itself, so the board stops
    # guessing it from the title's tag or the brief. A registry-id-shaped word or nothing; the board still checks it
    # against the registry (cc_systems._jobs), so an unknown word falls back to the old filing.
    SYSTEM = re.compile(r"^[a-z0-9][a-z0-9._-]{0,47}$")

    @classmethod
    def system_of(cls, system) -> str | None:
        s = str(system or "").strip().lower()
        return s if cls.SYSTEM.match(s) else None

    def start(self, command: str, cwd: str | None, title: str = "", thread: str | None = None, run: str | None = None,
              system: str | None = None) -> dict:
        command = (command or "").strip()
        if system not in (None, "") and self.system_of(system) is None:
            return {"error": f"not a system name: {str(system)[:60]!r} (a registry id such as hbar.media or world)"}
        system = self.system_of(system)
        if not command:
            return {"error": "empty command"}
        if re.search(r"(^|[\s;&|(])sudo(\s|$)", command):
            return {"error": "jobs never run sudo; ask for that in the chat so it gets a card"}
        run_cmd = command
        if self.guard is not None:
            try:
                run_cmd = self.guard(command)
            except Exception as e:  # noqa: BLE001  (a guard that fails, refuses)
                return {"error": str(e) or type(e).__name__}
        wd = Path(cwd).expanduser() if cwd else None
        if wd is not None and not wd.is_dir():
            return {"error": f"no such folder: {wd}"}
        thread = str(thread or "").strip()[:80] or None
        run = str(run or "").strip()[:40] or None
        if not self.known(thread) and run:
            try:
                thread = str(self.resolve(run) or "") or None
            except Exception:  # noqa: BLE001
                thread = None
        if self.max_running > 0:
            self._reap()          # a job whose process is gone no longer counts
        with self.lock:
            items = self._load()
            running = sum(1 for r in items if r.get("ended") is None)
            if self.max_running > 0 and running >= self.max_running:
                return {"error": f"{running} jobs are running, the most this brain may run at once "
                                 f"(CC_MAX_JOBS={self.max_running}); wait for one to end"}
            # a new log, never through a link and never an existing file (a planted name moves on to the next)
            try:
                dfd = open_dir(self.dir, create=True)
            except OSError as e:
                return {"error": f"could not open the jobs folder: {e.strerror or e}"}
            try:
                n, t0, lfd = len(items) + 1, int(time.time()), None
                for k in range(50):
                    jid = f"J{t0}{n + k:03d}"
                    try:
                        lfd = create_new(dfd, f"{jid}.log", 0o664)
                        break
                    except FileExistsError:
                        continue
                    except OSError as e:
                        return {"error": f"could not create the job log: {e.strerror or e}"}
            finally:
                os.close(dfd)
            if lfd is None:
                return {"error": "could not create the job log: every next name is taken"}
            log = self._log_path(jid)
            lf = os.fdopen(lfd, "ab")
            lf.write(f"# {jid} {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} in {wd or os.getcwd()}\n# {command}\n".encode()
                     + (f"# system: {system}\n".encode() if system else b""))
            lf.flush()
            try:
                proc = subprocess.Popen(self.wrap(self.shell(run_cmd, self._rc_path(jid))), cwd=str(wd) if wd else None, env=self.env_fn(),
                                        stdout=lf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
            except Exception as e:  # noqa: BLE001
                lf.close()
                return {"error": f"could not start: {type(e).__name__}"}
            rec = {"id": jid, "title": (title or command)[:120], "command": command[:1000], "cwd": str(wd) if wd else None,
                   "pid": proc.pid, "started": int(time.time()), "ended": None, "rc": None, "log": str(log),
                   "thread": thread if self.known(thread) else self.UNKNOWN, "run": run}
            if system:
                rec["system"] = system
            redir = job_redirect(command, self.out)
            if redir is not None:
                rec["out_file"] = str(redir)
            items.append(rec)
            self._save(items)
            self._write_pid(jid, proc.pid)
            self.watching.add(jid)

        def _wait():
            rc = proc.wait()
            ended = int(time.time())
            with self.lock:              # the end first, so a read in between never marks it lost
                cur = self._load()
                for r in cur:
                    if r["id"] == jid:
                        r["ended"] = ended; r["rc"] = rc; r.pop("lost", None)
                        # by now the turn that started it has usually recorded its thread
                        r["thread"] = self._fill(r).get("thread") or self.UNKNOWN
                self._save(cur)
            self._keep_result(lf, command)
            lf.close()
            self._settle(jid)
        threading.Thread(target=_wait, daemon=True).start()
        return rec

    # ---- jobs outlive the bridge (JOBS-SURVIVE, hbar 2026-11-16: "what are al these failures!") ----
    # The bridge restarted at 2026-11-15 21:54:42Z; five jobs ran on, wrote full reports, and were shown FAILED
    # because the `_wait` that would have read their exit code died with the old bridge. Now the job's own shell
    # writes its exit code to <id>.rc beside its log (as the hands, so it survives any restart), the bridge
    # writes <id>.pid, and a starting bridge re-adopts every job still running and watches it to its end.

    @staticmethod
    def shell(run_cmd: str, rc_path: Path) -> list:
        """The argv a job runs: its command in a login bash, then its exit code written to rc_path (via a
        temporary name, so a reader never sees half a number) and returned as the job's own exit code."""
        script = ('bash -lc "$1"; rc=$?; printf \'%s\\n\' "$rc" > "$2.tmp" 2>/dev/null && mv -f "$2.tmp" "$2" 2>/dev/null; '
                  'exit "$rc"')
        return ["bash", "-c", script, "cc-job", run_cmd, str(rc_path)]

    def _rc_path(self, jid: str) -> Path:
        return self.dir / f"{jid}.rc"

    def _write_pid(self, jid: str, pid: int) -> None:
        try:
            dfd = open_dir(self.dir)
            try:
                replace_file(dfd, f"{jid}.pid", f"{int(pid)}\n".encode(), 0o664)
            finally:
                os.close(dfd)
        except OSError:
            pass

    def _read_small(self, name: str) -> str | None:
        try:
            dfd = open_dir(self.dir)
            try:
                return read_file(dfd, name)[:64].decode("ascii", "replace").strip()
            finally:
                os.close(dfd)
        except (OSError, ValueError):
            return None

    def _exit_of(self, jid: str) -> tuple:
        """(rc, when) from the job's <id>.rc, or (None, None) when it wrote none (it was killed, or it started
        before JOBS-SURVIVE). `when` is the file's mtime: the job's end, not the moment a bridge noticed it."""
        if not self.ID.match(jid or ""):
            return None, None
        v = self._read_small(f"{jid}.rc")
        if v is None or not re.fullmatch(r"-?\d{1,4}", v):
            return None, None
        try:
            when = int(os.stat(self._rc_path(jid)).st_mtime)
        except OSError:
            when = None
        return int(v), when

    def _last_output(self, rec: dict) -> int | None:
        """When a job last wrote anything: the newest mtime of its log and its redirect file."""
        ts = []
        for p in (self._log_path(str(rec.get("id") or "")), rec.get("out_file")):
            try:
                if p:
                    ts.append(int(os.stat(str(p)).st_mtime))
            except OSError:
                pass
        return max(ts) if ts else None

    def _pid_of(self, rec: dict):
        if rec.get("pid"):
            return rec.get("pid")
        v = self._read_small(f"{rec.get('id')}.pid")
        return int(v) if v and v.isdigit() else None

    def _end_mark(self, r: dict, now: int) -> None:
        """Mark a record whose process is gone ended: its exit code from <id>.rc when the job wrote one,
        else rc None and lost=True ("ended (exit unknown)", never FAILED on that alone)."""
        rc, when = self._exit_of(str(r.get("id") or ""))
        if rc is not None:
            r["ended"], r["rc"] = when or now, rc
            r.pop("lost", None)
        else:
            last = self._last_output(r)
            started = int(float(r.get("started") or 0))
            r["ended"] = last if last and last >= started else now
            r["rc"], r["lost"] = None, True

    def _settle(self, jid: str) -> None:
        """The end of a job that has its end marked: its result stored, the tile handed to its page once,
        the spend meter told. Once per job per bridge."""
        with self.lock:
            if jid in self.settled:
                return
            self.settled.add(jid)
            rec = next((dict(r) for r in self._load() if r["id"] == jid), None)
        if rec is None or rec.get("ended") is None:
            return
        result = rec.get("result") or self.result(rec)
        done = None
        with self.lock:
            cur = self._load()
            for r in cur:
                if r["id"] == jid:
                    r["result"] = result
                    r["thread"] = self._fill(r).get("thread") or self.UNKNOWN
                    done = dict(r)
            self._save(cur)
            self.results.pop(jid, None)
            self.unseen.add(jid)
            self.watching.discard(jid)
        if done and self.on_end:
            try:
                self.on_end(done)
            except Exception:  # noqa: BLE001
                pass

    def adopt(self, poll: float = 5.0) -> list:
        """On bridge start: every record still running whose process is alive (pid from the record or
        <id>.pid, checked in /proc) is watched by a thread of this bridge until it ends; then its end is
        read from <id>.rc. Records whose process is already gone are ended now. Returns the adopted ids."""
        adopted = []
        for r in self._reap():
            jid = str(r.get("id") or "")
            if r.get("ended") is not None or jid in self.watching:
                continue
            pid = self._pid_of(r)
            if not self._alive(pid, r.get("started")):
                continue
            self.watching.add(jid)
            adopted.append(jid)

            def _watch(jid=jid, pid=pid, started=r.get("started")):
                while self._alive(pid, started):
                    time.sleep(poll)
                self._reap()          # marks the end from <id>.rc (or exit unknown)
                self._settle(jid)
            threading.Thread(target=_watch, daemon=True).start()
        return adopted

    def _keep_result(self, lf, command: str) -> None:
        """Copy what the command redirected (one `> <path>` under out/) into the job's log, under RESULT_MARK,
        so the log holds the result even when the file is moved or swept (JOBCARD-1)."""
        p = job_redirect(command, self.out)
        if p is None:
            return
        try:
            data = p.read_bytes()[:RESULT_FULL]
            lf.write(f"\n{RESULT_MARK}{p}\n".encode() + data + (b"" if data.endswith(b"\n") else b"\n"))
            lf.flush()
        except OSError:
            pass

    def result(self, rec: dict, full: bool = False) -> dict | None:
        """A finished job's result (job_result), with the other jobs' result files kept out of its file list."""
        if rec.get("ended") is None:
            return None
        others = set()
        for r in self._load():
            if r.get("id") != rec.get("id"):
                q = r.get("out_file") or job_redirect(str(r.get("command") or ""), self.out)
                if q:
                    others.add(str(q))
        # audit 2026-11-13 (cc-bridge-writes-follow-hands-planted-links): the registry is hands-writable, so
        # the log is found by the job's id and a redirect file counts only inside the desk.
        safe = dict(rec)
        jid = str(rec.get("id") or "")
        safe["log"] = str(self.dir / f"{jid}.log") if re.fullmatch(r"J\d+", jid) else ""
        if safe.get("out_file"):
            try:
                Path(str(safe["out_file"])).resolve().relative_to(Path(self.out).resolve())
            except (OSError, ValueError):
                safe["out_file"] = None
        try:
            return job_result(safe, self.out, full=full, exclude=others)
        except Exception as e:  # noqa: BLE001  (a result that cannot be read never breaks the job's end)
            return {"text": "", "more": False, "source": "", "rc": rec.get("rc"), "secs": None, "files": [],
                    "error": type(e).__name__}

    def _reap(self) -> list:
        """The registry with every job whose process is gone marked ended (2026-10-22, issue 9 in
        ops/2026-10-07_brain-use-issues.md): a job whose process died in a bridge restart has no
        `_wait` left to record its end, so it stayed "running" on the board for days and its tile
        could not be closed. On read, a record with no end and a dead pid gets ended=now, rc=None
        and lost=True, written back once. A process of this bridge that just exited is still a
        zombie until `_wait` reaps it, so it reads alive; `_wait` overwrites a lost mark anyway."""
        with self.lock:
            items = self._load()
            now, changed = int(time.time()), False
            for r in items:
                if r.get("ended") is None and not self._alive(self._pid_of(r), r.get("started")):
                    self._end_mark(r, now)
                    changed = True
            if changed:
                try:
                    self._save(items)
                except OSError:
                    pass
        return items

    def list(self, n: int = 30) -> list:
        items = self._reap()
        return [self._fill(r) for r in list(reversed(items))[:n]]

    def running_by_thread(self) -> dict:
        """The jobs still running, grouped by the thread that started them (2026-10-18): the second
        light beside a thread's state, lit while its turn is over and its jobs are not. Only known
        threads; a record whose process is gone (the bridge restarted mid-job) does not count.
        Oldest first within a thread: {thread: [{"id", "title", "started"}]}."""
        out: dict = {}
        for r in self._reap():
            if r.get("ended") is not None:
                continue
            r = self._fill(r)
            th = r.get("thread")
            if not self.known(th) or not self._alive(r.get("pid")):
                continue
            out.setdefault(str(th), []).append({k: r.get(k) for k in ("id", "title", "started")})
        return out

    # a standing agent's job is titled by its tag (cc_agents.tag): "A-007 Sentinel" or "LAW-1 Magistrate"
    AGENT_TITLE = re.compile(r'^(?:A-\d{3,}|[A-Z]{2,6}-\d+)(?:\s|"|$)')

    @classmethod
    def is_agent(cls, rec: dict) -> bool:
        return bool(cls.AGENT_TITLE.match(str(rec.get("title") or "")))

    def activity(self, runs: list, now: float | None = None, done_s: int = 600) -> dict:
        """The activity lights (hbar 2026-10-25: "different colors and lighting on and off meaning it is
        working"). `runs` is [(thread, started_epoch)] for every turn in flight. A thread is "working"
        while a turn runs in it (via "turn") or a job it started still runs (via "job"); "done" when its
        last job ended within done_s; idle threads are absent. Nothing is stored; one read of the registry.
        {"threads": {id: {"state", "via", "since"}}, "jobs": {"running", "ids"}, "agents": {"running": [{id, title}]}}"""
        now = time.time() if now is None else now
        iso = lambda t: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(float(t)))  # noqa: E731
        turn = {str(th): float(t0) for th, t0 in runs if th}
        busy: dict = {}        # thread -> earliest start of a job still running
        ended: dict = {}       # thread -> latest end of a job that finished within done_s
        ids: list = []
        agents: list = []
        for r in self._reap():
            r = self._fill(r)
            th = str(r.get("thread")) if self.known(r.get("thread")) else None
            if r.get("ended") is None:
                if not self._alive(r.get("pid"), r.get("started")):
                    continue
                ids.append(r["id"])
                if self.is_agent(r):
                    agents.append({"id": r["id"], "title": r.get("title")})
                if th:
                    busy[th] = min(busy.get(th, now), float(r.get("started") or now))
            elif th and now - float(r["ended"]) <= done_s:
                ended[th] = max(ended.get(th, 0), float(r["ended"]))
        threads = {th: {"state": "working", "via": "turn", "since": iso(t0)} for th, t0 in turn.items()}
        for th, t0 in busy.items():
            threads.setdefault(th, {"state": "working", "via": "job", "since": iso(t0)})
        for th, t1 in ended.items():
            threads.setdefault(th, {"state": "done", "via": "job", "since": iso(t1)})
        return {"threads": threads, "jobs": {"running": len(ids), "ids": ids}, "agents": {"running": agents}}

    @staticmethod
    def _alive(pid, started=None) -> bool:
        try:
            os.kill(int(pid), 0)
        except PermissionError:
            pass              # the hands user's process: there, just not ours to signal
        except (ProcessLookupError, TypeError, ValueError):
            return False
        except OSError:
            return True
        # a pid the kernel handed to another process after a restart: it started after the job did
        t0 = Jobs._proc_start(int(pid))
        if started and t0 is not None and t0 > float(started) + 30:
            return False
        return True

    @staticmethod
    def _proc_start(pid: int) -> float | None:
        """When a process started, epoch seconds, from /proc (Linux); None where it cannot be read."""
        try:
            stat = Path(f"/proc/{pid}/stat").read_text()
            ticks = int(stat.rsplit(")", 1)[1].split()[19])      # field 22, starttime
            btime = next(int(ln.split()[1]) for ln in Path("/proc/stat").read_text().splitlines() if ln.startswith("btime "))
            return btime + ticks / os.sysconf("SC_CLK_TCK")
        except Exception:  # noqa: BLE001
            return None

    def get(self, jid: str, tail_bytes: int = 4000, full: bool = False) -> dict | None:
        """One job with the tail of its log and, once it has ended, its result (stored at the end; read
        now for a job that ended before results were kept, or with `full` for the whole text)."""
        for r in self._reap():
            if r["id"] == jid:
                out = self._fill(dict(r))
                try:
                    fd = open_dir(self.dir)
                    try:
                        data = read_file(fd, f"{jid}.log")
                    finally:
                        os.close(fd)
                    out["tail"] = data[-tail_bytes:].decode("utf-8", "replace")
                    out["log_size"] = len(data)
                except OSError:
                    out["tail"] = ""
                out["running"] = r["ended"] is None
                if not out["running"] and full:
                    out["result"] = self.result(out, full=True)
                elif not out["running"] and not out.get("result"):
                    if jid not in self.results:      # read once per bridge for a job that ended before results were kept
                        self.results[jid] = self.result(out)
                    out["result"] = self.results[jid]
                return out
        return None

    def _unseen_records(self) -> list:
        """The unseen finished jobs, newest first; ids that are gone or older than UNSEEN_TTL are dropped. Under the lock."""
        now = time.time()
        by_id = {r["id"]: self._fill(r) for r in self._load()}
        keep = []
        for i in list(self.unseen):
            r = by_id.get(i)
            if r is None or (r.get("ended") is not None and now - float(r["ended"]) > self.UNSEEN_TTL):
                self.unseen.discard(i)
                continue
            keep.append(r)
        keep.sort(key=lambda r: float(r.get("ended") or 0), reverse=True)
        return keep

    def take_unseen(self, thread: str | None = None) -> list:
        """Hand over the finished jobs not yet shown. With a thread: only that thread's jobs, so a
        page shows what its own hands started and nothing else. Without one: every unseen job (the
        pre-2026-10-11 behaviour, kept for callers that have no conversation)."""
        with self.lock:
            recs = self._unseen_records()
            if thread is not None:
                recs = [r for r in recs if r.get("thread") == thread]
            for r in recs:
                self.unseen.discard(r["id"])
            ids = [r["id"] for r in recs]
        return [self.get(i, 600) for i in ids]

    def unseen_others(self, thread: str | None) -> list:
        """The finished jobs still unseen that belong to another thread, or to none known. Not
        taken: each page shows them once in a strip, the owning page takes them as tiles."""
        with self.lock:
            recs = [r for r in self._unseen_records() if r.get("thread") != thread or thread is None]
        return [{k: r.get(k) for k in ("id", "title", "ended", "rc", "log", "thread", "started", "result")} for r in recs]

    def mark_seen(self, jid: str) -> bool:
        with self.lock:
            had = jid in self.unseen
            self.unseen.discard(jid)
        return had


def read_body(handler, limit: int) -> bytes | None:
    """A request body, by Content-Length or chunked (2026-10-14). Over the limit it returns None
    after reading the rest away: answering a body we never read made the bridge close a socket
    the proxy was still writing to, and Caddy turned the answer into a bare 502 ("Could not
    attach: 502", 2026-10-09). A body beyond DRAIN_MAX is left unread; the proxy says 502 then."""
    rf = handler.rfile
    if "chunked" in (handler.headers.get("Transfer-Encoding") or "").lower():
        buf, over, seen = bytearray(), False, 0
        while True:
            size = int((rf.readline(1024).split(b";")[0].strip() or b"0"), 16)
            if size == 0:
                while rf.readline(1024) not in (b"\r\n", b"\n", b""):
                    pass                                    # trailers
                return None if over else bytes(buf)
            seen += size
            if seen > DRAIN_MAX:
                return None
            left = size
            while left > 0:
                piece = rf.read(min(left, 1 << 20))
                if not piece:
                    return None
                left -= len(piece)
                if not over:
                    buf += piece
                    if len(buf) > limit:
                        over, buf = True, bytearray()
            rf.readline(1024)                               # the CRLF after each chunk
    n = int(handler.headers.get("Content-Length") or 0)
    if n <= limit:
        return rf.read(n) if n > 0 else b""
    left = n if n <= DRAIN_MAX else 0
    while left > 0:
        piece = rf.read(min(left, 1 << 20))
        if not piece:
            break
        left -= len(piece)
    return None


class RecentSends:
    """One press, one message, on the bridge's side too (2026-10-22, issue 8 in
    ops/2026-10-07_brain-use-issues.md): the same key seen again within `window` seconds is a
    duplicate. `seen(key)` records the key and returns the age of an earlier copy, else None."""

    def __init__(self, window: float = 60.0, clock=time.time):
        self.window, self.clock = window, clock
        self.lock = threading.Lock()
        self.at: dict = {}

    def seen(self, key) -> float | None:
        now = self.clock()
        with self.lock:
            self.at = {k: t for k, t in self.at.items() if now - t < self.window}
            t = self.at.get(key)
            if t is not None:
                return now - t
            self.at[key] = now
            return None

    def forget(self, key) -> None:
        """A copy that was not taken (busy, idle, refused) leaves no mark: the page's own retry of the
        same text through the other door must go through."""
        with self.lock:
            self.at.pop(key, None)


class Uploads:
    def __init__(self, in_dir: Path, window: float = 60.0, clock=time.time):
        self.dir = in_dir
        # (name, size, sha256) -> path: the same file sent again within the window is not saved again;
        # the answer names the copy already on the box, so the message that follows is identical
        # and RecentSends drops it (2026-10-22: New Recording 116-1-2-3-4.m4a)
        self.recent = RecentSends(window, clock)
        self.paths: dict = {}
        self.lock = threading.Lock()   # two presses upload at once: the second waits and finds the first

    @staticmethod
    def _safe_name(name: str) -> str:
        name = os.path.basename(name or "file").strip() or "file"
        name = re.sub(r"[^A-Za-z0-9._ -]+", "_", name)[:120]
        return name

    def save_multipart(self, handler) -> dict:
        ctype = handler.headers.get("Content-Type", "")
        raw = read_body(handler, MAX_UPLOAD)
        if not raw:
            return {"error": f"upload must be between 1 byte and {MAX_UPLOAD // (1024 * 1024)} MB"}
        if not ctype.startswith("multipart/form-data"):
            return {"error": "expected multipart/form-data"}
        msg = email.parser.BytesParser(policy=email.policy.HTTP).parsebytes(
            b"Content-Type: " + ctype.encode() + b"\r\nMIME-Version: 1.0\r\n\r\n" + raw)
        day = time.strftime("%Y-%m-%d", time.gmtime())
        dest_dir = self.dir / day
        try:
            dest_dir.mkdir(parents=True, exist_ok=True)
            if not os.access(dest_dir, os.W_OK):
                raise PermissionError(str(dest_dir))
        except PermissionError:
            # the reasoner made today's folder closed to the bridge (hbar 2026-10-04); say so, do not die
            return {"error": f"today's folder {dest_dir} was made by the reasoner closed to the bridge; ask it: chmod g+w {dest_dir}; the fixups and umask rules prevent this from now on"}
        saved = []
        with self.lock:
            for part in msg.iter_parts():
                fn = part.get_filename()
                if not fn:
                    continue
                data = part.get_payload(decode=True) or b""
                name = self._safe_name(fn)
                fp = (name, len(data), hashlib.sha256(data).hexdigest())
                prev = self.paths.get(fp)
                if self.recent.seen(fp) is not None and prev and Path(prev).is_file() and Path(prev).stat().st_size == len(data):
                    saved.append({"name": Path(prev).name, "path": prev, "size": len(data), "duplicate": True})
                    continue
                try:
                    dest = self._write_new(dest_dir, name, data)
                except UnsafePath as e:
                    return {"error": str(e)}
                except PermissionError:
                    return {"error": f"could not write into {dest_dir}: closed to the bridge"}
                self.paths = {k: v for k, v in self.paths.items() if k in self.recent.at}
                self.paths[fp] = str(dest)
                saved.append({"name": dest.name, "path": str(dest), "size": len(data)})
        if not saved:
            return {"error": "no file in the upload"}
        return {"ok": True, "files": saved}

    def save_bytes(self, name: str, data: bytes) -> str:
        """One file from elsewhere (Telegram, 2026-09-29) into today's folder; returns its path."""
        day = time.strftime("%Y-%m-%d", time.gmtime())
        dest_dir = self.dir / day
        return str(self._write_new(dest_dir, self._safe_name(name), data))

    @staticmethod
    def _write_new(dest_dir: Path, name: str, data: bytes) -> Path:
        """`data` as a new file in dest_dir (made if missing): name, else name-1, name-2 ...; never an
        existing file and never through a link (a dangling link planted at the name is a taken name)."""
        dfd = open_dir(dest_dir, create=True)
        try:
            stem, suffix = Path(name).stem, Path(name).suffix
            cand, i = name, 1
            while True:
                try:
                    fd = create_new(dfd, cand, 0o664)
                    break
                except FileExistsError:
                    cand = f"{stem}-{i}{suffix}"; i += 1
                    if i > 10000:
                        raise
            with os.fdopen(fd, "wb") as f:
                f.write(data)
            return dest_dir / cand
        finally:
            os.close(dfd)


# ── big files in pieces (VIDEO-DOOR-1, 2026-11-24) ──
# hbar 2026-11-24: "GIVE ME A NORMAL PLACE I CAN DRAG AND DROP THE VIDEO INTO!" A six-minute phone video is
# several hundred MB, past MAX_UPLOAD and past what one request through the proxies should carry. The page
# sends such a file in pieces of BIG_CHUNK bytes: start (name, size, key) -> the offset already on the box,
# then each piece at that offset, then finish. A dropped connection loses at most the piece in flight; the
# same file dropped again (same name, size, lastModified -> same key) resumes where it stopped. Pieces sit
# in in/.partial/<id>.part; finish checks the size, hashes the file, and moves it to in/<date>/<name>
# (name-1 ... when taken), mode 0664, so the hands and the bridge's group can read it.

BIG_CHUNK = 8 * 1024 * 1024
BIG_CHUNK_MAX = 16 * 1024 * 1024                      # a piece may be up to this; the page sends BIG_CHUNK
BIG_MAX_DEFAULT = 4 * 1024 ** 3                       # CC_UPLOAD_MAX_BYTES overrides
BIG_FLOOR_DEFAULT = 5 * 1024 ** 3                     # CC_UPLOAD_FLOOR_BYTES: never leave less than this free
BIG_STALE = 3 * 86400                                 # an unfinished upload older than this is swept


def _env_bytes(name: str, default: int) -> int:
    try:
        v = int(str(os.environ.get(name, "")).strip())
        return v if v > 0 else default
    except ValueError:
        return default


def _mb(n: int) -> str:
    return f"{n / (1024 * 1024):.0f} MB" if n < 1024 ** 3 else f"{n / 1024 ** 3:.1f} GB"


class BigUploads:
    def __init__(self, in_dir: Path, max_bytes: int | None = None, floor_bytes: int | None = None,
                 clock=time.time, free_fn=None):
        self.dir = Path(in_dir)
        self.max = max_bytes if max_bytes is not None else _env_bytes("CC_UPLOAD_MAX_BYTES", BIG_MAX_DEFAULT)
        self.floor = floor_bytes if floor_bytes is not None else _env_bytes("CC_UPLOAD_FLOOR_BYTES", BIG_FLOOR_DEFAULT)
        self.clock = clock
        self.free_fn = free_fn or self._free
        self.lock = threading.Lock()

    # -- helpers --
    @property
    def partial(self) -> Path:
        return self.dir / ".partial"

    def _free(self) -> int:
        self.dir.mkdir(parents=True, exist_ok=True)
        st = os.statvfs(str(self.dir))
        return st.f_bavail * st.f_frsize

    @staticmethod
    def _id(key: str) -> str:
        return hashlib.sha256(key.encode("utf-8", "replace")).hexdigest()[:32]

    @staticmethod
    def _valid_id(uid) -> bool:
        return isinstance(uid, str) and re.fullmatch(r"[0-9a-f]{32}", uid) is not None

    def _meta(self, pfd: int, uid: str) -> dict | None:
        try:
            return json.loads(read_file(pfd, uid + ".json"))
        except (FileNotFoundError, ValueError):
            return None

    @staticmethod
    def _have(pfd: int, uid: str) -> int:
        try:
            return os.stat(uid + ".part", dir_fd=pfd, follow_symlinks=False).st_size
        except FileNotFoundError:
            return 0

    def _room(self, need: int) -> dict | None:
        free = self.free_fn()
        if free - need < self.floor:
            return {"error": f"the box has {_mb(free)} free; this file needs {_mb(need)} more and the box keeps {_mb(self.floor)} free. Make room first (the System page shows the disk)",
                    "free": free, "need": need, "status": 507}
        return None

    def _sweep(self, pfd: int) -> None:
        now = self.clock()
        for n in os.listdir(pfd):
            if not (n.endswith(".part") or n.endswith(".json")):
                continue
            try:
                st = os.stat(n, dir_fd=pfd, follow_symlinks=False)
                if now - st.st_mtime > BIG_STALE:
                    os.unlink(n, dir_fd=pfd)
            except OSError:
                pass

    # -- the three steps --
    def start(self, body: dict) -> dict:
        name = Uploads._safe_name(str(body.get("name") or "file"))
        size = body.get("size")
        if not isinstance(size, int) or isinstance(size, bool) or size <= 0:
            return {"error": "size must be a whole number of bytes above 0", "status": 400}
        if size > self.max:
            return {"error": f"{_mb(size)} is over this box's limit of {_mb(self.max)} per file (CC_UPLOAD_MAX_BYTES)", "status": 413}
        key = f"{name}|{size}|{str(body.get('key') or '')[:200]}"
        uid = self._id(key)
        with self.lock:
            pfd = open_dir(self.partial, create=True)
            try:
                self._sweep(pfd)
                meta = self._meta(pfd, uid)
                have = self._have(pfd, uid) if meta else 0
                if meta and (meta.get("size") != size or have > size):
                    meta, have = None, 0
                if not meta:
                    for n in (uid + ".part", uid + ".json"):
                        try:
                            os.unlink(n, dir_fd=pfd)
                        except FileNotFoundError:
                            pass
                full = self._room(size - have)
                if full:
                    return full
                if not meta:
                    meta = {"name": name, "size": size, "started": int(self.clock())}
                    replace_file(pfd, uid + ".json", json.dumps(meta).encode(), 0o660)
                    os.close(create_new(pfd, uid + ".part", 0o660))
            finally:
                os.close(pfd)
        return {"ok": True, "id": uid, "name": name, "size": size, "received": have, "chunk": BIG_CHUNK}

    def status(self, uid) -> dict:
        if not self._valid_id(uid):
            return {"error": "no such upload", "status": 404}
        pfd = open_dir(self.partial, create=True)
        try:
            meta = self._meta(pfd, uid)
            if not meta:
                return {"error": "no such upload (finished, or swept after three days)", "status": 404}
            return {"ok": True, "id": uid, "name": meta["name"], "size": meta["size"], "received": self._have(pfd, uid)}
        finally:
            os.close(pfd)

    def chunk(self, uid, offset, handler) -> dict:
        """One piece at `offset`. The body is read whole before anything is written, so a piece cut
        off in flight leaves the file as it was; an offset other than what the box holds is a 409 with
        the right one, and the page carries on from there."""
        data = read_body(handler, BIG_CHUNK_MAX)
        if not self._valid_id(uid):
            return {"error": "no such upload", "status": 404}
        if not data:
            return {"error": f"a piece must be between 1 byte and {_mb(BIG_CHUNK_MAX)}", "status": 400}
        want = handler.headers.get("Content-Length")
        if want and "chunked" not in (handler.headers.get("Transfer-Encoding") or "").lower() and len(data) != int(want):
            return {"error": f"the piece was cut off ({len(data)} of {want} bytes); send it again", "status": 408}
        try:
            offset = int(offset)
        except (TypeError, ValueError):
            return {"error": "offset must be a number", "status": 400}
        with self.lock:
            pfd = open_dir(self.partial, create=True)
            try:
                meta = self._meta(pfd, uid)
                if not meta:
                    return {"error": "no such upload (finished, or swept after three days)", "status": 404}
                try:
                    pst = os.stat(uid + ".part", dir_fd=pfd, follow_symlinks=False)
                except FileNotFoundError:
                    pst = None
                if pst is None or not stat_mod.S_ISREG(pst.st_mode):
                    return {"error": "the upload's file is missing or not a plain file; start again", "status": 409, "received": 0}
                have = pst.st_size
                if offset != have:
                    return {"error": "out of step", "received": have, "status": 409}
                if have + len(data) > meta["size"]:
                    return {"error": "more bytes than the file has", "received": have, "status": 400}
                full = self._room(meta["size"] - have)
                if full:
                    return full
                fd = os.open(uid + ".part", os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0), dir_fd=pfd)
                try:
                    view = memoryview(data)
                    while view:
                        n = os.write(fd, view)
                        view = view[n:]
                finally:
                    os.close(fd)
                return {"ok": True, "received": have + len(data), "size": meta["size"]}
            finally:
                os.close(pfd)

    def finish(self, uid) -> dict:
        if not self._valid_id(uid):
            return {"error": "no such upload", "status": 404}
        day = time.strftime("%Y-%m-%d", time.gmtime(self.clock()))
        dest_dir = self.dir / day
        with self.lock:
            pfd = open_dir(self.partial, create=True)
            try:
                meta = self._meta(pfd, uid)
                if not meta:
                    return {"error": "no such upload (finished, or swept after three days)", "status": 404}
                have = self._have(pfd, uid)
                if have != meta["size"]:
                    return {"error": f"the box holds {have} of {meta['size']} bytes; send the rest first", "received": have, "status": 409}
                h = hashlib.sha256()
                fd = os.open(uid + ".part", os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0), dir_fd=pfd)
                with os.fdopen(fd, "rb") as f:
                    for piece in iter(lambda: f.read(1 << 20), b""):
                        h.update(piece)
                    try:
                        os.fchmod(f.fileno(), 0o664)
                    except OSError:
                        pass
                dfd = open_dir(dest_dir, create=True)
                try:
                    name = meta["name"]
                    stem, suffix = Path(name).stem, Path(name).suffix
                    cand, i = name, 1
                    while True:
                        try:
                            # a hard link never replaces an existing name (nor a planted link at it)
                            os.link(uid + ".part", cand, src_dir_fd=pfd, dst_dir_fd=dfd, follow_symlinks=False)
                            break
                        except FileExistsError:
                            cand = f"{stem}-{i}{suffix}"; i += 1
                            if i > 10000:
                                raise
                finally:
                    os.close(dfd)
                for n in (uid + ".part", uid + ".json"):
                    try:
                        os.unlink(n, dir_fd=pfd)
                    except FileNotFoundError:
                        pass
            finally:
                os.close(pfd)
        path = dest_dir / cand
        return {"ok": True, "files": [{"name": cand, "path": str(path), "size": have, "sha256": h.hexdigest()}]}

    def handle(self, route: str, handler, query: dict, body_json) -> tuple[int, dict]:
        """The bridge's door: /upload/big/start|status|chunk|finish -> (http status, answer)."""
        step = route.rsplit("/", 1)[-1]
        try:
            if step == "chunk":
                d = self.chunk(query.get("id"), query.get("offset"), handler)
            elif step in ("start", "status", "finish"):
                body = body_json() or {}
                d = self.start(body) if step == "start" else self.status(body.get("id")) if step == "status" else self.finish(body.get("id"))
            else:
                return 404, {"ok": False, "error": "no such step"}
        except UnsafePath as e:
            return 400, {"ok": False, "error": str(e)}
        except PermissionError:
            return 400, {"ok": False, "error": f"could not write into {self.dir}: closed to the bridge"}
        except OSError as e:     # ELOOP: a link planted at a piece's name
            return 400, {"ok": False, "error": f"refused: {type(e).__name__} on the upload's file"}
        code = d.pop("status", 200 if d.get("ok") else 400)
        d.setdefault("ok", False)
        return code, d


def shell_quote(cmd: list[str]) -> str:
    return " ".join(shlex.quote(c) for c in cmd)


class Telegram:
    """The bridge's own bot (2026-09-29): long polling, owner pinning, attachments, cards with
    buttons. Pure parts here, testable with a fake `api`; the bridge wires the turns."""

    LIMIT = 3900
    # The Bot API's address. Tests point one instance at a stand-in server on 127.0.0.1 (TG-FIX-1, 2026-12-22);
    # deliberately no env value, so nothing outside the code can send the bot's token somewhere else.
    API = "https://api.telegram.org"

    def __init__(self, token: str, state_file: Path, owner: str = "", api=None):
        self.token = token
        self.state_file = Path(state_file)
        self.forced_owner = str(owner or "").strip()
        self.api = api or self._http
        self._st: dict | None = None

    # -- http --
    def _http(self, method: str, _timeout: int, **params) -> dict:
        import urllib.request
        req = urllib.request.Request(f"{self.API}/bot{self.token}/{method}",
                                     data=json.dumps(params).encode(), method="POST",
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=_timeout) as r:
            return json.loads(r.read() or b"{}")

    def call(self, method: str, **params) -> dict:
        return self.api(method, 30, **params)

    # -- files out (2026-11-08, hbar: "can you now send track to telegram when i ask") --
    FILE_LIMIT = 50 * 1024 * 1024        # the Bot API's upload ceiling
    PHOTO_LIMIT = 10 * 1024 * 1024

    @classmethod
    def file_method(cls, name: str, size: int) -> tuple[str, str]:
        """The Bot API method and field for a file: mp3/m4a play as a track, small images show
        as a photo, mp4 as a video, anything else (wav, pdf, zip) as a document."""
        ext = Path(name).suffix.lower()
        if ext in (".mp3", ".m4a"):
            return "sendAudio", "audio"
        if ext in (".jpg", ".jpeg", ".png", ".webp") and size <= cls.PHOTO_LIMIT:
            return "sendPhoto", "photo"
        if ext == ".mp4":
            return "sendVideo", "video"
        return "sendDocument", "document"

    def send_file(self, chat_id, path, caption: str = "", upload=None) -> dict:
        p = Path(path)
        size = p.stat().st_size
        if size > self.FILE_LIMIT:
            raise ValueError(f"{size // (1024 * 1024)} MB is over Telegram's 50 MB for a bot")
        method, field = self.file_method(p.name, size)
        fields = {"chat_id": str(chat_id), **({"caption": caption[:1000]} if caption else {})}
        return (upload or self._multipart)(method, field, p, fields)

    def _multipart(self, method: str, field: str, p: Path, fields: dict) -> dict:
        import urllib.request, uuid, mimetypes
        b = uuid.uuid4().hex
        head = b"".join(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in fields.items())
        ctype = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
        fname = p.name.replace('"', "'")
        head += f'--{b}\r\nContent-Disposition: form-data; name="{field}"; filename="{fname}"\r\nContent-Type: {ctype}\r\n\r\n'.encode()
        body = head + p.read_bytes() + f"\r\n--{b}--\r\n".encode()
        req = urllib.request.Request(f"{self.API}/bot{self.token}/{method}", data=body, method="POST",
                                     headers={"Content-Type": f"multipart/form-data; boundary={b}"})
        with urllib.request.urlopen(req, timeout=300) as r:
            return json.loads(r.read() or b"{}")

    def poll(self) -> list:
        """One long poll; advances the offset so an update is handled once."""
        st = self.state()
        r = self.api("getUpdates", 40, offset=st.get("offset", 0), timeout=30, allowed_updates=["message", "callback_query"])
        items = r.get("result") or []
        if items:
            self.save(offset=max(u.get("update_id", 0) for u in items) + 1)
        return items

    def download(self, file_id: str, name: str = "") -> tuple[bytes, str]:
        import urllib.request
        info = self.call("getFile", file_id=file_id)
        path = ((info.get("result") or {}).get("file_path") or "")
        if not path:
            raise RuntimeError("no file path")
        with urllib.request.urlopen(f"{self.API}/file/bot{self.token}/{path}", timeout=120) as r:
            data = r.read()
        return data, (name or Path(path).name)

    # -- state --
    def state(self) -> dict:
        if self._st is None:
            try:
                self._st = json.loads(self.state_file.read_text())
            except Exception:
                self._st = {}
        return self._st

    def save(self, **patch) -> None:
        st = self.state(); st.update(patch)
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        self.state_file.write_text(json.dumps(st))

    def owner(self):
        if self.forced_owner:
            try:
                return int(self.forced_owner)
            except ValueError:
                return self.forced_owner
        return self.state().get("owner")

    def owner_ok(self, chat_id) -> bool:
        o = self.owner()
        return o is not None and str(o) == str(chat_id)

    def pin(self, chat_id) -> None:
        self.save(owner=chat_id)

    # -- pairing (2026-11-14, hbar: "build it out"): the chat that owns the bot is the one that
    # proved it can open the console, not whoever writes first. A 6-digit code made in the
    # console, valid PAIR_TTL seconds, once; PAIR_TRIES wrong codes burn it. Only its hash is
    # kept. An owner already pinned stays; a valid code from another chat moves the ownership
    # there (a new phone). CC_TELEGRAM_OWNER, when set, cannot be moved from Telegram.
    PAIR_TTL = 600
    PAIR_TRIES = 5
    PAIR_RE = re.compile(r"^/(?:pair|start)(?:@\w+)?\s+(\d{6})\s*$")

    @staticmethod
    def _pair_hash(code: str) -> str:
        return hashlib.sha256(("tg-pair:" + code).encode()).hexdigest()

    def new_pair_code(self, now: float | None = None) -> dict:
        import secrets
        if self.forced_owner:
            return {"ok": False, "error": "the owner is fixed by CC_TELEGRAM_OWNER on this box"}
        now = time.time() if now is None else now
        code = f"{secrets.randbelow(10 ** 6):06d}"
        self.save(pair_hash=self._pair_hash(code), pair_expires=now + self.PAIR_TTL, pair_tries=0)
        return {"ok": True, "code": code, "expires_at": now + self.PAIR_TTL}

    def pair_pending(self, now: float | None = None) -> bool:
        st = self.state()
        now = time.time() if now is None else now
        return bool(st.get("pair_hash")) and float(st.get("pair_expires") or 0) > now

    def try_pair(self, chat_id, text: str, now: float | None = None) -> str | None:
        """None: the text is not a pairing message. Else 'paired', 'expired' or 'wrong'."""
        m = self.PAIR_RE.match((text or "").strip())
        if not m:
            return None
        if self.forced_owner or not self.pair_pending(now):
            self.save(pair_hash=None, pair_expires=None, pair_tries=0)
            return "expired"
        import hmac
        st = self.state()
        if hmac.compare_digest(self._pair_hash(m.group(1)), str(st.get("pair_hash") or "")):
            self.save(owner=chat_id, pair_hash=None, pair_expires=None, pair_tries=0)
            return "paired"
        tries = int(st.get("pair_tries") or 0) + 1
        if tries >= self.PAIR_TRIES:
            self.save(pair_hash=None, pair_expires=None, pair_tries=0)
        else:
            self.save(pair_tries=tries)
        return "wrong"

    def unpair(self) -> dict:
        if self.forced_owner:
            return {"ok": False, "error": "the owner is fixed by CC_TELEGRAM_OWNER on this box"}
        self.save(owner=None, pair_hash=None, pair_expires=None, pair_tries=0)
        return {"ok": True}

    # -- pure helpers --
    @staticmethod
    def chunks(text: str, n: int = LIMIT) -> list:
        text = text or ""
        out = []
        while len(text) > n:
            cut = text.rfind("\n", 0, n)
            if cut < n // 2:
                cut = text.rfind(" ", 0, n)
            if cut < n // 2:
                cut = n
            out.append(text[:cut]); text = text[cut:].lstrip("\n")
        out.append(text)
        return out

    @staticmethod
    def card_markup(pid: str) -> dict:
        return {"inline_keyboard": [[{"text": "Allow", "callback_data": f"allow:{pid}"},
                                     {"text": "Refuse", "callback_data": f"deny:{pid}"}]]}

    @staticmethod
    def parse_update(u: dict) -> dict | None:
        """What matters in an update: a message (text, voice, photo, document) or a button press."""
        cq = u.get("callback_query")
        if cq:
            msg = cq.get("message") or {}
            return {"kind": "callback", "chat_id": (msg.get("chat") or {}).get("id"), "message_id": msg.get("message_id"),
                    "callback_id": cq.get("id"), "data": cq.get("data") or ""}
        m = u.get("message") or u.get("edited_message")
        if not m:
            return None
        ev = {"kind": "message", "chat_id": (m.get("chat") or {}).get("id"), "message_id": m.get("message_id"),
              "text": (m.get("text") or m.get("caption") or "").strip(), "file_id": None, "file_name": None, "mime": None, "is_voice": False}
        if m.get("voice"):
            v = m["voice"]; ev.update(file_id=v.get("file_id"), file_name="voice.ogg", mime=v.get("mime_type") or "audio/ogg", is_voice=True)
        elif m.get("audio"):
            a = m["audio"]; ev.update(file_id=a.get("file_id"), file_name=a.get("file_name") or "audio.mp3", mime=a.get("mime_type"), is_voice=False)
        elif m.get("photo"):
            best = max(m["photo"], key=lambda p: (p.get("file_size") or 0, (p.get("width") or 0) * (p.get("height") or 0)))   # file_size is optional in the Bot API (TG-FIX-1)
            ev.update(file_id=best.get("file_id"), file_name=f"photo-{m.get('message_id')}.jpg", mime="image/jpeg")
        elif m.get("document"):
            d = m["document"]; ev.update(file_id=d.get("file_id"), file_name=d.get("file_name") or "file", mime=d.get("mime_type"))
        elif m.get("video"):
            d = m["video"]; ev.update(file_id=d.get("file_id"), file_name=d.get("file_name") or f"video-{m.get('message_id')}.mp4", mime=d.get("mime_type"))
        return ev


# List prices for the "theoretical" line (2026-10-12): USD per million tokens, per model family:
# fresh input, cache write, cache read, output. Not fetched; a family missing here is priced at the
# default family and marked assumed. The owner can override with CC_PRICES_FILE (same JSON shape).
PRICES_AS_OF = "2026-10-12 (assumed list prices; check the provider's price page)"
PRICES = {"opus": [5.0, 6.25, 0.50, 25.0], "sonnet": [3.0, 3.75, 0.30, 15.0], "haiku": [1.0, 1.25, 0.10, 5.0]}
PRICE_DEFAULT = "opus"


def _price_table() -> tuple:
    f = os.environ.get("CC_PRICES_FILE", "").strip()
    if f:
        try:
            d = json.loads(Path(f).read_text())
            return {k: [float(x) for x in v] for k, v in (d.get("prices") or {}).items()}, str(d.get("as_of") or f)
        except Exception:
            pass
    return PRICES, PRICES_AS_OF


def turn_list_usd(e: dict, table: dict | None = None) -> float:
    """What one turn would cost at list API prices, from its tokens. Older turns did not split fresh
    input from cache writes; their "in" is priced as fresh input (a lower bound)."""
    table = table or PRICES
    m = str(e.get("model") or "").lower()
    fam = next((k for k in table if k in m), PRICE_DEFAULT if PRICE_DEFAULT in table else next(iter(table)))
    p_in, p_cw, p_cr, p_out = table[fam]
    fresh, cw = e.get("tok_fresh"), e.get("tok_cache_write")
    if fresh is None and cw is None:
        fresh, cw = int(e.get("tok_in") or 0), 0
    return (int(fresh or 0) * p_in + int(cw or 0) * p_cw + int(e.get("tok_cached") or 0) * p_cr
            + int(e.get("tok_out") or 0) * p_out) / 1e6


def invoices_read(path) -> list:
    """The owner's invoices for the reasoner (TSV: date provider net_eur gross_eur ref note). Kept in the
    owner's private files, never in this repo; the console only adds them up by period."""
    rows = []
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
    except OSError:
        return rows
    for ln in lines:
        if not ln.strip() or ln.startswith("#") or ln.startswith("date\t"):
            continue
        c = ln.split("\t")
        try:
            rows.append({"date": c[0][:10], "provider": c[1], "net": float(c[2] or 0), "gross": float(c[3] or 0)})
        except (IndexError, ValueError):
            continue
    return rows


def usage_summary(lines, now: float | None = None, titles: dict | None = None, invoices: list | None = None) -> dict:
    """Cost and usage (2026-09-29) from the turn audit: one dict per turn with ts, tok_in, tok_cached,
    tok_out, cost, thread, via, ms. Totals for today, the last 7 days, this month and all time;
    the top threads this month; page against telegram. Cost is a sum where the CLI reported one
    (an API key); on a subscription it stays None and the tokens are the measure."""
    import datetime as _dt
    now = now or time.time()
    today = time.strftime("%Y-%m-%d", time.gmtime(now))
    month = today[:7]
    week_from = time.strftime("%Y-%m-%d", time.gmtime(now - 7 * 86400))
    def blank():
        return {"turns": 0, "in": 0, "cached": 0, "out": 0, "cost": None, "ms": 0, "errors": 0, "list_usd": 0.0}
    def add(b, e):
        b["turns"] += 1
        b["in"] += int(e.get("tok_in") or 0); b["cached"] += int(e.get("tok_cached") or 0); b["out"] += int(e.get("tok_out") or 0)
        b["ms"] += int(e.get("ms") or 0); b["errors"] += 1 if e.get("error") else 0
        b["list_usd"] += turn_list_usd(e, table)
        c = e.get("cost")
        if isinstance(c, (int, float)):
            b["cost"] = (b["cost"] or 0.0) + float(c)
    table, as_of = _price_table()
    out = {"today": blank(), "week": blank(), "month": blank(), "all": blank(), "threads": {}, "via": {}, "days": {}}
    for raw in lines:
        try:
            e = json.loads(raw) if isinstance(raw, str) else raw
        except Exception:
            continue
        day = str(e.get("ts") or "")[:10]
        if not day:
            continue
        add(out["all"], e)
        if day == today:
            add(out["today"], e)
        if day >= week_from:
            add(out["week"], e)
        if day[:7] == month:
            add(out["month"], e)
            th = e.get("brain_session") or e.get("thread") or "?"
            out["threads"].setdefault(th, blank()); add(out["threads"][th], e)
            v = e.get("via") or "page"
            out["via"].setdefault(v, blank()); add(out["via"][v], e)
            out["days"].setdefault(day, blank()); add(out["days"][day], e)
    top = sorted(out["threads"].items(), key=lambda kv: -(kv[1]["in"] + kv[1]["out"]))[:6]
    out["threads"] = [{"thread": k, "title": (titles or {}).get(k), **v} for k, v in top]
    out["days"] = [{"day": k, **v} for k, v in sorted(out["days"].items())][-31:]
    for k in ("today", "week", "month", "all"):
        out[k]["invoiced_net_eur"] = 0.0
        out[k]["invoiced_gross_eur"] = 0.0
    for inv in invoices or []:
        d = inv["date"]
        for k, hit in (("all", True), ("today", d == today), ("week", d >= week_from), ("month", d[:7] == month)):
            if hit:
                out[k]["invoiced_net_eur"] += inv["net"]
                out[k]["invoiced_gross_eur"] += inv["gross"]
    out["prices_as_of"] = as_of
    out["invoices"] = invoices is not None
    out["cost_note"] = ("list USD is computed from tokens at list API prices: what the same work would cost on an "
                        "API key, not a bill. Real money is the invoiced EUR. The reasoner's own cost figure is not "
                        "shown: on resumed threads it reads as a running total and overstates many times over")
    return out


# ---- mission control: one board for all running work (2026-10-06) ----
# Pure assembly from what the bridge already tracks: the run registry (turns in flight and the
# ones just finished, with their events and waiting cards), the turn audit, the threads list,
# the jobs registry and pending permits. No new run system.

BOARD_ORDER = {"waiting": 0, "failed": 1, "answering": 2, "done": 3}


# Standing-page actions (2026-10-26, next-box row 1025-2cf936): the /tasks page shows the owner's open
# next-box rows (ops/next.tsv in the world, scripts/next.sh) and the finished jobs whose report asks for
# them, each with its own buttons, so a ruling is a press, not a typed message.
NEXT_ID = re.compile(r"\d{4}-[0-9a-f]{6}")


def next_rows(path, limit: int = 30) -> list:
    """Open candidates of a next box (ops/next.tsv: id ts thread agent repo what why cost state ruled_by note),
    newest first; [] when there is no box."""
    try:
        lines = Path(path).read_text().splitlines()[1:]
    except OSError:
        return []
    out = []
    for line in lines:
        if not line.strip() or line.startswith("#"):
            continue
        c = (line.split("\t") + [""] * 11)[:11]
        if c[8] == "candidate" and NEXT_ID.fullmatch(c[0]):
            out.append({"id": c[0], "ts": c[1], "thread": c[2], "repo": c[4], "what": c[5], "why": c[6], "cost": c[7]})
    return out[::-1][:limit]


_STATUS = re.compile(r"STATUS:\s*\**\s*(needs-you|blocked)\b\W*(.*)", re.I)
_CHOICES = re.compile(r"<choices>(.*?)</choices>", re.S)


def job_report_asks(tail: str):
    """A finished job's report that waits on the owner (sky.py's rule: the last STATUS line says needs-you
    or blocked), with the options it names: a <choices> JSON list of labels or {"label"} objects, the same
    block the answers use. None when the report does not ask."""
    st = None
    for m in _STATUS.finditer(tail or ""):
        st = m
    if not st:
        return None
    options = []
    for block in _CHOICES.findall(tail or "")[-1:]:
        try:
            items = json.loads(block)
        except ValueError:
            items = []
        for it in items if isinstance(items, list) else []:
            label = it.get("label") if isinstance(it, dict) else it
            label = " ".join(str(label or "").split())[:120]
            if label and label not in options:
                options.append(label)
    return {"status": st.group(1).lower(), "line": st.group(2).strip()[:300], "options": options[:6]}


# ---- plain words for a tool call (LINE-TALK-1, 2026-11-25) ----
# hbar 2026-11-25: the wall's centre showed "ran: python3 scripts/continue.py ...", which tells him nothing. The wall's
# and the board's live line say what the step is for, from the tool's own description ("Read the handoff" ->
# "reading the handoff"), never the raw command. Same rules as ui/lib/linetalk.js plainStep.
_IRREGULAR = {"run": "running", "get": "getting", "set": "setting", "put": "putting", "stop": "stopping", "cut": "cutting",
              "see": "seeing", "be": "being", "go": "going", "do": "doing", "map": "mapping", "tag": "tagging", "pin": "pinning",
              "plan": "planning", "ship": "shipping", "drop": "dropping", "grep": "searching", "cat": "reading", "ls": "listing",
              "rm": "removing", "cd": "going", "mv": "moving", "cp": "copying", "curl": "fetching", "wait": "waiting",
              "open": "opening", "visit": "visiting", "edit": "editing", "audit": "auditing", "admit": "admitting",
              "commit": "committing", "submit": "submitting", "permit": "permitting", "begin": "beginning", "omit": "omitting",
              "emit": "emitting", "rerun": "rerunning"}


def _gerund(w: str) -> str | None:
    v = (w or "").lower()
    if not re.fullmatch(r"[a-z]+", v):
        return None
    if v in _IRREGULAR:
        return _IRREGULAR[v]
    if v.endswith("ing"):
        return v
    if v.endswith("ie"):
        return v[:-2] + "ying"
    if re.search(r"[^aeiou]e$", v) or re.search(r"[^e]ue$", v):
        return v[:-1] + "ing"
    return v + "ing"


def plain_words(desc: str) -> str:
    s = re.sub(r"\s+", " ", str(desc or "")).strip()[:120].rstrip(".:")
    if not s:
        return ""
    m = re.match(r"^([A-Za-z]+)(\b.*)$", s)
    if not m:
        return s
    g = _gerund(m.group(1))
    verbish = bool(re.fullmatch(r"[A-Z][a-z]+|[a-z]+", m.group(1)))
    return (g if g and verbish else m.group(1).lower()) + m.group(2)


def tool_plain(name: str, inp) -> str:
    """One step in plain words for the live line: what it is for, never the command or the full path."""
    i = inp if isinstance(inp, dict) else {}
    n = str(name or "")
    base = str(i.get("file_path") or "").rstrip("/").split("/")[-1]
    if n == "Bash":
        return plain_words(i.get("description")) if i.get("description") else "running a command"
    if n == "Read":
        return "reading " + (base or "a file")
    if n in ("Edit", "MultiEdit"):
        return "editing " + (base or "a file")
    if n == "Write":
        return "writing " + (base or "a file")
    if n in ("Grep", "Glob"):
        return "searching the files"
    if n in ("Agent", "Task"):
        return "a helper: " + (plain_words(i.get("description")) if i.get("description") else "started")
    if n == "WebFetch":
        return "reading a web page"
    if n == "WebSearch":
        return "searching the web"
    if n == "TodoWrite":
        return "updating the plan"
    if n.startswith("mcp__") and len(n.split("__")) > 1:
        return "using " + re.sub(r"[_-]+", " ", n.split("__")[1])
    return plain_words(i.get("description")) if i.get("description") else ("using " + n if n else "working")


def last_sentence(text: str, n: int = 180) -> str:
    """The last meaningful line of a piece of prose: its final sentence, without markdown noise."""
    s = re.sub(r"```.*?```", " ", text or "", flags=re.S)
    s = re.sub(r"<pane>.*?</pane>", " ", s, flags=re.S)
    s = re.sub(r"\*\*|__|`", "", s)          # emphasis marks are not words
    lines = [l.strip(" #*>-|`") for l in s.splitlines() if l.strip(" #*>-|`")]
    if not lines:
        return ""
    last = lines[-1]
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", last) if p.strip()]
    out = parts[-1] if parts else last
    if len(out) < 24 and len(parts) > 1:
        out = parts[-2] + " " + out
    return out[:n]


def first_sentence(text: str, n: int = 200) -> str:
    """The result line of a finished answer: its opening sentence (an answer leads with its outcome)."""
    s = re.sub(r"```.*?```", " ", text or "", flags=re.S)
    s = re.sub(r"<pane>.*?</pane>", " ", s, flags=re.S)
    s = re.sub(r"\*\*|__|`", "", s)
    lines = [l.strip(" #*>-|`") for l in s.splitlines() if l.strip(" #*>-|`")]
    if not lines:
        return ""
    first = re.split(r"(?<=[.!?])\s+", lines[0])[0].strip()
    return (first or lines[0])[:n]



# A web address that ends a sentence never takes the sentence's last mark (FILES-ARCHIVE-1 2026-11-28, hbar
# 2026-11-27: ".../done.html." opened nothing). Same rule as ui/lib/pathlinks.js tidyUrl.
_URL_TAIL = ".,;:!?*_~'\"\u2018\u2019\u201c\u201d\u00bb\u203a"
_URL_PAIRS = {")": "(", "]": "[", "}": "{", ">": "<"}


def tidy_url(u: str) -> str:
    s = str(u or "")
    for _ in range(40):
        if not s:
            break
        c = s[-1]
        if c in _URL_TAIL or (c in _URL_PAIRS and s.count(c) > s.count(_URL_PAIRS[c])):
            s = s[:-1]
            continue
        break
    return s


def links_in(text: str, roots: tuple = (), limit: int = 4) -> list:
    """Links a run produced, read from its answer: web addresses, and files under the given roots."""
    out, seen = [], set()
    for m in re.finditer(r"https?://[^\s)>\]\"'`]+", text or ""):
        u = tidy_url(m.group(0))
        if u not in seen:
            seen.add(u); out.append({"label": re.sub(r"^https?://", "", u)[:48], "href": u, "kind": "url"})
    for root in [r for r in roots if r]:
        for m in re.finditer(re.escape(root.rstrip("/")) + r"/[^\s)>\]\"'`]+", text or ""):
            fp = m.group(0).rstrip(".,;:")
            if fp not in seen:
                seen.add(fp); out.append({"label": fp.rsplit("/", 1)[-1][:48], "href": "/files?path=" + fp, "kind": "file", "path": fp})
    return out[:limit]


def board_tiles(runs: list, audit_lines, jobs: list, threads: list, pending: list, dismissed: set, now: float,
                result_fn=None, roots: tuple = (), horizon_s: int = 86400) -> dict:
    """One tile per run: every conversation that is answering, waiting on the person, or finished
    in the last 24 h, plus background jobs and permits still waiting. Order: waiting on you,
    failed (pinned until dismissed), answering, done."""
    # a thread's stored title carries the "CC: " mark of the chat record; a tile says the task itself
    titles = {str(th.get("brain")): re.sub(r"^CC:\s*", "", th.get("title") or "untitled") for th in threads if th.get("brain")}
    def iso(ts: float) -> str:
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts))
    def epoch(s: str) -> float:
        try:
            return __import__("calendar").timegm(time.strptime(str(s)[:19], "%Y-%m-%dT%H:%M:%S"))
        except Exception:
            return 0.0
    def full_id(short: str) -> str | None:
        short = str(short or "")
        if not short:
            return None
        if short in titles:
            return short
        hit = [b for b in titles if b.startswith(short)]
        return hit[0] if len(hit) == 1 else None
    # what the audit knows per thread in the window: totals, the last turn, whether it failed
    per: dict = {}
    for raw in audit_lines:
        try:
            e = json.loads(raw) if isinstance(raw, str) else raw
        except Exception:
            continue
        th = full_id(e.get("brain") or e.get("brain_session"))
        ts = epoch(e.get("ts"))
        if not th or not ts:
            continue
        p = per.setdefault(th, {"turns": 0, "tok": 0, "cost": None, "last_ts": 0.0, "last": None, "fail_ts": 0.0})
        if now - ts <= horizon_s:
            p["turns"] += 1
            p["tok"] += int(e.get("tok_in") or 0) + int(e.get("tok_out") or 0)
            if isinstance(e.get("cost"), (int, float)):
                p["cost"] = (p["cost"] or 0.0) + float(e["cost"])
        if ts >= p["last_ts"]:
            p["last_ts"] = ts; p["last"] = e
    tiles = []
    live_threads = set()
    card_ids = set()
    for r in runs:
        th = r.get("thread")
        cards = r.get("cards") or []
        for c in cards:
            card_ids.add(c.get("id"))
        if r.get("done"):
            continue
        if th:
            live_threads.add(th)
        stats = per.get(th or "", {})
        state = "waiting" if (cards or r.get("waiting")) else "answering"
        tiles.append({"key": f"run:{r.get('run')}", "kind": "run", "run": r.get("run"), "thread": th,
                      "title": titles.get(str(th)) or re.sub(r"^CC:\s*", "", r.get("title") or "") or (r.get("message") or "")[:80] or "new conversation",
                      "state": state, "started": iso(r.get("started") or now), "elapsed_s": int(now - (r.get("started") or now)),
                      "steps": r.get("steps") or 0, "agents": r.get("agents") or 0, "last": r.get("last") or "",
                      "cards": cards, "links": [], "tok": stats.get("tok") or 0, "cost": stats.get("cost"), "turns": stats.get("turns") or 0,
                      "href": f"/talk?thread={th}" if th else None})
    done_runs = {r.get("thread"): r for r in runs if r.get("done") and r.get("thread")}
    # finished conversations: active within the window, or failed and not yet dismissed
    for th_id, title in titles.items():
        if th_id in live_threads:
            continue
        thr = next((x for x in threads if str(x.get("brain")) == th_id), {})
        stats = per.get(th_id, {})
        last_ts = max(epoch(thr.get("last") or thr.get("started")), stats.get("last_ts") or 0.0)
        last = stats.get("last") or {}
        mem = done_runs.get(th_id) or {}
        payload = mem.get("payload") or {}
        failed = bool(payload.get("error")) if payload else bool(last.get("error"))
        stamp = int(last_ts)
        key = f"thread:{th_id}:{stamp}"
        if key in dismissed or thr.get("archived"):
            continue
        if not failed and (not last_ts or now - last_ts > horizon_s):
            continue
        if failed and now - last_ts > 7 * 86400:
            continue
        text = payload.get("reply") or (result_fn(th_id, stamp) if result_fn else "") or ""
        links = links_in(text, roots)
        pane = (payload.get("pane") or {}).get("route") if payload else last.get("pane")
        if pane and not any(l["href"] == pane for l in links):
            links.insert(0, {"label": "opened: " + str(pane).split("?")[0].strip("/"), "href": pane, "kind": "pane"})
        tiles.append({"key": key, "kind": "thread", "run": mem.get("run"), "thread": th_id, "title": title,
                      "state": "failed" if failed else "done", "started": iso(last_ts) if last_ts else None,
                      "elapsed_s": int((payload.get("ms") or last.get("ms") or 0) / 1000), "ago_s": int(now - last_ts) if last_ts else None,
                      "steps": int((payload.get("meta") or {}).get("steps") or 0), "agents": 0,
                      "last": first_sentence(text) or ("stopped by you" if mem.get("stopped") else ""),
                      "cards": [], "links": links[:4], "tok": stats.get("tok") or 0, "cost": stats.get("cost"), "turns": stats.get("turns") or 0,
                      "via": last.get("via"), "href": f"/talk?thread={th_id}"})
    for j in jobs:
        started = float(j.get("started") or 0)
        ended = j.get("ended")
        key = f"job:{j.get('id')}"
        if key in dismissed:
            continue
        # JOBS-SURVIVE 2026-11-16: FAILED only with a non-zero exit code; a job whose process is gone without one
        # (a bridge restart before <id>.rc existed, or a kill) is "ended (exit unknown)" with its last output
        unknown = ended is not None and j.get("rc") is None
        failed = ended is not None and not unknown and j.get("rc") != 0
        if ended is not None and not failed and now - float(ended) > horizon_s:
            continue
        if failed and now - float(ended) > 7 * 86400:
            continue
        tail = job_lines(j.get("tail"))
        if ended is None:
            last = tail[-1][:180] if tail else "started"
        elif failed:
            rc = j.get("rc")
            stopped = "stopped by a signal (exit %s)" % rc if rc in (130, 137, 143, -2, -9, -15) else "exit %s" % rc
            last = (job_error_line(tail) or stopped)[:180]
        elif unknown:
            last = (tail[-1] if tail else "no output")[:180]
        else:
            last = tail[-1][:180] if tail else "exit %s" % j.get("rc")
        if any(_MODEL_ERR.search(x) for x in tail[-6:]):
            last = MODEL_NOT_AVAILABLE   # MODELS-1: a CLI's "issue with the selected model ... --model" never shows on a tile
        th = j.get("thread") if Jobs.known(j.get("thread")) else None
        tiles.append({"key": key, "kind": "job", "run": j.get("id"), "thread": th, "title": j.get("title") or j.get("command") or "job",
                      "agent": Jobs.is_agent(j),       # the activity lights (2026-10-25): an agent's job glows green, a job amber
                      "state": "answering" if ended is None else ("failed" if failed else "done"),
                      "word": "running" if ended is None else ("ended (exit unknown)" if unknown else None),
                      "started": iso(started) if started else None, "elapsed_s": int((float(ended) if ended is not None else now) - started) if started else 0,
                      "ago_s": int(now - float(ended)) if ended is not None else None, "steps": 0, "agents": 0,
                      "last": last,
                      "cards": [], "links": [{"label": "log", "href": "/files?path=" + str(j.get("log") or ""), "kind": "file"}] if j.get("log") else [],
                      "tok": 0, "cost": None, "turns": 0, "href": "/files?path=" + str(j.get("log") or "") if j.get("log") else None})
    for pm in pending:
        if pm.get("id") in card_ids:
            continue
        tiles.append({"key": f"permit:{pm.get('id')}", "kind": "permit", "run": None, "thread": None, "title": pm.get("summary") or "an action waits for your yes",
                      "state": "waiting", "started": pm.get("created_at"), "elapsed_s": 0, "steps": 0, "agents": 0, "last": "proposed earlier, still waiting",
                      "cards": [pm], "links": [], "tok": 0, "cost": None, "turns": 0, "href": None})
    def sort_key(tl):
        recency = -(epoch(tl.get("started")) if tl.get("started") else 0)
        return (BOARD_ORDER.get(tl["state"], 9), recency)
    tiles.sort(key=sort_key)
    counts = {k: sum(1 for tl in tiles if tl["state"] == k) for k in BOARD_ORDER}
    return {"tiles": tiles[:40], "counts": counts, "now": iso(now)}


# ---- Permit history (hbar 2026-10-12: "a place where we can see the historic record of all the permits") ----
# permitd writes one line per event to permitd-audit.jsonl: proposed, approved, denied, executed, failed,
# refused, approve_refused (each with permit_id; proposed/approved/denied carry tool and summarized args).
# The bridge adds permit-decisions.jsonl beside it: who decided (person, standing allow, same turn, judged,
# nobody watching, timeout) and why. History joins the two by permit id. Read-only; never shows secrets.

_SECRET_SHAPED = re.compile(r"(sk-[A-Za-z0-9_-]{12,}|gh[pousr]_[A-Za-z0-9]{20,}|xox[abpr]-[A-Za-z0-9-]{10,}|"
                            r"AKIA[0-9A-Z]{16}|eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{10,}|[A-Fa-f0-9]{40,})")
_FINAL = {"executed": "allowed", "approved": "allowed", "failed": "allowed, failed", "denied": "refused",
          "refused": "refused", "approve_refused": "refused", "proposed": "pending"}


def _scrub(s) -> str:
    return _SECRET_SHAPED.sub("[secret-shaped, hidden]", str(s or ""))


def _jsonl(path) -> list:
    out = []
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if isinstance(rec, dict):
                    out.append(rec)
    except OSError:
        pass
    return out


def permit_history(audit_path, decisions_path=None, offset: int = 0, limit: int = 50, thread: str = "",
                   decision: str = "", tool: str = "", q: str = "") -> dict:
    """Every permit, newest first, with what it was, how it ended and who decided. Filters: thread
    (session id prefix), decision (allowed / refused / pending), tool (box method or platform), q (text)."""
    permits: dict = {}
    order: list = []
    loose = []
    for rec in _jsonl(audit_path):
        pid = rec.get("permit_id")
        if not pid:
            # an event with no permit (the gate refused before one existed): keep the reason only
            loose.append({"id": "", "ts": rec.get("ts", ""), "tool": "", "method": "", "platform": "", "summary": "",
                          "decision": "refused", "by": "the gate", "why": _scrub(rec.get("reason") or rec.get("event")),
                          "thread": "", "events": [rec.get("event", "")]})
            continue
        p = permits.get(pid)
        if p is None:
            p = permits[pid] = {"id": pid, "ts": rec.get("ts", ""), "tool": rec.get("tool", ""), "method": "",
                                "platform": "", "summary": "", "decision": "pending", "by": "", "why": "",
                                "thread": "", "events": []}
            order.append(pid)
        args = rec.get("args") or {}
        if isinstance(args, dict) and args:
            p["method"] = p["method"] or str(args.get("method") or "")
            p["platform"] = p["platform"] or str(args.get("platform") or "")
            p["summary"] = p["summary"] or _scrub(args.get("summary") or args.get("action_id") or "")
        ev = rec.get("event", "")
        p["events"].append(ev)
        if ev in _FINAL and ev != "proposed":
            p["decision"] = _FINAL[ev]
            p["decided_at"] = rec.get("ts", "")
        if rec.get("reason") and not p["why"]:
            p["why"] = _scrub(rec.get("reason"))
    for d in _jsonl(decisions_path) if decisions_path else []:
        p = permits.get(d.get("permit_id"))
        if p is None:
            continue
        p["by"] = str(d.get("by") or "")
        p["why"] = _scrub(d.get("why") or p["why"])
        p["thread"] = str(d.get("session") or "")
    rows = [permits[k] for k in order] + loose
    for p in rows:
        if not p["by"]:
            p["by"] = "the gate" if p["decision"] == "refused" and "denied" not in p["events"] else "not recorded"
    rows.sort(key=lambda r: r.get("ts") or "", reverse=True)
    if thread:
        rows = [r for r in rows if r["thread"].startswith(thread)]
    if decision:
        rows = [r for r in rows if r["decision"].startswith(decision)]
    if tool:
        rows = [r for r in rows if tool in (r["method"], r["platform"], r["tool"])]
    if q:
        ql = q.lower()
        rows = [r for r in rows if ql in (r["summary"] + " " + r["why"]).lower()]
    total = len(rows)
    offset = max(0, int(offset or 0))
    limit = max(1, min(200, int(limit or 50)))
    return {"total": total, "offset": offset, "limit": limit, "items": rows[offset:offset + limit]}


# ---- Box map (hbar 2026-10-12: "a map, a diagram of all the spokes and all the parts") ----
# Facts are the owner's file (in the world: ops/box-map/boxes.json); the tailnet adds who is online now.
# Tailnet devices are matched by IP only; a device the facts do not list shows its IP and OS, never its
# host name (a name can carry something private). Read-only.

def box_map(facts: dict, peers: list | None, self_ip: str = "") -> dict:
    boxes = [dict(b) for b in (facts or {}).get("boxes") or [] if isinstance(b, dict) and b.get("id")]
    by_ip = {str(p.get("ip") or ""): p for p in (peers or []) if p.get("ip")}
    known = set()
    for b in boxes:
        ip = str(b.get("tailnet_ip") or "")
        if not ip:
            b["online"] = None                      # not on the tailnet: state unknown from here
        elif ip == self_ip:
            b["online"] = True
            known.add(ip)
        elif peers is None:
            b["online"] = None
        else:
            p = by_ip.get(ip)
            b["online"] = bool(p and p.get("online"))
            known.add(ip)
    for ip, p in sorted(by_ip.items()):
        if ip not in known:
            boxes.append({"id": "unlisted-" + ip, "label": f"unlisted device ({p.get('os') or 'unknown os'})",
                          "ring": 1, "kind": "unlisted", "tailnet_ip": ip, "online": bool(p.get("online")),
                          "runs": [], "users": [], "doors": [], "inside": [],
                          "gaps": ["not in the facts file: add it to ops/box-map/boxes.json"]})
    return {"center": (facts or {}).get("center") or "", "about": (facts or {}).get("about") or "",
            "tailnet": peers is not None, "boxes": boxes}


# ---- Compute view (2026-10-15): which models live on which machine ----
# A box in the facts file may declare its Ollama endpoint(s): "ollama": "http://<host>:11434" (or a list).
# The bridge passes those to the brain api (POST /compute/models), which reads every endpoint live and marks
# each model local or closed with api/privacy.py; this side only assigns endpoints to boxes. Read-only.

def declared_ollama(facts: dict) -> list:
    out = []
    for b in (facts or {}).get("boxes") or []:
        if not isinstance(b, dict) or not b.get("id"):
            continue
        v = b.get("ollama")
        for u in ([v] if isinstance(v, str) else v if isinstance(v, list) else []):
            if isinstance(u, str) and u.strip():
                out.append({"box": str(b["id"]), "url": u.strip()})
    return out


def _url_host(url: str) -> str:
    try:
        from urllib.parse import urlparse
        return (urlparse(url).hostname or "").lower()
    except Exception:
        return ""


def compute_view(facts: dict, res: dict | None) -> dict:
    """Join the api's compute snapshot with the facts: the box's own Ollama goes to the center box, the spoke
    to the box whose tailnet or public IP (or host) is the spoke URL's host. Endpoints the api already tied to
    a declared box keep it. An unanswered api is an empty view with a reason, never an error page."""
    if not isinstance(res, dict) or "endpoints" not in res:
        return {"ok": False, "error": "the brain api did not answer the compute read (is BRAIN_API_KEY in the bridge env?)",
                "endpoints": [], "hosted": [], "summary": {}, "rule": ""}
    boxes = [b for b in (facts or {}).get("boxes") or [] if isinstance(b, dict) and b.get("id")]
    center = (facts or {}).get("center") or next((b["id"] for b in boxes if (b.get("ring") or 0) == 0), "")
    by_addr = {}
    for b in boxes:
        for k in ("tailnet_ip", "public_ip", "host"):
            v = str(b.get(k) or "").strip().lower()
            if v:
                by_addr.setdefault(v, b["id"])
    eps = []
    for e in res.get("endpoints") or []:
        if not isinstance(e, dict):
            continue
        e = dict(e)
        ids = list(e.get("boxes") or [])
        roles = e.get("roles") or []
        if not ids and "box" in roles and center:
            ids.append(center)
        if not ids and "spoke" in roles:
            hit = by_addr.get(_url_host(str(e.get("url") or "")))
            if hit:
                ids.append(hit)
        e["boxes"] = ids
        eps.append(e)
    return {"ok": True, "at": res.get("at"), "cached": bool(res.get("cached")), "rule": res.get("rule") or "",
            "endpoints": eps, "hosted": res.get("hosted") or [], "summary": res.get("summary") or {}}


# ---- Agent shelf (2026-10-15): the ready agent kinds, from the owner's file ----
# The file (in the world: ops/agent-shelf/shelf.json; example in templates/agent-shelf.example.json) is
#   {"about": "...", "legions": [{"id": "...", "name": "..."}], "agents": [{...}, ...]}
# and each agent carries id, name, legion, mission (one line), tools (list), model and/or model_class,
# runs_on (a box id), permit (what always asks) and an optional cost note (free text, the owner's own words).
# A malformed entry is left off the shelf and named in `errors`; the rest still show. Read-only.

SHELF_REL = "ops/agent-shelf/shelf.json"
_SHELF_ID = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
_SHELF_TEXT = {"name": 80, "legion": 64, "mission": 200, "model": 120, "model_class": 64, "runs_on": 64,
               "permit": 240, "cost": 240}


def _shelf_agent(a, seen: set):
    if not isinstance(a, dict):
        return None, "not an object"
    aid = a.get("id")
    if not isinstance(aid, str) or not _SHELF_ID.match(aid):
        return None, "id must be a lowercase slug (a-z, 0-9, . _ -), up to 64 characters"
    if aid in seen:
        return None, f"{aid}: duplicate id"
    out = {"id": aid}
    for k, cap in _SHELF_TEXT.items():
        v = a.get(k)
        if v is None:
            continue
        if not isinstance(v, str):
            return None, f"{aid}: {k} must be text"
        v = v.strip()
        if "\n" in v or "\r" in v:
            return None, f"{aid}: {k} must be one line"
        if len(v) > cap:
            return None, f"{aid}: {k} is longer than {cap} characters"
        if v:
            out[k] = v
    for k in ("name", "legion", "mission", "runs_on", "permit"):
        if k not in out:
            return None, f"{aid}: {k} is required"
    if "model" not in out and "model_class" not in out:
        return None, f"{aid}: give a model or a model_class"
    tools = a.get("tools", [])
    if not isinstance(tools, list) or not all(isinstance(t, str) and t.strip() and len(t) <= 80 for t in tools):
        return None, f"{aid}: tools must be a list of short names"
    out["tools"] = [t.strip() for t in tools][:40]
    return out, None


def parse_shelf(obj) -> dict:
    """Validate a shelf document. Returns {"agents", "legions", "errors", "about"}."""
    if not isinstance(obj, dict) or not isinstance(obj.get("agents"), list):
        return {"agents": [], "legions": [], "errors": ["the file must be an object with an \"agents\" list"], "about": ""}
    agents, errors, seen = [], [], set()
    for i, a in enumerate(obj["agents"]):
        got, why = _shelf_agent(a, seen)
        if got is None:
            errors.append(f"entry {i + 1}: {why}")
            continue
        seen.add(got["id"])
        agents.append(got)
    legions, lseen = [], set()
    for l in obj.get("legions") or []:
        if isinstance(l, dict) and isinstance(l.get("id"), str) and l["id"].strip() and l["id"] not in lseen:
            lseen.add(l["id"])
            legions.append({"id": l["id"].strip()[:64], "name": str(l.get("name") or l["id"]).strip()[:80]})
    for a in agents:  # a legion named only on an agent still gets a chip
        if a["legion"] not in lseen:
            lseen.add(a["legion"])
            legions.append({"id": a["legion"], "name": a["legion"]})
    about = obj.get("about") if isinstance(obj.get("about"), str) else ""
    return {"agents": agents, "legions": legions, "errors": errors, "about": about[:400]}


def load_shelf(path) -> dict:
    p = Path(path)
    base = {"path": str(p), "rel": SHELF_REL}
    if not p.is_file():
        return {**base, "exists": False, "agents": [], "legions": [], "errors": [], "about": ""}
    try:
        obj = json.loads(p.read_text())
    except Exception as e:
        return {**base, "exists": True, "agents": [], "legions": [], "about": "",
                "errors": [f"not valid JSON: {type(e).__name__}"]}
    return {**base, "exists": True, **parse_shelf(obj)}


# Commit cards (2026-10-23, hbar: "when you put these numbers in terms of the commits, I can click on it
# and a small card will appear that quickly describes what it is ... a good safety practice too").
# A short hash in a message is looked up in the world's repositories (the world itself, systems/*/repos/*,
# then any extra roots such as the brain checkout): subject, repository, author, date, files touched, and
# whether origin already has it. Read-only git; the first repository that holds the object wins.
SHA_RE = re.compile(r"^[0-9a-f]{7,40}$")


def commit_repos(world: str, extra: tuple = ()) -> list:
    out = []
    if world and Path(world, ".git").exists():
        out.append(Path(world))
        for g in sorted(Path(world, "systems").glob("*/repos/*/.git")):
            out.append(g.parent)
        for g in sorted(Path(world, "systems").glob("*/.git")):   # the few systems with a top-level .git
            out.append(g.parent)
    for e in extra:
        if e and Path(e, ".git").exists() and Path(e) not in out:
            out.append(Path(e))
    return out


def _git(repo, *args, timeout: int = 6) -> tuple:
    try:
        # the repos may belong to the hands: their own config must not run anything in the bridge
        # (audit 2026-11-13): no fsmonitor, no hooks, no external diff or textconv, no pager
        r = subprocess.run(["git", "--no-optional-locks", "-c", "safe.directory=*", "-c", "core.fsmonitor=false",
                            "-c", "core.hooksPath=/dev/null", "-c", "diff.external=", "-c", "core.pager=cat",
                            "-C", str(repo), *args],
                           capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout
    except Exception:
        return 1, ""


def commit_info(sha: str, repos: list) -> dict:
    sha = (sha or "").strip().lower()
    if not SHA_RE.match(sha):
        return {"ok": False, "error": "not a commit hash (7 to 40 hex characters)"}
    for repo in repos:
        rc, _ = _git(repo, "cat-file", "-e", f"{sha}^{{commit}}")
        if rc != 0:
            continue
        rc, head = _git(repo, "show", "--no-ext-diff", "--no-textconv", "-s", "--format=%H%x1f%s%x1f%an%x1f%aI%x1f%b", sha)
        if rc != 0:
            continue
        full, subject, author, date, body = (head.rstrip("\n").split("\x1f") + [""] * 5)[:5]
        _, stat = _git(repo, "show", "--no-ext-diff", "--no-textconv", "--format=", "--numstat", sha)
        files = []
        for line in stat.splitlines():
            parts = line.split("\t")
            if len(parts) == 3:
                files.append({"path": parts[2], "add": parts[0], "del": parts[1]})
        _, remotes = _git(repo, "branch", "-r", "--contains", full)
        _, local = _git(repo, "branch", "--contains", full, "--format=%(refname:short)")
        _, url = _git(repo, "remote", "get-url", "origin")
        return {"ok": True, "sha": full, "short": full[:7], "subject": subject[:300], "body": body.strip()[:600],
                "author": author[:120], "date": date, "repo": str(repo), "origin": url.strip()[:200],
                "pushed": bool(remotes.strip()), "branches": [b for b in local.split() if b][:6],
                "files": files[:12], "files_total": len(files)}
    return {"ok": False, "error": f"{sha} is not in any repository of the world"}
