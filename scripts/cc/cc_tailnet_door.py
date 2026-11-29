"""cc_tailnet_door: a read-only page door on the box's tailnet address. Created 2026-11-29 (TAILNET-DOOR-1).

Imported by cc-bridge.py (same directory). Standard library only.

Why: a multi-file page (modules, a folder of its own) cannot run from the console's desk door, which serves
desk HTML sandboxed with an opaque origin. An ad-hoc `python -m http.server` on the tailnet address was the
quick way round it, and it was refused: a second door beside the console, the whole desk, nobody watching it.
This is the reviewed version. The owner switches it on in Settings; the bridge runs it as a thread of its own
process, so it is seen on /settings, stops at once on the Stop, comes back with the console when it was left
on, and can never outlive the bridge as an orphan.

What it is, by construction:
- GET and HEAD only. Every other method gets 405; there is no write route.
- One folder (CC_TAILNET_DOOR_DIR, default <out>/rooms). A path is decoded once and refused when it still
  holds a percent sign, a backslash, a NUL, an empty or dot-led segment (".." and every dotfile), a name that
  looks like a secret, or any symlink on the way; the resolved file must sit inside the folder.
- No directory listing: a folder answers with its index.html or 404.
- Bound only to the box's tailnet address (CC_TAILNET_DOOR_ADDR, else `tailscale ip -4`), which must lie in
  the tailnet ranges (100.64.0.0/10, fd7a:115c:a1e0::/48). Never 0.0.0.0, ::, loopback or a public address;
  absent address = the door does not start and says why.
- Off by default. The switch lives in the bridge's state folder, never in a tracked file.
- No CORS headers, nosniff, no-referrer, no-store. The last 20 requests (time, method, path, status) are kept
  in memory for /settings; no bodies, no headers, no client addresses.
"""
from __future__ import annotations

import collections
import ipaddress
import json
import mimetypes
import os
import re
import shutil
import socket
import stat
import subprocess
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DEFAULT_PORT = 8800
TAILNET_RANGES = (ipaddress.ip_network("100.64.0.0/10"), ipaddress.ip_network("fd7a:115c:a1e0::/48"))
LOG_N = 20
# Names refused anywhere in a path, whatever the folder holds: keys, env files, credentials.
SECRET_NAME = re.compile(
    r"(^|[._-])(env|secrets?|tokens?|passw(or)?ds?|credentials?|private|apikeys?|api[._-]keys?)([._-]|$)"
    r"|\.(pem|key|p12|pfx|kdbx|asc|gpg)$|^id_(rsa|dsa|ecdsa|ed25519)|^authorized_keys$|^known_hosts$",
    re.IGNORECASE)
TYPES = {
    ".html": "text/html; charset=utf-8", ".htm": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8", ".mjs": "text/javascript; charset=utf-8",
    ".json": "application/json", ".map": "application/json", ".txt": "text/plain; charset=utf-8",
    ".md": "text/plain; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp", ".avif": "image/avif",
    ".ico": "image/x-icon", ".wasm": "application/wasm", ".woff": "font/woff", ".woff2": "font/woff2",
    ".ttf": "font/ttf", ".otf": "font/otf", ".mp3": "audio/mpeg", ".wav": "audio/wav", ".ogg": "audio/ogg",
    ".m4a": "audio/mp4", ".mp4": "video/mp4", ".webm": "video/webm", ".pdf": "application/pdf",
    ".glb": "model/gltf-binary", ".gltf": "model/gltf+json", ".csv": "text/csv; charset=utf-8",
}


class DoorError(Exception):
    """The door cannot start, with the reason the owner reads on /settings."""


def tailnet_ok(addr: str, ranges=TAILNET_RANGES) -> bool:
    """True when addr is a single address inside the tailnet ranges. Pure; tested."""
    try:
        ip = ipaddress.ip_address((addr or "").strip())
    except ValueError:
        return False
    return not ip.is_unspecified and any(ip in r for r in ranges)


def detect_address(env: dict | None = None) -> str:
    """The configured address, else the first IPv4 `tailscale ip -4` gives, else ''."""
    env = os.environ if env is None else env
    given = (env.get("CC_TAILNET_DOOR_ADDR") or "").strip()
    if given:
        return given
    try:
        r = subprocess.run(["tailscale", "ip", "-4"], capture_output=True, text=True, timeout=5)
        if r.returncode == 0:
            return (r.stdout.split() or [""])[0]
    except (OSError, subprocess.SubprocessError):
        pass
    return ""


def resolve(root: Path, raw_path: str) -> Path | None:
    """The file a request path names inside root, or None when it is refused. Pure on the file system
    (lstat only, nothing opened); tested. A folder resolves to its index.html."""
    path = urllib.parse.urlsplit(raw_path or "/").path
    try:
        path = urllib.parse.unquote(path, errors="strict")
    except UnicodeDecodeError:
        return None
    if "%" in path or "\\" in path or "\x00" in path or not path.startswith("/"):
        return None
    parts = path[1:].split("/")
    if parts and parts[-1] == "":
        parts = parts[:-1] + ["index.html"]
    if not parts:
        parts = ["index.html"]
    for p in parts:
        if not p or p.startswith(".") or SECRET_NAME.search(p) or any(ord(c) < 32 for c in p):
            return None
    try:
        base = root.resolve(strict=True)
    except OSError:
        return None
    cur = base
    for p in parts:
        cur = cur / p
        try:
            st = os.lstat(cur)
        except OSError:
            return None
        if stat.S_ISLNK(st.st_mode):
            return None
    if stat.S_ISDIR(st.st_mode):
        cur = cur / "index.html"
        try:
            st = os.lstat(cur)
        except OSError:
            return None
        if not stat.S_ISREG(st.st_mode):
            return None
    if not stat.S_ISREG(st.st_mode):
        return None
    real = Path(os.path.realpath(cur))
    if real != base and base not in real.parents:
        return None
    return real


def content_type(path: Path) -> str:
    ext = path.suffix.lower()
    return TYPES.get(ext) or mimetypes.guess_type(path.name)[0] or "application/octet-stream"


class Door:
    """The switch, the server thread and the request log. One per bridge."""

    def __init__(self, state_dir, folder, port: int = DEFAULT_PORT, address_fn=None, ranges=TAILNET_RANGES,
                 member: str = ""):
        self.state_file = Path(state_dir) / "tailnet-door.json"
        self.folder = Path(folder)
        self.port = int(port)
        self.address_fn = address_fn or detect_address
        self.ranges = ranges
        self.member = member
        self.log = collections.deque(maxlen=LOG_N)
        self.lock = threading.Lock()
        self.httpd = None
        self.thread = None
        self.address = ""
        self.error = ""
        self.started_at = None

    # ---- the switch (persisted, off by default) ----
    def wanted(self) -> bool:
        try:
            return json.loads(self.state_file.read_text()).get("on") is True
        except (OSError, ValueError, AttributeError):
            return False

    def _save(self, on: bool) -> None:
        self.state_file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        tmp = self.state_file.with_suffix(".tmp")
        tmp.write_text(json.dumps({"on": bool(on), "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}))
        os.chmod(tmp, 0o600)
        tmp.replace(self.state_file)

    def set_on(self, on) -> dict:
        if not isinstance(on, bool):
            raise ValueError("on must be true or false")
        if on and self.member:
            raise ValueError("a member's brain does not open a door on the box's tailnet")
        self._save(on)
        if on:
            self.start()
        else:
            self.stop()
        return self.view()

    def boot(self) -> None:
        """At bridge start: open the door again only when the owner left it on."""
        if self.wanted() and not self.member:
            self.start()

    # ---- the server ----
    def running(self) -> bool:
        return self.httpd is not None

    def start(self) -> None:
        with self.lock:
            if self.httpd is not None:
                return
            self.error = ""
            addr = (self.address_fn() or "").strip()
            self.address = addr
            try:
                if not addr:
                    raise DoorError("no tailnet address on this box (is Tailscale up?)")
                if not tailnet_ok(addr, self.ranges):
                    raise DoorError(f"{addr} is not a tailnet address; the door binds only to one")
                if not self.folder.is_dir() or self.folder.is_symlink():
                    raise DoorError(f"the folder {self.folder} is missing")
                handler = _handler(self)
                cls = _V6Server if ":" in addr else ThreadingHTTPServer
                try:
                    httpd = cls((addr, self.port), handler)
                except OSError as e:
                    raise DoorError(f"cannot bind {addr}:{self.port} ({e.strerror or e})") from None
            except DoorError as e:
                self.error = str(e)
                return
            httpd.daemon_threads = True
            self.httpd = httpd
            self.started_at = time.time()
            self.thread = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.2},
                                           name="tailnet-door", daemon=True)
            self.thread.start()

    def stop(self) -> None:
        with self.lock:
            httpd, self.httpd = self.httpd, None
            th, self.thread = self.thread, None
            self.started_at = None
        if httpd is not None:
            httpd.shutdown()
            httpd.server_close()
        if th is not None:
            th.join(timeout=3)

    def record(self, method: str, path: str, status: int) -> None:
        self.log.appendleft({"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "method": method,
                             "path": path[:200], "status": status})

    def view(self) -> dict:
        on = self.wanted()
        addr = self.address if self.running() else ""
        return {"on": on, "running": self.running(), "address": addr, "port": self.port,
                "folder": str(self.folder), "url": f"http://{addr}:{self.port}/" if addr and ":" not in addr else
                (f"http://[{addr}]:{self.port}/" if addr else ""),
                "error": self.error if on and not self.running() else "", "member": bool(self.member),
                "requests": list(self.log)}


class _V6Server(ThreadingHTTPServer):
    address_family = socket.AF_INET6


def _handler(door: Door):
    class H(BaseHTTPRequestHandler):
        server_version = "tailnet-door"
        sys_version = ""
        protocol_version = "HTTP/1.1"

        def log_message(self, *_a):  # the door's own log is door.log; nothing to stderr
            pass

        def _plain(self, code: int, text: str, extra: dict | None = None) -> None:
            body = (text + "\n").encode()
            self.send_response(code)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self._safe_headers()
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)
            door.record(self.command, self.path, code)

        def _safe_headers(self) -> None:
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.close_connection = True

        def _serve(self) -> None:
            if not door.running():
                return self._plain(503, "door closed")
            f = resolve(door.folder, self.path)
            if f is None:
                return self._plain(404, "not found")
            try:
                fh = open(f, "rb")
            except OSError:
                return self._plain(404, "not found")
            with fh:
                size = os.fstat(fh.fileno()).st_size
                self.send_response(200)
                self.send_header("Content-Type", content_type(f))
                self.send_header("Content-Length", str(size))
                self._safe_headers()
                self.end_headers()
                if self.command != "HEAD":
                    try:
                        shutil.copyfileobj(fh, self.wfile)
                    except (BrokenPipeError, ConnectionResetError):
                        pass
            door.record(self.command, self.path, 200)

        def do_GET(self):  # noqa: N802
            self._serve()

        def do_HEAD(self):  # noqa: N802
            self._serve()

        def _refuse(self):
            self._plain(405, "read only: GET and HEAD", {"Allow": "GET, HEAD"})

        do_POST = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = do_TRACE = do_CONNECT = _refuse
    return H
