"""tests/browser/test_swipe_pages.py: a two-finger sideways slide over /systems moves to the next page (SWIPE-PAGES-1, 2026-11-28).

hbar 2026-11-28: "Would be very nice to have a two finger slide if hovering over the [panes] so it slides to the second
or the third page how similarly three fingers does a window on a MacBook except now we're doing inside our console".

    Chromium (Playwright) -> the SYSTEMS-PAGES-1 harness (tests/browser/test_systems_pages.py): /cc/* answered by a small
    fake bridge with demo data, the rest by the built console. Nothing is sent anywhere.

Checks: real wheel events over a pane's frame (page.mouse.wheel, so they land inside the frame) move the row with the
fingers, the next page's panes beside it; on release it settles on page 2; no frame loaded again and the pane that slid
in kept its frame size; a draft stays; a short slide springs back; a vertical wheel never turns; a wide block that
scrolls sideways keeps its own scroll; the slide back returns to page 1. Reduced motion: no follow, an instant turn.
The frame rate of the slide is measured (headless Chromium paints on the CPU). SWIPE_SHOTS=<dir> saves the shots and
fps.json.

Under load (SEQ-1203-ed33c2, 2026-12-04): with the box's eight cores busy, 3 of 4 runs failed. Two Playwright wheel
calls came more than the console's IDLE_MS (120 ms) apart, so the console rightly read the fingers as lifted (the short
slide read -12 or -0.19, not -72); a fixed 700 ms wait was too short for the settle; and a pane could get the slide before
its wheel listener was on. So: every pane says when it listens (data-pane-swipe) and the test waits for it; the page
records when each cc-pane-swipe arrives, and a gesture the box did not deliver as one continuous slide (a gap or a late
read over GAP_MS) is put back and made again, up to TRIES times, then the test fails naming the gaps; mid-slide facts are
read in one evaluate, with the time since the last event; settles are polled, not slept.

Run:  NOUS_CONSOLE_BUILD=<ui> /home/hands/.local/venvs/nous-browser/bin/python -m pytest tests/browser/test_swipe_pages.py -q
"""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("systems_pages_harness", HERE / "test_systems_pages.py")
sp = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = sp
_spec.loader.exec_module(sp)
pf = sp.pf
SYSTEMS = sp.SYSTEMS
ALL = ["world"] + SYSTEMS


@pytest.fixture(scope="module")
def harness():
    pytest.importorskip("playwright.sync_api", reason="python playwright not installed (browser tests)")
    if not pf.SERVER_JS.exists():
        pytest.skip(f"no console build at {pf.BUILD} (set NOUS_CONSOLE_BUILD after npm run build)")
    root = Path(tempfile.mkdtemp(prefix="swipe-pages-"))
    h = sp.Harness(root).start()
    yield h
    h.stop()
    shutil.rmtree(root, ignore_errors=True)


def cur_page(page):
    return page.evaluate("(() => { const b = [...document.querySelectorAll('nav.sy-pg .sy-pgb')]; return b.findIndex(x => x.getAttribute('aria-current') === 'page') + 1 })()")


def shift(page):
    return page.evaluate("(() => { const el = document.querySelector('.sy-frames'); const m = new DOMMatrixReadOnly(getComputedStyle(el).transform); return m.m41 })()")


def frame_size(page, sid):
    return page.evaluate("(s) => { const f = document.querySelector(`aside[aria-label=\"${s} thread\"] iframe`); const r = f.getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height)] }",
                         "central" if sid == "world" else sid)


def over(page, sid):
    bb = pf.box(page, sid)
    page.mouse.move(bb["x"] + bb["width"] / 2, bb["y"] + bb["height"] * 0.6)


IDLE_MS = 120             # ui/lib/swipe.js: no wheel event for this long = the fingers lifted
GAP_MS = 95               # a gap or a late read under this counts as one continuous slide (margin under IDLE_MS)
TRIES = 6

REC = """(() => { if (!window.__sw) { window.__sw = [];
  window.addEventListener('message', e => { if (e.data && e.data.type === 'cc-pane-swipe') window.__sw.push(performance.now()) }) }
  window.__sw.length = 0 })()"""

# one read of everything a mid-slide check needs, in the same task, so the idle timer cannot fire between two reads
MID = """(sid) => { const now = performance.now(), t = window.__sw
  const fr = document.querySelector('.sy-frames'), m = new DOMMatrixReadOnly(getComputedStyle(fr).transform)
  const a = document.querySelector(`aside[aria-label="${sid} thread"]`), f = a && a.querySelector('iframe')
  const gaps = t.slice(1).map((x, i) => x - t[i])
  return { x: m.m41, n: t.length, gap: gaps.length ? Math.max(...gaps) : 0, since: t.length ? now - t[t.length - 1] : 1e9,
    peek: !!a && a.classList.contains('peek'), vis: a ? getComputedStyle(a).visibility : '', ax: a ? a.getBoundingClientRect().left : 0,
    left: fr.getBoundingClientRect().left, w: fr.clientWidth,
    size: f ? [Math.round(f.getBoundingClientRect().width), Math.round(f.getBoundingClientRect().height)] : null } }"""


def slide(page, dx, n, gap_ms=16):
    for _ in range(n):
        page.mouse.wheel(dx, 0)
        page.wait_for_timeout(gap_ms)


def gesture(page, sid, dx, n, gap_ms=16, pause_ms=20, read="hbar.systems", reset=None):
    """Slide over pane `sid` and read MID at once. A slide the box did not deliver in one piece is put back (reset, or
    the page's own spring back) and made again. -> the MID dict of the continuous try."""
    seen = []
    for _ in range(TRIES):
        over(page, sid)
        page.evaluate(REC)
        slide(page, dx, n, gap_ms)
        if pause_ms:
            page.wait_for_timeout(pause_ms)
        m = page.evaluate(MID, read)
        if m["n"] == n and m["gap"] < GAP_MS and m["since"] < GAP_MS:
            return m
        seen.append({k: round(m[k]) for k in ("n", "gap", "since")})
        (reset or (lambda: None))()
        page.wait_for_timeout(800)                                             # past a turn's lock (LOCK_MS 650)
        until(page, lambda: abs(shift(page)) < 0.5, "the row back in place before the slide is made again")
    raise AssertionError(f"the box never delivered a continuous slide in {TRIES} tries (events, max gap ms, read ms): {seen}")


def until(page, ok, what, timeout_s=8):
    end = time.time() + timeout_s
    while not ok():
        assert time.time() < end, f"not within {timeout_s} s: {what}"
        page.wait_for_timeout(50)


def settled(page, n):
    until(page, lambda: cur_page(page) == n and abs(shift(page)) < 0.5, f"settled on page {n}")


def open_six(page, h):
    page.goto(h.url + "/systems?open=" + ",".join(SYSTEMS), wait_until="domcontentloaded")
    fs = sp.wait_frames(page, 6)
    assert len(fs) == 6, sorted(fs)
    wait_listening(fs)
    page.wait_for_timeout(1500)
    return fs


def wait_listening(fs, timeout_s=30):
    # every pane's wheel listener is on (cc.js sets data-pane-swipe when it attaches). A painted textarea is not enough:
    # paneMode comes from an effect after the first paint, so under load a slide could reach a pane that did not listen yet
    end = time.time() + timeout_s
    while True:
        deaf = [k for k, f in fs.items() if k.startswith("sys-") and f.evaluate("document.documentElement.dataset.paneSwipe") != "on"]
        if not deaf:
            return
        assert time.time() < end, f"panes without a wheel listener: {deaf}"
        time.sleep(0.1)


def go_page(page, n):
    page.locator("nav.sy-pg .sy-pgb").nth(n - 1).click()
    settled(page, n)


def test_slide_follows_settles_and_keeps_everything(harness):
    from playwright.sync_api import sync_playwright
    h, errors = harness, []
    shots = os.environ.get("SWIPE_SHOTS")
    with sync_playwright() as p:
        b = pf.launch(p)
        page = b.new_page(viewport={"width": 1440, "height": 900})
        page.on("pageerror", lambda e: errors.append(str(e)))
        fs = open_six(page, h)
        loads = []
        page.on("framenavigated", lambda f: f != page.main_frame and loads.append(f.url))
        assert cur_page(page) == 1 and [sp.off(page, s) for s in ALL] == [False] * 4 + [True] * 2
        fs["sys-hbar.media"].fill("textarea", "a draft before the slide")
        fs["sys-hbar.media"].evaluate("document.activeElement && document.activeElement.blur()")
        w = page.evaluate("document.querySelector('.sy-frames').clientWidth")
        before = frame_size(page, "hbar.systems")

        # a vertical wheel inside a pane never turns the page
        over(page, "hbar.media")
        for _ in range(8):
            page.mouse.wheel(0, 120)
            page.wait_for_timeout(16)
        page.wait_for_timeout(500)
        assert cur_page(page) == 1 and abs(shift(page)) < 0.5

        # a short slide follows, then springs back
        m = gesture(page, "brainfoundry", 12, 6, pause_ms=30)
        assert -100 < m["x"] < -20, m                                        # the row follows the fingers
        settled(page, 1)

        # a block inside a pane that scrolls sideways keeps its own scroll
        fm = fs["sys-hbar.media"]
        fm.evaluate("""() => { const d = document.createElement('div'); d.id = 'wide'; d.style.cssText = 'position:fixed;left:0;top:120px;width:100%;height:220px;overflow-x:auto;z-index:99;background:#fff';
          d.innerHTML = '<div style="width:3000px;height:200px">a wide table</div>'; document.body.appendChild(d) }""")
        bb = pf.box(page, "hbar.media")
        page.mouse.move(bb["x"] + bb["width"] / 2, bb["y"] + 70 + 120 + 100)
        page.wait_for_timeout(100)
        page.evaluate(REC)
        slide(page, 30, 10)
        page.wait_for_timeout(600)
        assert cur_page(page) == 1 and abs(shift(page)) < 0.5                # no turn, no follow
        assert page.evaluate("window.__sw.length") == 0                       # nothing came up
        until(page, lambda: fm.evaluate("document.getElementById('wide').scrollLeft") > 100, "the wide block scrolled itself")
        fm.evaluate("document.getElementById('wide').remove()")

        # the slide: wheel events land inside the pane's frame and come up as cc-pane-swipe
        page.evaluate("""() => { window.__fps = { n: 0, on: true, t0: performance.now() };
          const tick = () => { if (!window.__fps.on) return; window.__fps.n++; requestAnimationFrame(tick) }; requestAnimationFrame(tick) }""")
        t0 = time.time()
        m = gesture(page, "hbar.media", 22, 22, reset=lambda: cur_page(page) != 1 and go_page(page, 1))
        x = m["x"]
        assert -w * 0.8 < x < -w / 3, (m, w)                                # mid-slide: past a third, not there yet
        assert m["peek"] and m["vis"] == "visible", m
        assert m["ax"] > m["left"] + w + x - 2, m                            # page 2 sits beside page 1, moving with it
        mid_size = m["size"]
        if shots:
            # the fingers rest mid-slide while the shot is taken (a tiny slide every 40 ms keeps the release from firing)
            # the settle that starts when the fingers lift is held at its first frame (CDP: animations at rate 0), so the
            # shot shows where the fingers left the row; then it plays on
            cdp = page.context.new_cdp_session(page)
            cdp.send("Animation.enable")
            cdp.send("Animation.setPlaybackRate", {"playbackRate": 0})
            page.wait_for_timeout(250)
            held = shift(page)
            page.screenshot(path=str(Path(shots) / "mid-slide.png"))
            cdp.send("Animation.setPlaybackRate", {"playbackRate": 1})
            print("mid-slide shot: row at", held, "px of", w)
        settled(page, 2)                                                       # the fingers lifted: it settles
        fps = page.evaluate("(() => { window.__fps.on = false; return { frames: window.__fps.n, ms: performance.now() - window.__fps.t0 } })()")
        fps["wall_s"] = round(time.time() - t0, 3)
        fps["fps"] = round(fps["frames"] * 1000 / fps["ms"], 1)
        assert [sp.off(page, s) for s in ALL] == [True] * 4 + [False] * 2
        after = frame_size(page, "hbar.systems")
        assert all(abs(a - c) <= 1 for a, c in zip(mid_size, after)), (before, mid_size, after)   # no resize at the turn
        until(page, lambda: "peek" not in (pf.aside(page, "hbar.systems").get_attribute("class") or ""), "peek cleared")
        if shots:
            page.screenshot(path=str(Path(shots) / "settled-page-2.png"))
            (Path(shots) / "fps.json").write_text(json.dumps(fps) + "\n")
        page.wait_for_timeout(700)                                             # the lock after the turn runs out

        # the last page: nothing after it, a rubber band, back in place
        m = gesture(page, "hbar.music", 25, 8)
        assert -150 < m["x"] < 0, m
        page.wait_for_timeout(700)
        settled(page, 2)

        # a long slide back with momentum: page 1, one page only, the momentum after it ignored
        gesture(page, "hbar.systems", -40, 50, 12, pause_ms=0, reset=lambda: cur_page(page) != 2 and go_page(page, 2))
        settled(page, 1)
        page.wait_for_timeout(800)
        assert cur_page(page) == 1 and abs(shift(page)) < 0.5
        assert fs["sys-hbar.media"].query_selector("textarea").input_value() == "a draft before the slide"
        assert loads == [], f"frames loaded again: {loads}"
        with h.lock:
            sent = [x for x in h.posts if x in ("/cc/chat", "/cc/steer") or x.endswith("/say") or "/sessions/" in x]
            assert sent == [], sent
        b.close()
    assert not errors, errors


def test_reduced_motion_turns_at_once(harness):
    from playwright.sync_api import sync_playwright
    h, errors = harness, []
    with sync_playwright() as p:
        b = pf.launch(p)
        ctx = b.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
        page = ctx.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        open_six(page, h)
        for _ in range(TRIES):
            over(page, "hbar.media")
            page.evaluate(REC)
            seen = []
            for _ in range(10):
                page.mouse.wheel(20, 0)
                page.wait_for_timeout(16)
                seen.append(shift(page))
            assert all(abs(s) < 0.5 for s in seen), seen                     # never follows, even a broken slide
            t = page.evaluate("window.__sw.slice()")
            if len(t) == 10 and max(b_ - a_ for a_, b_ in zip(t, t[1:])) < GAP_MS:
                break
            page.wait_for_timeout(300)
            if cur_page(page) != 1:
                page.locator("nav.sy-pg .sy-pgb").nth(0).click()
                until(page, lambda: cur_page(page) == 1, "back on page 1")
            page.wait_for_timeout(800)
        else:
            raise AssertionError(f"the box never delivered a continuous slide in {TRIES} tries")
        until(page, lambda: cur_page(page) == 2, "the turn at once")
        b.close()
    assert not errors, errors
