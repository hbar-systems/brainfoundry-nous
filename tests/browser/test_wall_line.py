"""tests/browser/test_wall_line.py: a cut line of the wall unfolds (WALL-LINE-1, 2026-11-29).

hbar, on the science body's line cut after two lines: "it would be nice to click on this and see the next full
description".

    Chromium (Playwright) -> a front (test_panes_health.Harness): /cc/* answered by a small fake bridge that logs every
    request; the rest to the built console (next standalone).

Checks, on /wall in the orbit at 1440: the science now-line (long, with the open row it quotes) is measured cut and
pressable, the film now-line (short) is not and has no press; with a draft in science's box, a press unfolds the whole
row (its text, "next 1128-402d6b", the system, its age, the ask link) without moving the box or touching the draft;
Esc folds it and leaves the page as it was (no card entered); a second press folds; "talk" puts the id after the draft,
focused, sent nowhere. In the grid look a cut live line unfolds on the first press and still reads the answer from the
unfolded view. On a phone (390) the same press unfolds in the line's place. Nothing sent, no page error.
With WALL_LINE_SHOTS=<dir> it saves rest, unfolded and phone pictures there.

Skips without python playwright or a console build (NOUS_CONSOLE_BUILD=<ui dir after npm ci && npm run build>).

Run:  NOUS_CONSOLE_BUILD=<ui> /home/hands/.local/venvs/nous-browser/bin/python -m pytest tests/browser/test_wall_line.py -q
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import time
from pathlib import Path

import pytest

import importlib.util as _ilu

_spec = _ilu.spec_from_file_location("wall_line_panes_health", Path(__file__).with_name("test_panes_health.py"))
_ph = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(_ph)
BUILD, SERVER_JS, Harness, launch = _ph.BUILD, _ph.SERVER_JS, _ph.Harness, _ph.launch

SHOTS = os.environ.get("WALL_LINE_SHOTS")
T = {s: f"{i:08x}-0000-4000-8000-0000000000{i:02d}" for i, s in enumerate(["world", "hbar.science", "sys.film", "sys.music"], 1)}
WHAT = ("task 19b8e23149a9: do: start paper trading 12-08 unasked (no money); the real-money step comes back as its own "
        "ask later")
NOW = {"hbar.science": "Next: task 19b8e23149a9: do: start paper trading 12-08 unasked (no money); 30 open (tasks, next rows and court, each once).",
       "sys.film": "The trailer is cut.",
       "sys.music": "The set is open at 124 BPM."}
ASK = "/talk?ask=hbar.science%3A%20continue%20next%201128-402d6b"
LIVE = ("reading the defense deck, slide six to ten, the figures for the regularization chapter and the committee's notes "
        "from last week, then the abstract")


def tile(sid):
    t = {"id": sid, "kind": "work", "thread": T.get(sid), "said": None, "counts": {"running": 0}, "detail": {},
         "jobs": [], "summary": {"text": NOW[sid], "from": "card"} if sid in NOW else None, "tree_n": 0, "domain": "", "open": None,
         "prompts": [], "latest": None, "now_item": None}
    if sid == "hbar.science":
        t["now_item"] = {"kind": "next", "id": "1128-402d6b", "state": "taken", "when": "2026-11-28T15:38:40Z", "due": False,
                         "what": WHAT, "link": "/cc/files/raw/next.tsv", "ask": ASK, "system": "hbar.science"}
    if sid == "sys.music":
        t["said"] = {"text": LIVE, "live": True, "waiting": False, "at": None}
    return t


class LineHarness(Harness):
    def __init__(self, root):
        super().__init__(root)
        self.log: list[tuple[str, str]] = []
        self.wall = {"look": "orbit", "set": ["hbar.science", "sys.film"], "pinned": [], "tz": "Europe/Bratislava"}

    def cc(self, method, path, body):
        with self.lock:
            self.log.append((method, path))
        p = path.partition("?")[0]
        if p == "/cc/systems":
            return 200, {"tiles": [tile(s) for s in T], "running": 0, "built": "x", "waits": {"today": [], "tasks_today": 0}}
        if p == "/cc/surfaces":
            return 200, {"surfaces": [], "skipped": []}
        if p == "/cc/wall":
            if method == "POST":
                return 200, {"ok": True, **self.wall}
            return 200, {**self.wall, "seed": False, "max": 16, "faint": [], "fresh": None, "home": False}
        if p == "/cc/health":
            return 200, self.health()
        return super().cc(method, path, body)

    def posts(self):
        with self.lock:
            # the doors that send or make a thread; the console shell's own counters (/cc/presses, /cc/sides/seen) are not sends
            return [(m, p) for m, p in self.log if m == "POST" and ("/say" in p or p.startswith(("/cc/chat", "/cc/systems/thread", "/cc/stt", "/cc/ask")))]


@pytest.fixture(scope="module")
def harness():
    pytest.importorskip("playwright.sync_api", reason="python playwright not installed (browser tests)")
    if not SERVER_JS.exists():
        pytest.skip(f"no console build at {BUILD} (set NOUS_CONSOLE_BUILD after npm run build)")
    root = Path(tempfile.mkdtemp(prefix="wall-line-"))
    h = LineHarness(root).start()
    yield h
    h.stop()
    shutil.rmtree(root, ignore_errors=True)


SCI = ".wo-b[aria-label='hbar.science']"
FILM = ".wo-b[aria-label='sys.film']"


def shot(page, name):
    if SHOTS:
        Path(SHOTS).mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(Path(SHOTS) / name))


def test_cut_line_unfolds_in_place(harness):
    from playwright.sync_api import sync_playwright
    h, errors = harness, []
    with sync_playwright() as p:
        b = launch(p)
        page = b.new_page(viewport={"width": 1440, "height": 900})
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(h.url + "/wall", wait_until="domcontentloaded")
        page.wait_for_selector(SCI + " [data-now-for='hbar.science']", timeout=20000)
        page.wait_for_selector(SCI + " .wu[data-unfold='cut']", timeout=3000)
        # measured: the long line is cut and a press, the short one is whole and has no press
        assert page.get_attribute(FILM + " .wu", "data-unfold") == "whole"
        assert page.get_attribute(FILM + " .wo-now", "role") is None
        assert page.get_attribute(SCI + " .wo-now", "role") == "button"
        assert page.get_attribute(SCI + " .wo-now", "aria-expanded") == "false"
        shot(page, "1-rest-1440.png")
        # a draft in the box; the press unfolds the whole row and the box neither moves nor loses the draft
        page.fill(SCI + " .wo-in", "half a thought")
        box0 = page.locator(SCI + " .wo-box").bounding_box()
        page.click(SCI + " .wo-now")
        page.wait_for_selector(SCI + " [data-unfolded]", timeout=2000)
        full = page.inner_text(SCI + " [data-unfolded] .wu-tx")
        meta = page.inner_text(SCI + " [data-unfolded] .wu-meta")
        assert full == WHAT
        assert meta.startswith("next 1128-402d6b · science · placed ")
        assert page.get_attribute(SCI + " [data-unfold-link]", "href") == ASK
        assert page.inner_text(SCI + " [data-unfold-link]") == "its ask in talk"
        assert page.locator(SCI + " .wo-box").bounding_box() == box0
        assert page.input_value(SCI + " .wo-in") == "half a thought"
        page.wait_for_timeout(250)
        shot(page, "2-unfolded-1440.png")
        # Esc folds it first: no card entered, nothing else closed
        page.keyboard.press("Escape")
        page.wait_for_selector(SCI + " [data-unfolded]", state="detached", timeout=2000)
        assert page.locator(".we-veil").count() == 0
        # a second press folds
        page.click(SCI + " .wo-now")
        page.wait_for_selector(SCI + " [data-unfolded]", timeout=2000)
        page.click(SCI + " [data-unfolded] .wu-tx")      # the same spot: the unfolded text lies where the line was
        page.wait_for_selector(SCI + " [data-unfolded]", state="detached", timeout=2000)
        # talk: the id after his draft, focused, sent nowhere
        page.click(SCI + " .wo-now")
        page.click(SCI + " [data-unfold-talk]")
        page.wait_for_selector(SCI + " [data-unfolded]", state="detached", timeout=2000)
        # the id reaches the box a render later (setFills, then the box's effect): wait, do not read once (red on the worker)
        want = "half a thought next 1128-402d6b: "
        deadline = time.time() + 3
        while time.time() < deadline and page.input_value(SCI + " .wo-in") != want:
            page.wait_for_timeout(50)
        assert page.input_value(SCI + " .wo-in") == want
        assert page.evaluate("document.activeElement && document.activeElement.classList.contains('wo-in')")
        # the grid: a cut live line unfolds on the first press; the unfolded view still reads the answer
        page.goto(h.url + "/wall?look=grid", wait_until="domcontentloaded")
        mus = ".wl-c[aria-label='sys.music']"
        page.wait_for_selector(mus + " .wu[data-unfold='cut']", timeout=20000)
        page.click(mus + " .wl-ln")
        page.wait_for_selector(mus + " [data-unfolded]", timeout=2000)
        assert page.inner_text(mus + " [data-unfolded] .wu-tx") == LIVE
        assert page.locator("[data-wallread]").count() == 0
        shot(page, "3-grid-unfolded-1440.png")
        page.click(mus + " [data-unfolded] button:has-text('read the answer')")
        page.wait_for_selector("[data-wallread='sys.music']", timeout=3000)
        page.close()
        # phone: the same press, in the line's place
        page = b.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(h.url + "/wall?look=orbit", wait_until="domcontentloaded")
        page.wait_for_selector(SCI + " .wu[data-unfold='cut']", timeout=20000)
        shot(page, "4-rest-phone.png")
        y0 = page.locator(SCI + " .wo-box").bounding_box()["y"]
        page.click(SCI + " .wo-now")
        page.wait_for_selector(SCI + " [data-unfolded]", timeout=2000)
        assert page.inner_text(SCI + " [data-unfolded] .wu-tx") == WHAT
        assert not page.locator(SCI + " .wo-now").is_visible()
        assert page.locator(SCI + " .wo-box").bounding_box()["y"] >= y0
        page.wait_for_timeout(250)
        shot(page, "5-unfolded-phone.png")
        page.keyboard.press("Escape")
        page.wait_for_selector(SCI + " [data-unfolded]", state="detached", timeout=2000)
        b.close()
    time.sleep(0.2)
    assert h.posts() == [], h.posts()
    assert not errors, errors
