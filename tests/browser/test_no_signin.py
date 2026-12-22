"""tests/browser/test_no_signin.py: a desk page never raises the browser's sign-in box (NO-SIGNIN-1, 2026-12-22).

hbar 2026-12-22 01:18: "really annoying to be having sign in when i am mid working already just because of a
page." The Files pane showed out/2026-12-22/sites/index.html (47 <img src="shots/*.png">) in its sandboxed
frame; the frame's requests are cross-site from an opaque origin and carry no login, so the basic-auth front
answered 401 + WWW-Authenticate and the browser put its own box over the console.

The stack, on this machine:

    Chromium (Playwright) -> caddy (basicauth + the quiet block below) -> a small /cc upstream that serves
                             /cc/files/raw/<path> with the real cc_extras.Files.serve (sandbox header and all)

A headless browser shows no box, so the box is counted the way the browser decides to raise it: any
response carrying WWW-Authenticate to a request the browser did not attach a login to. The page and the
console frame get the login (as Chrome sends it from its cache); requests from the sandboxed frame do not
(what Chrome does, and the cause). Checks:
  - before (old door: nothing inlined; old front: no quiet block): challenges counted (the test sees the bug),
  - after: zero challenges; every image decoded, the stylesheet applied, the script ran,
  - only the front fixed (door not inlining): still zero challenges (the box is gone even for what the door
    cannot inline: run-time fetches), the pane shows broken images, not a box,
  - a stranger: the page and its files answer 401 and no bytes of them; a forged Sec-Fetch header changes
    nothing (it only drops the challenge, never the login).

The quiet block (docs/CC.md "No sign-in box", scripts/add-member.sh step 9):
    @quiet { not header Authorization *; header Sec-Fetch-Site *; not header Sec-Fetch-Site same-origin;
             not header Sec-Fetch-Dest document }  ->  respond 401, no WWW-Authenticate

Run: /home/hands/.local/venvs/nous-browser/bin/python -m pytest tests/browser/test_no_signin.py -q -p no:cacheprovider
     NOSIGNIN_PAGE=<a real desk page> NOSIGNIN_SHOT=<png> renders that page through the stack (after) and saves it.
"""
from __future__ import annotations

import base64
import importlib.util
import os
import shutil
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

import pytest

sync_api = pytest.importorskip("playwright.sync_api", reason="python playwright not installed (browser tests)")

from tests.browser.test_console_login import launch, free_port, wait_port   # noqa: E402

REPO = Path(__file__).resolve().parents[2]
CADDY = shutil.which("caddy")
pytestmark = pytest.mark.skipif(not CADDY, reason="caddy not on PATH")

spec = importlib.util.spec_from_file_location("cc_extras_nosignin", REPO / "scripts" / "cc" / "cc_extras.py")
X = importlib.util.module_from_spec(spec); sys.modules["cc_extras_nosignin"] = X; spec.loader.exec_module(X)

USER, PASSWORD = "probe", "nosignin-local-only-not-a-password"
OPERATOR = "nosignin-fake-operator-token"
AUTH = "Basic " + base64.b64encode(f"{USER}:{PASSWORD}".encode()).decode()
VIEW_SANDBOX = "allow-scripts allow-popups allow-downloads"   # ui/pages/files.js
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")

QUIET = """
    @quiet {
        not header Authorization *
        header Sec-Fetch-Site *
        not header Sec-Fetch-Site same-origin
        not header Sec-Fetch-Dest document
    }
    handle @quiet {
        header Content-Type "text/html; charset=utf-8"
        header Cache-Control no-store
        respond "<!doctype html><meta charset=utf-8><p style='font:14px system-ui;color:#555;padding:16px'>Not signed in here. Reload the console tab to sign in again.</p>" 401
    }
"""


def caddyfile(port: int, cc_port: int, ui_dir: Path, hashed: str, quiet: bool) -> str:
    return f"""{{
    admin off
    auto_https off
    storage file_system {ui_dir}/caddy-data
}}
http://127.0.0.1:{port} {{
{QUIET if quiet else ""}
    handle {{
        basicauth {{
            {USER} {hashed}
        }}
        @cc path /cc /cc/*
        handle @cc {{
            reverse_proxy 127.0.0.1:{cc_port} {{
                header_up X-CC-Operator {OPERATOR}
            }}
        }}
        root * {ui_dir}
        file_server
    }}
}}
"""


class Stack:
    def __init__(self, tmp: Path, roots: dict, quiet: bool, inline: bool):
        self.tmp, self.quiet, self.inline = tmp, quiet, inline
        self.files = X.Files(roots)
        self.port, self.cc_port = free_port(), free_port()
        self.ui = tmp / "ui"; self.ui.mkdir(exist_ok=True)

    def console(self, page: Path) -> str:
        """The console's Files pane, reduced: a frame with the pane's sandbox on the raw door."""
        src = "/cc/files/raw" + "/".join(__import__("urllib.parse").parse.quote(s) for s in str(page).split("/"))
        (self.ui / "index.html").write_text(
            f"<!doctype html><title>console</title><iframe id=pane sandbox='{VIEW_SANDBOX}' src='{src}' "
            "style='width:1200px;height:760px;border:0'></iframe>")
        return f"{self.url}/"

    def start(self):
        files, inline = self.files, self.inline

        class CC(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                if self.headers.get("X-CC-Operator") != OPERATOR:
                    self.send_response(401); self.end_headers(); return
                path = self.path.split("?", 1)[0]
                if not path.startswith("/cc/files/raw/"):
                    self.send_response(404); self.end_headers(); return
                old = X.INLINE_PAGE_MAX
                if not inline:
                    X.INLINE_PAGE_MAX = -1
                try:
                    files.serve(self, "/" + unquote(path[len("/cc/files/raw/"):]))
                finally:
                    X.INLINE_PAGE_MAX = old

        self.srv = ThreadingHTTPServer(("127.0.0.1", self.cc_port), CC)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        hashed = subprocess.run([CADDY, "hash-password", "--plaintext", PASSWORD], capture_output=True, text=True,
                                check=True).stdout.strip()
        cf = self.tmp / "Caddyfile"
        cf.write_text(caddyfile(self.port, self.cc_port, self.ui, hashed, self.quiet))
        env = dict(os.environ, HOME=str(self.tmp), XDG_DATA_HOME=str(self.tmp), XDG_CONFIG_HOME=str(self.tmp))
        self.proc = subprocess.Popen([CADDY, "run", "--config", str(cf), "--adapter", "caddyfile"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, env=env)
        wait_port(self.port)
        self.url = f"http://127.0.0.1:{self.port}"
        return self

    def stop(self):
        self.proc.terminate(); self.proc.wait(10); self.srv.shutdown()


def desk(tmp: Path) -> tuple[dict, Path]:
    site = tmp / "out" / "2026-12-22" / "sites"; (site / "shots").mkdir(parents=True)
    for i in range(6):
        (site / "shots" / f"s{i}.png").write_bytes(PNG)
    (site / "style.css").write_text("h1 { color: rgb(1, 2, 3) }")
    (site / "app.js").write_text("document.body.dataset.ran = 'yes'")
    page = site / "index.html"
    # the script sits in <head> with defer: it only finds document.body if defer still holds once inlined
    page.write_text("<!doctype html><head><link rel=stylesheet href=style.css><script defer src=app.js></script>"
                    "</head><body><h1>Every hbar site</h1>"
                    + "".join(f"<img src='shots/s{i}.png' width=40 height=40>" for i in range(6)) + "</body>")
    return {"out": str(tmp / "out")}, page


def visit(stack: Stack, page: Path, shot: Path | None = None) -> dict:
    """Open the console with the page in the pane, the way a signed-in Chrome does. Returns what happened."""
    challenges, served = [], []
    with sync_api.sync_playwright() as p:
        browser = launch(p)
        ctx = browser.new_context(viewport={"width": 1240, "height": 800})
        pg = ctx.new_page()

        def route(r):
            # the signed-in browser: its login goes with the console's own requests (the page, the pane's
            # navigation); the sandboxed frame's own sub-requests go without it (the cause)
            req = r.request
            own = req.frame == pg.main_frame or req.is_navigation_request()
            h = dict(req.headers)
            if own:
                h["authorization"] = AUTH
            r.continue_(headers=h)

        pg.route("**/*", route)
        pg.on("response", lambda resp: (challenges.append(resp.url) if resp.headers.get("www-authenticate") else None,
                                        served.append((resp.status, resp.url))))
        pg.goto(stack.console(page), wait_until="load")
        frame = pg.frame_locator("#pane")
        frame.locator("h1").wait_for(timeout=15000)
        pg.wait_for_timeout(800)
        fr = [f for f in pg.frames if f != pg.main_frame][0]
        out = fr.evaluate("""() => ({
            imgs: [...document.images].length,
            decoded: [...document.images].filter(i => i.complete && i.naturalWidth > 0).length,
            color: getComputedStyle(document.querySelector('h1')).color,
            ran: document.body.dataset.ran || null })""")
        if shot:
            pg.screenshot(path=str(shot))
        browser.close()
    out["challenges"] = challenges
    out["served"] = served
    return out


@pytest.fixture
def run(tmp_path):
    stacks = []

    def go(quiet: bool, inline: bool, roots=None):
        s = Stack(tmp_path, roots or {}, quiet, inline).start()
        stacks.append(s)
        return s
    yield go
    for s in stacks:
        s.stop()


def test_before_the_page_raises_the_box(run, tmp_path):
    roots, page = desk(tmp_path)
    r = visit(run(quiet=False, inline=False, roots=roots), page)
    assert len(r["challenges"]) >= 8, r          # 6 images, the css, the js: each one a box
    assert r["decoded"] == 0 and r["ran"] is None


def test_after_the_page_renders_whole_with_no_box(run, tmp_path):
    roots, page = desk(tmp_path)
    shot = Path(os.environ.get("NOSIGNIN_SHOT_DIR") or tmp_path) / "after-probe.png"
    r = visit(run(quiet=True, inline=True, roots=roots), page, shot)
    assert r["challenges"] == [], r["challenges"]
    assert r["imgs"] == 6 and r["decoded"] == 6, r
    assert r["color"] == "rgb(1, 2, 3)" and r["ran"] == "yes", r


def test_front_alone_drops_the_box_for_what_the_door_cannot_inline(run, tmp_path):
    roots, page = desk(tmp_path)
    r = visit(run(quiet=True, inline=False, roots=roots), page)
    assert r["challenges"] == [], r["challenges"]
    assert r["decoded"] == 0                       # broken images in the pane, never the box
    assert all(st == 401 for st, u in r["served"] if "/shots/" in u)


def test_stranger_gets_nothing(run, tmp_path):
    import urllib.request, urllib.error
    roots, page = desk(tmp_path)
    s = run(quiet=True, inline=True, roots=roots)
    s.console(page)
    raw = s.url + "/cc/files/raw" + str(page)
    asset = s.url + "/cc/files/raw" + str(page.parent / "shots" / "s0.png")
    cases = [
        (raw, {"Sec-Fetch-Site": "none", "Sec-Fetch-Dest": "document", "Sec-Fetch-Mode": "navigate"}, True),
        (raw, {}, True),                                                                    # curl: the login
        (asset, {"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Dest": "image"}, False),        # quiet
        (raw, {"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Dest": "iframe"}, False),          # quiet
        (s.url + "/", {}, True),
    ]
    for url, hdrs, challenged in cases:
        req = urllib.request.Request(url, headers=hdrs)
        try:
            urllib.request.urlopen(req, timeout=10)
            raise AssertionError(f"stranger got through: {url} {hdrs}")
        except urllib.error.HTTPError as e:
            body = e.read()
            assert e.code == 401, (url, hdrs, e.code)
            assert bool(e.headers.get("WWW-Authenticate")) == challenged, (url, hdrs)
            assert b"Every hbar site" not in body and PNG not in body, (url, hdrs)
    # a wrong password is refused at the front, quiet or not
    bad = "Basic " + base64.b64encode(f"{USER}:wrong".encode()).decode()
    for hdrs in ({"Authorization": bad}, {"Authorization": bad, "Sec-Fetch-Site": "cross-site", "Sec-Fetch-Dest": "image"}):
        try:
            urllib.request.urlopen(urllib.request.Request(asset, headers=hdrs), timeout=10)
            raise AssertionError("wrong password got through")
        except urllib.error.HTTPError as e:
            assert e.code == 401


@pytest.mark.skipif(not os.environ.get("NOSIGNIN_PAGE"), reason="NOSIGNIN_PAGE not set (real page render)")
def test_real_page(run, tmp_path):
    page = Path(os.environ["NOSIGNIN_PAGE"]).resolve()
    shot = Path(os.environ.get("NOSIGNIN_SHOT") or tmp_path / "real.png")
    r = visit(run(quiet=True, inline=True, roots={"out": os.environ.get("NOSIGNIN_OUT") or str(page.parent.parent.parent)}), page, shot)
    print("real page:", {k: v for k, v in r.items() if k != "served"})
    assert r["challenges"] == [] and r["decoded"] == r["imgs"], r
