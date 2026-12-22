"""tests/browser/test_efficiency_new_model.py: the top model one press away (EFFICIENCY-2, 2026-12-21).

hbar 2026-12-21: "I wouldn't think why make Op. 5.5 the default but OK sure it can be default although default when?"

    The SEAT-SWITCH-1 harness (test_seat_switch.py's SeatHarness), with the bridge's answer for a brain whose new
    threads start on Opus (cc_seats.with_default, as GET /cc/seats gives for hbar after his Update).

Checks, at 1440 and at 390: at rest the row reads "Claude · Opus" and, at 1440, one more word "Fable"; ONE press on it
holds the thread on Claude Fable (POST /cc/seats/hold) and the row then offers "Opus" back in one press; the next
message goes with model fable. A narrow pane (390) keeps the row short: the list has Fable (two presses). No page error.
With SS1_SHOTS=<dir> the pages are saved there for the report.

Run:  NOUS_CONSOLE_BUILD=<ui> /home/hands/.local/venvs/nous-browser/bin/python -m pytest tests/browser/test_efficiency_new_model.py -q
"""
from __future__ import annotations

import importlib.util as _ilu
from pathlib import Path

import pytest

_spec = _ilu.spec_from_file_location("ss1_seat_switch", Path(__file__).with_name("test_seat_switch.py"))
_ss = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(_ss)
cc_seats, T = _ss.cc_seats, _ss.T


class NewModelHarness(_ss.SeatHarness):
    def cat(self):
        return cc_seats.with_default(super().cat(), "claude", "opus")


@pytest.fixture()
def harness():
    pytest.importorskip("playwright.sync_api", reason="python playwright not installed (browser tests)")
    if not _ss.SERVER_JS.exists():
        pytest.skip(f"no console build at {_ss.BUILD} (set NOUS_CONSOLE_BUILD after npm run build)")
    import shutil
    import tempfile
    _ss._ph.HEALTH_DELAY = 0
    root = Path(tempfile.mkdtemp(prefix="eff2-"))
    h = NewModelHarness(root).start()
    yield h
    h.stop()
    shutil.rmtree(root, ignore_errors=True)


@pytest.mark.parametrize("width", [1440, 390])
def test_fable_is_one_press_from_opus(harness, width):
    from playwright.sync_api import sync_playwright
    h = harness
    with sync_playwright() as p:
        b, page, errors = _ss._page(p, h, width)
        row = page.locator("[data-seatrow]")
        assert row.locator("[data-seatpill]").inner_text().startswith("Claude · Opus")
        quick = row.locator("[data-seg=quick]")
        if width < 600 and quick.count() == 0:
            # the composer on a phone: the list has Fable, two presses
            row.locator("[data-seatpill]").click()
            board = page.locator("[data-seatboard]")
            board.wait_for(timeout=3000)
            _ss._shot(page, f"eff2-list-{width}.png")
            board.locator("[data-seat=claude] [data-seatchip]", has_text="Fable").click()
        else:
            assert quick.inner_text().strip() == "Fable"
            _ss._shot(page, f"eff2-rest-{width}.png")
            quick.click()
        page.wait_for_timeout(400)
        assert h.calls("POST", "/cc/seats/hold")[-1][3] == {"thread": T["chat"], "seat": "claude", "model": "fable"}
        assert row.locator("[data-seatpill]").inner_text().startswith("Claude · Fable")
        if width >= 600:
            assert row.locator("[data-seg=quick]").inner_text().strip() == "Opus"        # and back in one press
        _ss._shot(page, f"eff2-fable-{width}.png")
        _ss._type(page, "think this through")
        sent = h.calls("POST", "/cc/chat")[-1][3]
        assert sent["model"] == "fable"
        assert errors == []
        b.close()
