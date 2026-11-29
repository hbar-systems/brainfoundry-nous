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

Hardened 2026-11-29 (TAILNET-PUSH-1, the adversarial review before the push):
- Picked devices only. The tailnet as a whole is not trusted: its live filter can be wider than the written
  policy (that day every tailnet node, the sz upload box included, could reach every port of the box). The
  owner picks devices on /settings; a connection from any other address is closed before a byte is read and
  only counted. No device picked = the door does not start.
- Host header must name the door (its address, or the box's own tailnet names): a DNS-rebinding page in the
  owner's browser cannot read the folder through a name it controls.
- A 10 s socket timeout and at most 32 connections at once, so a slow or flooding peer cannot pile threads
  into the bridge's process.
- The file is opened by walking the folder with O_NOFOLLOW from a directory descriptor (no check-then-open
  race), and a file with more than one hard link is refused.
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
MAX_CONN = 32          # connections served at once; the rest are closed unread
SOCK_TIMEOUT = 10      # seconds a connection may sit idle (slowloris)
MAX_PEERS = 32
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


def _ts_status() -> dict:
    try:
        r = subprocess.run(["tailscale", "status", "--json"], capture_output=True, text=True, timeout=5)
        if r.returncode == 0:
            return json.loads(r.stdout)
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    return {}


def detect_names() -> list:
    """The box's own tailnet names (MagicDNS full name and its first label), for the Host check."""
    name = ((_ts_status().get("Self") or {}).get("DNSName") or "").rstrip(".").lower()
    return [name, name.split(".")[0]] if name else []


def detect_devices() -> list:
    """The tailnet's devices as [{name, ip}] for the picker on /settings (first IPv4 of each)."""
    st = _ts_status()
    out = []
    for n in [st.get("Self") or {}] + list((st.get("Peer") or {}).values()):
        ips = [i for i in (n.get("TailscaleIPs") or []) if ":" not in i]
        if ips:
            out.append({"name": (n.get("HostName") or n.get("DNSName") or ips[0])[:64], "ip": ips[0],
                        "online": bool(n.get("Online"))})
    return out


def host_ok(host: str, addr: str, port: int, names=()) -> bool:
    """True when a Host header names the door: its address or one of the box's tailnet names, with or
    without the door's port. Pure; tested."""
    h = (host or "").strip().lower()
    if not h:
        return False
    if h.startswith("["):
        hostpart, _, rest = h[1:].partition("]")
        portpart = rest[1:] if rest.startswith(":") else ("" if not rest else None)
    elif h.count(":") == 1:
        hostpart, portpart = h.split(":")
    else:
        hostpart, portpart = h, ""
    if portpart is None or portpart not in ("", str(port)):
        return False
    hostpart = hostpart.rstrip(".")
    allowed = {(addr or "").lower()} | {n.lower() for n in names if n}
    return hostpart in allowed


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
    if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
        return None
    real = Path(os.path.realpath(cur))
    if real != base and base not in real.parents:
        return None
    return real


def open_inside(root: Path, real: Path) -> int | None:
    """Open the file resolve() named without following any link on the way: walk from the folder's own
    descriptor one name at a time with O_NOFOLLOW, so a name swapped for a symlink (or a FIFO) after the
    check is refused, not followed. Returns a read-only descriptor of a regular, singly linked file, or None."""
    try:
        base = root.resolve(strict=True)
        rel = real.relative_to(base).parts
    except (OSError, ValueError):
        return None
    if not rel:
        return None
    flags = os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
    try:
        fd = os.open(base, flags | os.O_DIRECTORY)
    except OSError:
        return None
    try:
        for i, name in enumerate(rel):
            last = i == len(rel) - 1
            nfd = os.open(name, flags | (os.O_NONBLOCK if last else os.O_DIRECTORY), dir_fd=fd)
            os.close(fd)
            fd = nfd
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
            raise OSError("not a plain file")
        os.set_blocking(fd, True)
        out, fd = fd, -1
        return out
    except OSError:
        return None
    finally:
        if fd >= 0:
            os.close(fd)


def content_type(path: Path) -> str:
    ext = path.suffix.lower()
    return TYPES.get(ext) or mimetypes.guess_type(path.name)[0] or "application/octet-stream"


class Door:
    """The switch, the server thread and the request log. One per bridge."""

    def __init__(self, state_dir, folder, port: int = DEFAULT_PORT, address_fn=None, ranges=TAILNET_RANGES,
                 member: str = "", names_fn=None, devices_fn=None):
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
        self.names_fn = names_fn or detect_names
        self.devices_fn = devices_fn or detect_devices
        self.names = []
        self.refused = 0
        self._devices = ([], 0.0)

    # ---- the switch (persisted, off by default) ----
    def _state(self) -> dict:
        try:
            d = json.loads(self.state_file.read_text())
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def wanted(self) -> bool:
        return self._state().get("on") is True

    def peers(self) -> list:
        """The devices the owner picked, re-checked on every read (a hand-edited file cannot add 0.0.0.0/0)."""
        p = self._state().get("peers")
        return [a for a in p if isinstance(a, str) and tailnet_ok(a, self.ranges)][:MAX_PEERS] \
            if isinstance(p, list) else []

    def _save(self, on: bool, peers: list | None = None) -> None:
        self.state_file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        tmp = self.state_file.with_suffix(".tmp")
        tmp.write_text(json.dumps({"on": bool(on), "peers": self.peers() if peers is None else peers,
                                   "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}))
        os.chmod(tmp, 0o600)
        tmp.replace(self.state_file)

    def set_peers(self, peers) -> dict:
        """The owner's pick of devices that may open the door. Each must be one tailnet address."""
        if not isinstance(peers, list) or len(peers) > MAX_PEERS:
            raise ValueError(f"peers must be a list of at most {MAX_PEERS} tailnet addresses")
        clean = []
        for a in peers:
            if not isinstance(a, str) or not tailnet_ok(a, self.ranges):
                raise ValueError(f"{str(a)[:60]!r} is not one tailnet address")
            a = str(ipaddress.ip_address(a.strip()))
            if a not in clean:
                clean.append(a)
        self._save(self.wanted(), clean)
        if self.wanted() and not self.running():
            self.start()
        return self.view()

    def peer_ok(self, client_ip: str) -> bool:
        try:
            ip = ipaddress.ip_address((client_ip or "").split("%")[0])
        except ValueError:
            return False
        if ip.version == 6 and ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        return str(ip) in self.peers()

    def devices(self) -> list:
        lst, at = self._devices
        if time.time() - at > 60:
            try:
                lst = self.devices_fn() or []
            except Exception:  # noqa: BLE001  the picker is a convenience; the door does not depend on it
                lst = []
            self._devices = (lst, time.time())
        return lst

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
                if not self.peers():
                    raise DoorError("no device picked: pick below who may open it")
                try:
                    self.names = [n for n in (self.names_fn() or []) if isinstance(n, str)]
                except Exception:  # noqa: BLE001  names are optional; the address always works
                    self.names = []
                handler = _handler(self)
                cls = _V6Server if ":" in addr else _Server
                try:
                    httpd = cls((addr, self.port), handler)
                    httpd.door = self
                except OSError as e:
                    raise DoorError(f"cannot bind {addr}:{self.port} ({e.strerror or e})") from None
            except DoorError as e:
                self.error = str(e)
                return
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
                "peers": self.peers(), "refused": self.refused,
                "devices": [] if self.member else self.devices(), "requests": list(self.log)}


class _Server(ThreadingHTTPServer):
    """Picked devices only, at most MAX_CONN at once; everything else is closed before a byte is read."""
    daemon_threads = True
    door = None

    def server_activate(self):
        self.slots = threading.BoundedSemaphore(MAX_CONN)
        super().server_activate()

    def verify_request(self, request, client_address):
        if self.door is None or not self.door.peer_ok(client_address[0]):
            if self.door is not None:
                self.door.refused += 1
            return False
        return True

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            self.door.refused += 1
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()


class _V6Server(_Server):
    address_family = socket.AF_INET6


def _handler(door: Door):
    class H(BaseHTTPRequestHandler):
        server_version = "tailnet-door"
        sys_version = ""
        protocol_version = "HTTP/1.1"
        timeout = SOCK_TIMEOUT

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
            if not host_ok(self.headers.get("Host", ""), door.address, door.port, door.names):
                return self._plain(421, "wrong host: open the door by its tailnet address")
            f = resolve(door.folder, self.path)
            fd = open_inside(door.folder, f) if f is not None else None
            if fd is None:
                return self._plain(404, "not found")
            with os.fdopen(fd, "rb") as fh:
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
