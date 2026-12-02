"""tests/browser/test_column_opening.py: a /systems column is never bare wallpaper (COLUMN-1, 2026-12-02).

hbar 2026-12-01: on /systems page 2 the hbar.science column showed only his wallpaper, its box on "opening; type now,
it sends when your brain answers". Cause: a pane read its thread only after /cc/health answered; that call had no time
limit, and a failed read of the thread was swallowed.

    Chromium (Playwright) -> the PANES-FOCUS-1 harness (demo data, nothing sent), a wallpaper set, sixteen columns on
    four pages.

Checks: with /cc/health and /cc/cards hanging, every column on pages 1 to 4 shows its own thread's last turn; a column
whose record fails says so in one line and shows the turns when the next try succeeds; a column whose record is slow
says it is reading. No page error. COLUMN_SHOTS=<dir> saves pictures.

Run:  NOUS_CONSOLE_BUILD=<ui> /home/hands/.local/venvs/nous-browser/bin/python -m pytest tests/browser/test_column_opening.py -q
"""
from __future__ import annotations

import importlib.util
import os
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location("column_harness", Path(__file__).resolve().parent / "test_panes_focus.py")
pf = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = pf
_spec.loader.exec_module(pf)

SYSTEMS = [f"demo.s{i:02d}" for i in range(1, 16)]   # with the central chat: sixteen columns, four pages
pf.SYSTEMS[:] = SYSTEMS
pf.THREADS.clear()
pf.THREADS.update({s: f"{i:08x}-0000-4000-8000-0000000000{i:02d}" for i, s in enumerate(["world"] + SYSTEMS, 11)})
pf.BY_T.clear()
pf.BY_T.update({v: k for k, v in pf.THREADS.items()})
WALL = ("try { localStorage.setItem('bf-wall', 'data:image/svg+xml;utf8,' + encodeURIComponent('<svg xmlns=\"http://www.w3.org/2000/svg\""
        " width=\"40\" height=\"20\"><rect width=\"40\" height=\"20\" fill=\"#9ab\"/><rect width=\"38\" height=\"18\" fill=\"#abc\"/></svg>')) } catch (e) {}")
_messages = pf.messages


class Harness(pf.Harness):
    stuck = threading.Event()   # set: health and cards answer; cleared: they hang

    def cc(self, method, path, body):
        if path.split("?", 1)[0] in ("/cc/health", "/cc/cards"):
            self.stuck.wait(60)
        return super().cc(method, path, body)


@pytest.fixture(scope="module")
def harness():
    pytest.importorskip("playwright.sync_api", reason="python playwright not installed (browser tests)")
    if not pf.SERVER_JS.exists():
        pytest.skip(f"no console build at {pf.BUILD} (set NOUS_CONSOLE_BUILD after npm run build)")
    root = Path(tempfile.mkdtemp(prefix="column-"))
    h = Harness(root).start()
    yield h
    h.stuck.set()
    h.stop()
    shutil.rmtree(root, ignore_errors=True)


def texts(page):
    return {n: (f.locator(".cc-conv").inner_text() if f.query_selector(".cc-conv") else "") for n, f in pf.panes(page).items()}


def until(page, ok, secs):
    end = time.time() + secs
    while time.time() < end:
        if ok():
            return True
        page.wait_for_timeout(250)
    return False


def shot(page, name):
    if os.environ.get("COLUMN_SHOTS"):
        page.screenshot(path=str(Path(os.environ["COLUMN_SHOTS"]) / name))


def test_every_column_on_four_pages_shows_its_thread_while_the_check_hangs(harness):
    from playwright.sync_api import sync_playwright
    h, errors = harness, []
    h.stuck.clear()
    with sync_playwright() as p:
        b = pf.launch(p)
        try:
            page = b.new_page(viewport={"width": 1440, "height": 900})
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.add_init_script(WALL)
            page.goto(h.url + "/systems?open=" + ",".join(SYSTEMS), wait_until="domcontentloaded")

            def bare():
                t = texts(page)
                return [s for s in ["world"] + SYSTEMS if f"(demo) {s}: where are we on part 9" not in t.get("sys-" + s, "")]
            assert until(page, lambda: not bare(), 60), f"columns without their last turns: {bare()}"
            assert page.locator("nav.sy-pg .sy-pgb").count() == 4
            for i in range(4):
                page.locator("nav.sy-pg .sy-pgb").nth(i).click()
                page.wait_for_timeout(700)
                shot(page, f"page-{i + 1}.png")
        finally:
            h.stuck.set()
            b.close()
    assert not errors, errors


def test_a_failed_read_says_so_and_a_slow_one_says_reading(harness):
    from playwright.sync_api import sync_playwright
    h, errors, bad, slow = harness, [], SYSTEMS[0], SYSTEMS[1]
    go, down = threading.Event(), threading.Event()
    down.set()   # down until the line shows (Chromium repeats one dropped request by itself)

    def messages(sid):
        if sid == bad and down.is_set():
            raise RuntimeError("record down (test)")
        if sid == slow:
            go.wait(40)
        return _messages(sid)
    pf.messages = messages
    h.stuck.set()
    with sync_playwright() as p:
        b = pf.launch(p)
        try:
            page = b.new_page(viewport={"width": 1440, "height": 900})
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.add_init_script(WALL)
            page.goto(h.url + f"/systems?open={bad},{slow}", wait_until="domcontentloaded")
            assert until(page, lambda: "This thread could not be read" in texts(page).get("sys-" + bad, ""), 25), texts(page)
            assert until(page, lambda: "Reading this thread" in texts(page).get("sys-" + slow, ""), 10), texts(page)
            shot(page, "error-and-reading.png")
            down.clear()
            assert until(page, lambda: f"(demo) {bad}: where are we on part 9" in texts(page).get("sys-" + bad, ""), 25), "the next try never came"
            go.set()
            assert until(page, lambda: f"(demo) {slow}: where are we on part 9" in texts(page).get("sys-" + slow, ""), 25)
            assert "could not be read" not in texts(page)["sys-" + bad]
        finally:
            go.set()
            pf.messages = _messages
            b.close()
    assert not errors, errors
