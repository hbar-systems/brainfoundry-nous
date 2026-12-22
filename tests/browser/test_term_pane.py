"""tests/browser/test_term_pane.py: the terminal keeps his place (TERM-PANE-1, 2026-12-22).

hbar, verbatim: "Inside my side stuff appears like this terminal, but I don't know what the copy so I have to close it but
then I lose where I am and I don't know how to get back to the terminal after I copy it."

    Chromium (Playwright) -> a front (this file): /cc/* and the thread read from a small fake bridge; /claude/ is a mock
    ttyd page that, like ttyd 1.7.4, sets window.term (paste, focus, getSelection, onSelectionChange) and counts its
    own loads; the rest to the built console (next standalone). Nothing is sent anywhere, no shell runs.

Checks, in a side-by-side slot (/cc?pane=1, 720 wide), on the console page at 1440 and on a phone at 390:
  - the terminal opens in the lower half (slot, phone) or beside (1440) and the chat stays visible above it / beside it;
  - "hide" folds it to the bar under the tools row; the frame is the same window (no second load), its scrollback
    position unchanged; one press on the bar brings it back;
  - "run in terminal" on a bash block types the command into the shell's input without a newline (no Enter), opening
    the dock from the bar; a json block has no such press; the inline command has the small one;
  - "copy selection" copies what was selected in the shell; "close the window" sits behind "..."; the divider drags.
No page error. TP1_SHOTS=<dir> saves the pages for the report.

Run:  NOUS_CONSOLE_BUILD=<ui> /home/hands/.local/venvs/nous-browser/bin/python -m pytest tests/browser/test_term_pane.py -q
"""
from __future__ import annotations

import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
BUILD = Path(os.environ.get("NOUS_CONSOLE_BUILD", str(REPO / "ui")))
SERVER_JS = BUILD / ".next" / "standalone" / "server.js"
CHROME_LIBS = Path(os.environ.get("NOUS_CHROME_LIBS", str(Path.home() / ".local/chromelibs/root/usr/lib/aarch64-linux-gnu")))
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(Path.home() / ".cache" / "ms-playwright"))
SHOTS = os.environ.get("TP1_SHOTS")

THREAD = "0000000a-0000-4000-8000-00000000000a"
CMD = "sudo bash /home/hands/world/ops/2026-12-21_institutions-2/door-showcase-1.sh"
ANSWER = ("(demo) The door script is ready. Run it on the box:\n\n"
          "```bash\n" + CMD + "\n```\n\n"
          "It prints the room as json, like this:\n\n"
          "```json\n{\"room\": \"hbar\", \"kind\": \"private\"}\n```\n\n"
          "Then check the units with `systemctl status caddy` and tell me what it says.\n")

# the mock ttyd page: a scrollback of 160 lines, an input line, window.term like ttyd 1.7.4's (paste, focus,
# getSelection, onSelectionChange); every load is counted by the front, so a reload would show
TTYD = """<!doctype html><html><head><meta charset="utf-8"><title>brain</title></head>
<body style="margin:0;background:#141210;color:#e8e0d5;font:13px/1.35 'DM Mono',Menlo,monospace">
<div id="s" style="height:100vh;overflow:auto;white-space:pre;padding:4px 8px;box-sizing:border-box"></div>
<script>
window.__born = Math.random().toString(36).slice(2)
var s = document.getElementById('s'), input = '', sel = '', cbs = [], lines = []
for (var i = 1; i <= 160; i++) lines.push('(mock ttyd) line ' + i + ' of the scrollback: ' + (i % 7 ? 'ok' : 'receipt_verified true'))
function draw(bottom) { s.textContent = lines.join('\\n') + '\\nhbar@hbar:~/brain$ ' + input; if (bottom) s.scrollTop = s.scrollHeight }
window.term = {
  paste: function (t) { input += t; draw(true) },
  focus: function () { s.focus() },
  getSelection: function () { return sel },
  onSelectionChange: function (cb) { cbs.push(cb); return { dispose: function () {} } },
  __select: function (t) { sel = t; cbs.forEach(function (c) { c() }) },
  __input: function () { return input }
}
draw(true)
</script></body></html>"""


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_port(port: int, timeout: float = 40.0) -> None:
    end = time.time() + timeout
    while time.time() < end:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                return
        except OSError:
            time.sleep(0.2)
    raise RuntimeError(f"nothing listening on 127.0.0.1:{port}")


class Harness:
    def __init__(self, root: Path):
        self.root = root
        self.lock = threading.Lock()
        self.ttyd_loads = 0
        self.posts: list[str] = []

    def cc(self, method: str, path: str, body: bytes | None):
        p = path.split("?", 1)[0]
        if method == "POST" and p not in ("/cc/client-error", "/cc/view", "/cc/press"):
            with self.lock:
                self.posts.append(p)
        if p == "/cc/health":
            return 200, {"ok": True, "auth": {"loggedIn": True, "email": None}, "codex": {"installed": False, "signedIn": False},
                         "local": {"configured": False}, "runs": [], "cards_waiting": 0, "session": None, "box": True, "posture": "cards"}
        if p == "/cc/threads":
            return 200, {"threads": [{"brain": THREAD, "claude": None, "title": "CC: the door showcase", "started": "2026-12-22T00:50:00Z",
                                      "last": "2026-12-22T01:00:00Z"}], "archived_count": 0}
        if p == "/cc/permits":
            return 200, {"pending": [], "auto": []}
        if p == "/cc/surfaces":
            return 200, {"surfaces": []}
        return 200, {}

    def start(self):
        self.next_port = free_port()
        app = self.root / "console"
        shutil.copytree(BUILD / ".next" / "standalone", app, symlinks=True)
        shutil.copytree(BUILD / ".next" / "static", app / ".next" / "static")
        if (BUILD / "public").is_dir():
            shutil.copytree(BUILD / "public", app / "public")
        self.node = subprocess.Popen(["node", "server.js"], cwd=str(app), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                     env=dict(os.environ, PORT=str(self.next_port), HOSTNAME="127.0.0.1", NEXT_TELEMETRY_DISABLED="1"))
        wait_port(self.next_port)
        nport, h = self.next_port, self

        class Front(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def _send(self, code: int, data: bytes, ctype: str = "application/json", headers=None):
                self.send_response(code)
                for k, v in (headers or {}).items():
                    if k.lower() not in ("transfer-encoding", "connection", "content-length"):
                        self.send_header(k, v)
                if not headers:
                    self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(data)

            def _go(self):
                path = self.path
                n = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(n) if n else None
                if path == "/claude/" or path.startswith("/claude/?"):
                    if self.command == "GET":
                        with h.lock:
                            h.ttyd_loads += 1
                    return self._send(200, TTYD.encode(), "text/html; charset=utf-8")
                if path.startswith("/api/"):
                    p = path.split("?", 1)[0]
                    for pre in ("/api/bf", "/api"):
                        if p.startswith(pre + "/"):
                            p = p[len(pre):]
                            break
                    if p.startswith("/sessions/") and p.endswith("/messages"):
                        msgs = [{"role": "user", "content": "(demo) make the door showcase script"},
                                {"role": "assistant", "content": ANSWER, "created_at": "2026-12-22T01:00:00Z"}]
                        return self._send(200, json.dumps({"messages": msgs}).encode())
                    return self._send(200, json.dumps({"apps": [], "ccHome": True} if p == "/apps/list" else {}).encode())
                if path == "/cc" or path.startswith("/cc/"):
                    code, d = h.cc(self.command, path, body)
                    return self._send(code, json.dumps(d).encode())
                hdr = {k: v for k, v in self.headers.items() if k.lower() not in ("host", "content-length", "connection")}
                req = urllib.request.Request(f"http://127.0.0.1:{nport}{path}", data=body, method=self.command, headers=hdr)
                try:
                    r = urllib.request.urlopen(req, timeout=60)
                    code, rh, data = r.status, r.headers, r.read()
                except urllib.error.HTTPError as e:
                    code, rh, data = e.code, e.headers, e.read()
                self._send(code, data, headers=dict(rh.items()))

            do_GET = do_POST = do_HEAD = _go

        self.front = ThreadingHTTPServer(("127.0.0.1", 0), Front)
        threading.Thread(target=self.front.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.front.server_address[1]}"
        return self

    def stop(self):
        try:
            self.front.shutdown()
        except Exception:
            pass
        try:
            self.node.terminate(); self.node.wait(10)
        except Exception:
            pass


@pytest.fixture(scope="module")
def harness():
    pytest.importorskip("playwright.sync_api", reason="python playwright not installed (browser tests)")
    if not SERVER_JS.exists():
        pytest.skip(f"no console build at {BUILD} (set NOUS_CONSOLE_BUILD after npm run build)")
    root = Path(tempfile.mkdtemp(prefix="term-pane-"))
    h = Harness(root).start()
    yield h
    h.stop()
    shutil.rmtree(root, ignore_errors=True)


def launch(p):
    if CHROME_LIBS.is_dir():
        env = dict(os.environ, LD_LIBRARY_PATH=f"{CHROME_LIBS}:{os.environ.get('LD_LIBRARY_PATH', '')}".rstrip(":"))
        return p.chromium.launch(env=env)
    return p.chromium.launch()


def _shot(page, name):
    if SHOTS:
        Path(SHOTS).mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(Path(SHOTS) / name))


def _ttyd(page):
    top = page.page if hasattr(page, "page") else page
    for f in top.frames:
        if f.url.split("?", 1)[0].endswith("/claude/"):
            return f
    return None


def _wait(page, fn, what, timeout=20.0):
    end = time.time() + timeout
    while time.time() < end:
        v = fn()
        if v:
            return v
        page.wait_for_timeout(120)
    raise AssertionError("waited for " + what)


def _open(p, h, path, width, height):
    b = launch(p)
    ctx = b.new_context(viewport={"width": width, "height": height}, has_touch=width < 600, is_mobile=width < 600)
    ctx.grant_permissions(["clipboard-read", "clipboard-write"])
    page = ctx.new_page()
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(h.url + path)
    page.locator("pre", has_text=CMD).first.wait_for(timeout=25000)
    return b, page, errors


def _flow(h, page, errors, tag, where, top=None):
    top = top or page
    dock = page.locator("[data-term-dock]")
    run = page.locator("pre", has_text=CMD).locator("xpath=..").locator("[data-term-run]")
    # the bash block has "run in terminal" beside copy; the json block has copy only; the inline command the small press
    assert run.count() == 1 and run.inner_text().lower() == "run in terminal"
    assert page.locator("pre", has_text='"room"').locator("xpath=..").locator("[data-term-run]").count() == 0
    assert page.locator("code", has_text="systemctl status caddy").locator("xpath=following-sibling::a[@data-term-run]").count() == 1
    loads0 = h.ttyd_loads

    # 1. run in terminal from a closed terminal: the dock opens and the words sit on the input line, no Enter
    run.click()
    _wait(page, lambda: dock.count() == 1 and dock.get_attribute("data-term-dock") == where, "the dock " + where)
    _wait(page, lambda: _ttyd(page) and _ttyd(page).evaluate("window.term && window.term.__input()") == CMD, "the typed command")
    assert "\n" not in _ttyd(page).evaluate("window.term.__input()")
    assert h.ttyd_loads == loads0 + 1
    born = _ttyd(page).evaluate("window.__born")
    conv = page.locator(".cc-conv").bounding_box()
    d = dock.bounding_box()
    assert conv and conv["height"] > 120, "the chat stays visible"
    if where == "below":
        assert d["y"] >= conv["y"] + conv["height"] - 2, "the terminal sits under the chat, not over it"
    else:
        assert d["x"] >= conv["x"] + conv["width"] - 2, "the terminal sits beside the chat"
    _shot(top, f"{tag}_1_open_typed.png")

    # 2. scroll the shell up, select a line, copy it with the press
    f = _ttyd(page)
    f.evaluate("document.getElementById('s').scrollTop = 600")
    scroll = f.evaluate("document.getElementById('s').scrollTop")
    f.evaluate("window.term.__select('(mock ttyd) line 42 of the scrollback: ok')")
    page.locator("[data-term='copy']").click()
    _wait(page, lambda: "copied" in page.locator("[data-term-note]").inner_text(), "copied note")
    assert top.evaluate("navigator.clipboard.readText()") == "(mock ttyd) line 42 of the scrollback: ok"

    # 3. hide: the bar under the tools row, the same shell window kept (no load), scroll kept
    page.locator("[data-term='hide']").click()
    bar = page.locator("[data-term-bar]")
    _wait(page, lambda: bar.count() == 1, "the bar")
    assert dock.get_attribute("data-term-dock") == "hidden"
    assert "terminal · running" in bar.inner_text()
    _shot(top, f"{tag}_2_hidden_bar.png")
    assert _ttyd(page).evaluate("window.__born") == born and h.ttyd_loads == loads0 + 1

    # 4. back with one press: same window, same scrollback position
    bar.locator("a").first.click()
    _wait(page, lambda: dock.get_attribute("data-term-dock") == where, "back " + where)
    f = _ttyd(page)
    assert f.evaluate("window.__born") == born and h.ttyd_loads == loads0 + 1
    assert abs(f.evaluate("document.getElementById('s').scrollTop") - scroll) <= 1
    assert f.evaluate("window.term.__input()") == CMD
    _shot(top, f"{tag}_3_reopened_scrollback.png")

    # 5. hidden again, "run in terminal" on the inline command unfolds it and types after what was there
    page.locator("[data-term='hide']").click()
    _wait(page, lambda: bar.count() == 1, "the bar again")
    page.locator("code", has_text="systemctl status caddy").locator("xpath=following-sibling::a[@data-term-run]").click()
    _wait(page, lambda: dock.get_attribute("data-term-dock") == where, "unfolded by the press")
    _wait(page, lambda: _ttyd(page).evaluate("window.term.__input()") == CMD + "systemctl status caddy", "the second command")
    assert _ttyd(page).evaluate("window.__born") == born
    _shot(top, f"{tag}_4_run_in_terminal.png")

    # 6. the real close is behind "...": it ends this window's frame (the box keeps the tmux session)
    page.locator("[data-term='more']").click()
    page.locator("[data-term='close']").click()
    _wait(page, lambda: dock.count() == 0 and bar.count() == 0, "closed")
    sent = [x for x in h.posts if x in ("/cc/chat", "/cc/say", "/cc/steer") or x.endswith("/say")]
    assert not sent, sent                         # a press types into the shell; nothing goes to the reasoner
    assert not errors, errors


def test_side_by_side_slot_lower_half_hide_return_and_run(harness):
    """His case: /panes at 1440, slot 1 holds the thread; the terminal takes slot 1's lower half, the chat stays above."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = launch(p)
        ctx = b.new_context(viewport={"width": 1440, "height": 900})
        ctx.grant_permissions(["clipboard-read", "clipboard-write"])
        page = ctx.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        try:
            page.goto(harness.url + f"/panes?from={THREAD}")
            slot = _wait(page, lambda: next((f for f in page.frames if "pane=" in f.url and f.locator("pre", has_text=CMD).count()), None),
                         "slot 1 with the thread", 30)
            # in a slot the tools row carries the terminal chip
            chip = slot.locator("a:not([data-term-run])", has_text=re.compile(r"^terminal$"))
            _wait(page, lambda: chip.count() == 1, "terminal chip")
            _flow(harness, slot, errors, "slot1440", "below", top=page)
            # the divider: drag it up, the terminal grows; the share is kept
            chip.first.click()
            dock = slot.locator("[data-term-dock]")
            _wait(page, lambda: dock.count() == 1 and dock.get_attribute("data-term-dock") == "below", "reopened")
            bb = dock.bounding_box()            # main-viewport coordinates, frame offset included
            h0, y, x = bb["height"], bb["y"], bb["x"] + 120
            page.mouse.move(x, y)
            page.mouse.down(); page.mouse.move(x, y - 150, steps=6); page.mouse.up()
            _wait(page, lambda: dock.bounding_box()["height"] > h0 + 100, "dragged taller")
            assert float(slot.evaluate("localStorage.getItem('cc.termFrac')")) > 0.6
            slot.evaluate("localStorage.removeItem('cc.termFrac')")
        finally:
            b.close()


def test_console_1440_beside(harness):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b, page, errors = _open(p, harness, f"/cc?thread={THREAD}", 1440, 900)
        try:
            _flow(harness, page, errors, "main1440", "beside")
        finally:
            b.close()


def test_phone_390_below(harness):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b, page, errors = _open(p, harness, f"/cc?thread={THREAD}", 390, 844)
        try:
            _flow(harness, page, errors, "phone390", "below")
        finally:
            b.close()
