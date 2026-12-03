"""tests/browser/test_corners.py: nothing overlaps in the corners of the console, ever (CORNERS-1, 2026-12-03).

hbar 2026-12-03, with a screenshot of /systems where the "1 answer ready" chip sat on the wall/columns switch in the
bottom left: "these issues in corners should never happen across the system".

    Chromium (Playwright) -> the PRESS-TALK-1 harness (test_press_talk.py's PressHarness: the real console build and a
    stand-in bridge) with one answer ready (/cc/sides/count), the dock's cards, Ask hbar shown, and a radio station.

For /talk, /wall, /systems, /board, /tasks, /files and the room pages (/sing, /take, /listen, /tape) at 1440x900,
1024x768 and 390x844, after the page settles:
  fixed   every visible position:fixed box on the page (veils, side panels and full pages over 40 percent of the
          window left out) meets no other one: the nav, the answers chip, Ask hbar, the dock, the radio, the toast;
  corner  every member of a corner stack (ui/lib/corners.js, [data-corner]; the chips' own marks too, so the check
          also reads a build from before the registry) meets no control of the page (button,
          text box, link; also inside same-origin panes), like the wall/columns switch of his screenshot;
  edge    every member sits fully inside the window.
Also: the dock open, then Ask hbar's panel open too (on a phone, where a 366 px dock he opened by hand cannot help
lying over the page, only fixed-against-fixed and the window's edge count), the radio strip in each of the four
corners of /talk, /wall and /systems. No page error.
CORNERS_SHOTS=<dir> saves <page>-<w>.png there.

Run:  NOUS_CONSOLE_BUILD=<ui> /home/hands/.local/venvs/nous-browser/bin/python -m pytest tests/browser/test_corners.py -q
"""
from __future__ import annotations

import importlib.util as _ilu
import json
import os
import shutil
import tempfile
from pathlib import Path

import pytest

_spec = _ilu.spec_from_file_location("c1_press_talk", Path(__file__).with_name("test_press_talk.py"))
_pt = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(_pt)
PressHarness, T, SERVER_JS, BUILD, launch, _ph = _pt.PressHarness, _pt.T, _pt.SERVER_JS, _pt.BUILD, _pt.launch, _pt._ph

SHOTS = os.environ.get("CORNERS_SHOTS")
SIZES = [(1440, 900), (1024, 768), (390, 844)]
PAGES = ["/talk", "/wall", "/systems", "/board", "/tasks", "/files", "/sing", "/take", "/listen", "/tape"]
RADIO = {"cc.listen.v1": json.dumps({"station": "st1", "name": "Late", "i": 0})}

_ph.API.update({"/v1/help/status": {"helper": "hbar", "ready": True, "button": True, "asked": []}})


class CornerHarness(PressHarness):
    def cc(self, method, path, body):
        p = path.split("?", 1)[0]
        if p == "/cc/sides/count":
            return 200, {"ready": 1, "items": [{"key": "s1", "title": "the side answer", "thread": T["chat"]}]}
        if p == "/cc/wall":
            return 200, {"look": "orbit", "set": ["a", "b", "c", "d"], "seed": False, "max": 16}
        if p == "/cc/listen/station":
            return 200, {"ok": True, "name": "Late", "kind": "mix", "items": [{"k": "file", "n": "1", "title": "Orbit", "artist": "hbar"}]}
        return super().cc(method, path, body)


@pytest.fixture(scope="module")
def harness():
    pytest.importorskip("playwright.sync_api", reason="python playwright not installed (browser tests)")
    if not SERVER_JS.exists():
        pytest.skip(f"no console build at {BUILD} (set NOUS_CONSOLE_BUILD after npm run build)")
    _ph.HEALTH_DELAY = 0
    root = Path(tempfile.mkdtemp(prefix="corners-"))
    h = CornerHarness(root).start()
    yield h
    h.stop()
    shutil.rmtree(root, ignore_errors=True)


# Every visible fixed box and every corner member, with the page's controls (also inside same-origin panes).
MEASURE = """() => {
  const CORNER = '[data-corner], [data-sides-footer], [data-help-button], [data-help-panel], [data-yours], [data-listen-strip]'
  const vw = innerWidth, vh = innerHeight
  const hit = (a, b) => a.l < b.r - 0.5 && b.l < a.r - 0.5 && a.t < b.b - 0.5 && b.t < a.b - 0.5
  const box = (e) => { const r = e.getBoundingClientRect(); return {l: r.left, t: r.top, r: r.right, b: r.bottom, w: r.width, h: r.height} }
  const name = (e) => e.getAttribute('data-corner-name') || (e.tagName.toLowerCase() + (e.className && typeof e.className === 'string' ? '.' + e.className.split(' ')[0] : '')
    + (e.getAttribute('aria-label') ? '[' + e.getAttribute('aria-label').slice(0, 30) + ']' : ''))
  const fixed = []
  for (const e of document.querySelectorAll('body *')) {
    const cs = getComputedStyle(e)
    if (cs.position !== 'fixed') continue
    if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) === 0) continue
    const b = box(e)
    if (b.w < 1 || b.h < 1 || b.r <= 0 || b.b <= 0 || b.l >= vw || b.t >= vh) continue
    if (b.w * b.h > 0.4 * vw * vh) continue                      // a veil, a side panel, a full page
    if (cs.pointerEvents === 'none' && !e.children.length && !e.textContent.trim()) continue
    fixed.push({e, b, n: name(e)})
  }
  const bad = []
  for (let i = 0; i < fixed.length; i++) for (let j = i + 1; j < fixed.length; j++) {
    const A = fixed[i], B = fixed[j]
    if (A.e.contains(B.e) || B.e.contains(A.e)) continue
    if (hit(A.b, B.b)) bad.push('fixed: ' + A.n + ' meets ' + B.n)
  }
  const ctl = []
  const walk = (d, dx, dy, depth) => {
    for (const e of d.querySelectorAll('button, textarea, input, select, a[href], [role="button"], [contenteditable="true"], iframe')) {
      if (e.closest(CORNER)) continue
      let cs = null; try { cs = d.defaultView.getComputedStyle(e) } catch (x) {}
      if (cs && (cs.visibility === 'hidden' || cs.display === 'none' || cs.pointerEvents === 'none')) continue
      const r = e.getBoundingClientRect()
      if (r.width < 1 || r.height < 1) continue
      if (e.tagName === 'IFRAME') { let inner = null; try { inner = e.contentDocument } catch (x) {}
        if (inner && depth < 2) walk(inner, dx + r.left + e.clientLeft, dy + r.top + e.clientTop, depth + 1); continue }
      // a control under a fixed box that is not a corner member (the nav's own links) is not the corner's business
      ctl.push({b: {l: r.left + dx, t: r.top + dy, r: r.right + dx, b: r.bottom + dy},
                n: (e.tagName + ' ' + (e.getAttribute('aria-label') || e.title || e.textContent || '')).trim().slice(0, 40)})
    }
  }
  walk(document, 0, 0, 0)
  const members = Array.from(document.querySelectorAll(CORNER)).filter(e => { const b = box(e); return b.w >= 1 && b.h >= 1 })
  for (const m of members) {
    const b = box(m)
    if (b.l < -0.5 || b.t < -0.5 || b.r > vw + 0.5 || b.b > vh + 0.5) bad.push('edge: ' + name(m) + ' leaves the window ' + JSON.stringify(b))
    for (const c of ctl) if (hit(b, c.b)) bad.push('corner: ' + name(m) + ' covers ' + c.n)
  }
  return {bad, fixed: fixed.map(f => f.n), members: members.map(m => name(m) + '@' + (m.dataset.cornerAt || '?'))}
}"""


def _open(p, h, path, w, hgt, local=None):
    b = launch(p)
    phone = w < 600
    ctx = b.new_context(viewport={"width": w, "height": hgt}, has_touch=phone, is_mobile=phone)
    ctx.add_init_script("try { if (!sessionStorage.getItem('__c1')) { localStorage.clear(); sessionStorage.setItem('__c1', '1');"
                        f" const s = {json.dumps(local or {})}; for (const k in s) localStorage.setItem(k, s[k]) }} }} catch (e) {{}}")
    page = ctx.new_page()
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(h.url + path)
    page.wait_for_load_state("networkidle", timeout=30000)
    page.locator("[data-sides-footer]").wait_for(timeout=20000)
    page.wait_for_timeout(1800)                                  # the stacks settle (a second look runs every 1.5 s)
    return b, page, errors


def _check(page, label, page_too=True):
    """page_too=False: only fixed-against-fixed and the window's edge (an overlay he opened by hand on a phone)."""
    r = page.evaluate(MEASURE)
    if not page_too:
        r["bad"] = [x for x in r["bad"] if not x.startswith("corner:")]
    assert not r["bad"], f"{label}: " + "; ".join(r["bad"]) + f"  (fixed: {r['fixed']}; members: {r['members']})"
    return r


def _shot(page, name):
    if SHOTS:
        Path(SHOTS).mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(Path(SHOTS) / name))


@pytest.mark.parametrize("path", PAGES)
def test_no_two_corners_meet(harness, path):
    """Every size is looked at before the verdict, so one run names every meeting on the page."""
    from playwright.sync_api import sync_playwright
    fails = []
    with sync_playwright() as p:
        for w, hgt in SIZES:
            b, page, errors = _open(p, harness, path, w, hgt)
            _shot(page, path.strip("/") + f"-{w}.png")
            r = page.evaluate(MEASURE)
            fails += [f"{path} {w}: {x}" for x in r["bad"]]
            names = " ".join(r["members"])
            if "answers@lbottom" not in names or "ask-hbar@" not in names:
                fails.append(f"{path} {w}: the answers chip and Ask hbar are not both corner members: {r['members']}")
            fails += [f"{path} {w}: page error {e}" for e in errors]
            b.close()
    if SHOTS and fails:
        with open(Path(SHOTS) / "meetings.txt", "a", encoding="utf-8") as f:
            f.write("\n".join(fails) + "\n")
    assert not fails, "\n".join(fails)


@pytest.mark.parametrize("path", ["/talk", "/wall"])
def test_open_dock_and_help_panel(harness, path):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        for w, hgt in SIZES:
            b, page, errors = _open(p, harness, path, w, hgt, local={"cc.yours.off": "0"})
            page.locator("[data-yours] .yd-list").wait_for(timeout=15000)
            page.wait_for_timeout(400)
            _check(page, f"{path} {w} dock open", page_too=w >= 600)
            page.locator("[data-help-button]").click()
            page.locator("[data-help-panel]").wait_for(timeout=5000)
            page.wait_for_timeout(400)
            _shot(page, path.strip("/") + f"-open-{w}.png")
            _check(page, f"{path} {w} dock open, help panel open", page_too=w >= 600)
            assert not errors, (path, w, errors)
            b.close()


@pytest.mark.parametrize("corner", ["bl", "br", "tl", "tr"])
def test_radio_in_every_corner(harness, corner):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        for path in ("/talk", "/wall", "/systems"):
            for w, hgt in SIZES:
                b, page, errors = _open(p, harness, path, w, hgt, local={**RADIO, "cc.listen.corner": corner})
                page.locator("[data-listen-strip]").wait_for(timeout=15000)
                page.wait_for_timeout(600)
                r = _check(page, f"radio {corner} {path} {w}")
                assert any(m.startswith("radio@") for m in r["members"]), r["members"]
                if path == "/talk":
                    _shot(page, f"radio-{corner}-{w}.png")
                assert not errors, (path, w, errors)
                b.close()
