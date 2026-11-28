"""tests/browser/test_steer_narrow.py: a steer line keeps its system label and Send pill in a narrow column (SEQ-1127-aa6ade, 2026-11-28).

hbar 2026-11-27 (screenshot 8.30.16, the Columns view): "how to press send tho... nothing is in chat". The steer line in
the narrow central column showed neither the Send button nor the system label: the row was one unwrapped flex line
whose label and pill would not shrink, so the column clipped them. The row now wraps.

    Chromium (Playwright) -> the PANES-FIX-1 front (test_panes_health.py's Harness). /talk?thread=<id> is what each
    column of /systems frames, so the column width is the page width here.

Checks, at 220, 260, 320, 420 and 1440 px wide:
  the system label and the Send pill of every steer line lie inside the page and inside their row, and the pill is
  the element under its own centre (nothing covers or clips it); the row ends inside the page; label, text and pill do not overlap and the text keeps at least half the row;
  one press on Send posts the turn into that system's thread (POST /cc/systems/thread, then /cc/threads/<id>/say).
No page error.

Run:  NOUS_CONSOLE_BUILD=<ui> /home/hands/.local/venvs/nous-browser/bin/python -m pytest tests/browser/test_steer_narrow.py -q
"""
from __future__ import annotations

import json
import shutil
import tempfile
import time
from pathlib import Path

import pytest

import importlib.util as _ilu

_spec = _ilu.spec_from_file_location("sn_panes_health", Path(__file__).with_name("test_panes_health.py"))
_ph = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(_ph)
BUILD, SERVER_JS, Harness, launch = _ph.BUILD, _ph.SERVER_JS, _ph.Harness, _ph.launch

T = {s: f"{i:08x}-0000-4000-8000-0000000000{i:02d}" for i, s in enumerate(["world", "hbar.music", "brainfoundry"], 1)}
ANSWER = ("Two systems could take this on.\n\n"
          '<steer>{"system": "hbar.music", "say": "three loops from the september track, each with its own stem folder and a mute page"}</steer>\n'
          '<steer>{"system": "brainfoundry", "say": "fix-the-steer-line-so-it-wraps-at-any-column-width-even-with-one-unbroken-word"}</steer>\n')
_ph.API.update({f"/sessions/{T['world']}/messages": {"messages": [
    {"role": "user", "content": "who takes this"},
    {"role": "assistant", "content": ANSWER, "created_at": "2026-11-27T13:30:00Z"}]}})


class SteerHarness(Harness):
    def __init__(self, root):
        super().__init__(root)
        self.log: list[tuple[str, str, object]] = []

    def health(self) -> dict:
        return {**super().health(), "box": True, "posture": "cards"}

    def cc(self, method, path, body):
        b = None
        if body:
            try:
                b = json.loads(body)
            except ValueError:
                b = "<binary>"
        with self.lock:
            self.log.append((method, path, b))
        p = path.split("?", 1)[0]
        if p == "/cc/health":
            return 200, self.health()
        if p == "/cc/systems/thread":
            return 200, {"thread": T.get((b or {}).get("system"), T["world"])}
        if p.startswith("/cc/threads/") and p.endswith("/say"):
            return 202, {"ok": True, "system": "x", "thread": p.split("/")[3], "reports_to": T["world"]}
        if p == "/cc/threads":
            return 200, {"threads": [{"brain": T["world"], "claude": None, "title": "CC: who takes this",
                                      "started": "2026-11-27T13:00:00Z", "last": "2026-11-27T13:30:00Z"}], "archived_count": 0}
        return super().cc(method, path, body)

    def calls(self, method, prefix):
        with self.lock:
            return [x for x in self.log if x[0] == method and x[1].startswith(prefix)]


@pytest.fixture(scope="module")
def harness():
    pytest.importorskip("playwright.sync_api", reason="python playwright not installed (browser tests)")
    if not SERVER_JS.exists():
        pytest.skip(f"no console build at {BUILD} (set NOUS_CONSOLE_BUILD after npm run build)")
    _ph.HEALTH_DELAY = 0
    root = Path(tempfile.mkdtemp(prefix="steer-narrow-"))
    h = SteerHarness(root).start()
    yield h
    h.stop()
    shutil.rmtree(root, ignore_errors=True)


MEASURE = """(row) => {
  const r = row.getBoundingClientRect()
  const box = el => { const b = el.getBoundingClientRect(); return { l: b.left, r: b.right, t: b.top, b: b.bottom, w: b.width, h: b.height } }
  const sys = row.querySelector('[data-steer-system]'), btn = row.querySelector('[data-steer-send]'), say = row.querySelector('[data-steer-say]')
  const bb = btn.getBoundingClientRect()
  const hit = document.elementFromPoint(bb.left + bb.width / 2, bb.top + bb.height / 2)
  return { row: box(row), sys: box(sys), btn: box(btn), say: box(say), rowInner: row.clientWidth, hitIsBtn: !!hit && (hit === btn || btn.contains(hit)),
           vw: document.documentElement.clientWidth, sw: document.documentElement.scrollWidth }
}"""


@pytest.mark.parametrize("width", [220, 260, 320, 420, 1440])
def test_steer_label_and_send_stay_visible_at_any_width(harness, width):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = launch(p)
        page = b.new_page(viewport={"width": width, "height": 900})
        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(harness.url + f"/talk?thread={T['world']}")
        rows = page.locator("[data-steer]")
        rows.first.wait_for(timeout=20000)
        page.wait_for_timeout(400)
        assert rows.count() == 2
        for i in range(2):
            row = rows.nth(i)
            row.scroll_into_view_if_needed()
            m = row.evaluate(MEASURE)
            for part in ("sys", "btn"):
                x = m[part]
                assert x["w"] > 0 and x["h"] > 0, (width, i, part, m)
                assert x["l"] >= m["row"]["l"] - 0.5 and x["r"] <= m["row"]["r"] + 0.5, (width, i, part, m)
                assert x["l"] >= -0.5 and x["r"] <= m["vw"] + 0.5, (width, i, part, m)
            assert m["hitIsBtn"], (width, i, m)
            assert m["row"]["r"] <= m["vw"] + 0.5, (width, i, "the row runs past the page", m)
            # no part lies over another (the old row drew the label under the pill), and the said text keeps at
            # least half the row's width (the old row squeezed it to one letter a line)
            parts = [m["sys"], m["say"], m["btn"]]
            for a in range(3):
                for c in range(a + 1, 3):
                    x, y = parts[a], parts[c]
                    apart = x["r"] <= y["l"] + 0.5 or y["r"] <= x["l"] + 0.5 or x["b"] <= y["t"] + 0.5 or y["b"] <= x["t"] + 0.5
                    assert apart, (width, i, "parts overlap", a, c, m)
            assert m["say"]["w"] >= 0.5 * (m["rowInner"] - 24), (width, i, "the said text is squeezed", m)
        if width == 260:
            n0 = len(harness.calls("POST", "/cc/threads/"))
            rows.nth(0).locator("[data-steer-send]").click()
            rows.nth(0).get_by_text("sent; it reports back here").wait_for(timeout=5000)
            says = harness.calls("POST", "/cc/threads/")[n0:]
            assert len(says) == 1 and says[0][1] == f"/cc/threads/{T['hbar.music']}/say", says
            assert says[0][2]["message"].startswith("three loops"), says
        b.close()
        assert not errors, errors
