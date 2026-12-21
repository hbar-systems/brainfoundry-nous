"""tests/browser/test_seats_models.py: every seat opens to the models its provider offers (SEATS-3, 2026-12-21).

hbar, verbatim, on the seat row "● Codex · GPT-6.1-Sol ▴ | Claude | Open.": "why does this have GPT six but Claude doesn't
have the model ... ChatGPT or Claude should be shown in a drop-down in the seat please do this apply that ... not just
the seat that you're changing in terms of claude or codez but the actual model is there too".

    Chromium (Playwright) -> the console build, /cc/* from test_seat_switch.py's fake bridge, its catalog now built the
    way the bridge builds it: the Claude CLI's price list (measured 2026-12-21) through cc_seats.claude_models, the Codex
    CLI's catalog rows (`codex debug models`, measured) through cc_seats.codex_rows, one Codex model refused by the
    account (faded with the reason), no open model set.

Checks, at 1440 and 390:
  rest     every seat shows its model: "Claude · Fable", "Codex · GPT-6.1 Terra", "Any · set up"; no native select.
  claude   a press on Claude opens Claude's own list: Fable, Opus, Sonnet, Haiku, each with its version and one line;
           the older versions open on a press; one press on Opus switches seat and model (held on the thread).
  codex    a press on Codex opens Codex's own list with the CLI's own lines; the refused model is faded with its reason
           and a press on it does nothing; one press on GPT-6.1-Sol switches seat and model; the next message goes there.
  tabs     inside a seat's list the other seats are one press away.
  /model   still switches ("/model haiku").
No horizontal overflow at 390, no page error. With SS3_SHOTS=<dir> the pages are saved there; SS3_BEFORE=1 only takes the
shots (for a build from before this job).

Run:  NOUS_CONSOLE_BUILD=<ui> /home/hands/.local/venvs/nous-browser/bin/python -m pytest tests/browser/test_seats_models.py -q
"""
from __future__ import annotations

import importlib.util as _ilu
import os
import shutil
import tempfile
from pathlib import Path

import pytest

_spec = _ilu.spec_from_file_location("ss3_seat_switch", Path(__file__).with_name("test_seat_switch.py"))
_ss = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(_ss)
cc_seats, SeatHarness, T = _ss.cc_seats, _ss.SeatHarness, _ss.T
SERVER_JS, BUILD, _ph = _ss.SERVER_JS, _ss.BUILD, _ss._ph

SHOTS = os.environ.get("SS3_SHOTS")
BEFORE = os.environ.get("SS3_BEFORE") == "1"
# measured 2026-12-21: the Claude CLI's additionalModelCostsCache (output USD per million tokens)
PRICES = {"claude-fable-5": 50, "claude-fable-5-1": 50, "claude-fable-5-2": 40, "claude-haiku-4-5-20251001": 5,
          "claude-haiku-5-5": 0.5, "claude-opus-4-5-20251101": 25, "claude-opus-4-6": 25, "claude-opus-4-7": 25,
          "claude-opus-4-8": 25, "claude-opus-5": 25, "claude-opus-5-5": 20, "claude-sonnet-4-6": 15, "claude-sonnet-5": 10,
          "claude-sonnet-5-5": 10}
# measured 2026-12-21: `codex debug models` (its list models, its own descriptions)
CODEX_ROWS = [
    {"slug": "gpt-6.1-terra", "display_name": "GPT-6.1 Terra", "visibility": "list", "priority": 2, "description": "Efficient model that excels at visual understanding and computer use."},
    {"slug": "gpt-6.1-sol", "display_name": "GPT-6.1-Sol", "visibility": "list", "priority": 3, "description": "Previous generation model for coding and everyday work."},
    {"slug": "gpt-6-astra", "display_name": "GPT-6-Astra", "visibility": "list", "priority": 4, "description": "Previous generation model for complex coding and professional work."},
    {"slug": "gpt-6-sol", "display_name": "GPT-6-Sol", "visibility": "list", "priority": 5, "description": "Legacy model for coding and everyday work."},
    {"slug": "gpt-6-luna", "display_name": "GPT-6-Luna", "visibility": "list", "priority": 6, "description": "Fast and affordable model for easier tasks."},
    {"slug": "gpt-5.6-luna", "display_name": "GPT-5.6-Luna", "visibility": "list", "priority": 9, "description": "Legacy fast model for simpler tasks."},
]
REFUSED = {"codex:gpt-6-astra": {"why": "this ChatGPT account cannot use it in Codex"}}


class ModelsHarness(SeatHarness):
    def cat(self):
        if BEFORE:   # what the bridge on main gives: four Claude aliases, Codex names without lines, no default named
            return cc_seats.catalog(claude_in=True, claude_default="fable", codex=_ss.CODEX,
                                    codex_list=[(r["slug"], r["display_name"]) for r in CODEX_ROWS], codex_default="",
                                    local=_ss.LOCAL, local_list=[], ollama_here=_ss.HERE)
        c = cc_seats.catalog(claude_in=True, claude_default="fable", codex=_ss.CODEX,
                             codex_list=cc_seats.codex_rows(CODEX_ROWS, "chatgpt"), codex_default="gpt-6.1-terra",
                             local=_ss.LOCAL, local_list=[], ollama_here=_ss.HERE, claude_list=cc_seats.claude_models(PRICES),
                             local_here=True)
        return cc_seats.fade(c, REFUSED)


@pytest.fixture()
def harness():
    pytest.importorskip("playwright.sync_api", reason="python playwright not installed (browser tests)")
    if not SERVER_JS.exists():
        pytest.skip(f"no console build at {BUILD} (set NOUS_CONSOLE_BUILD after npm run build)")
    _ph.HEALTH_DELAY = 0
    root = Path(tempfile.mkdtemp(prefix="seats-3-"))
    h = ModelsHarness(root).start()
    yield h
    h.stop()
    shutil.rmtree(root, ignore_errors=True)


def _shot(page, name):
    if SHOTS:
        Path(SHOTS).mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(Path(SHOTS) / name))


@pytest.mark.parametrize("width", [1440, 390])
def test_every_seat_opens_to_its_own_models(harness, width):
    from playwright.sync_api import sync_playwright
    h = harness
    with sync_playwright() as p:
        b, page, errors = _ss._page(p, h, width)
        row = page.locator("[data-seatrow]")
        tag = "before" if BEFORE else "after"
        _shot(page, f"{tag}-0-rest-{width}.png")
        if BEFORE:   # the old build: the row at rest, then a press on the current seat (its list)
            row.locator("[data-seatpill]").click()
            page.locator("[data-seatboard]").wait_for(timeout=3000)
            _shot(page, f"before-1-pressed-{width}.png")
            b.close()
            return
        assert page.locator("select").count() == 0
        segs = {s: row.locator(f"[data-seg={s}]").inner_text().strip() for s in ("claude", "codex", "local")}
        sep = " " if width < 600 else " · "      # a phone drops the separators so every model fits
        assert segs["claude"].startswith(f"Claude{sep}Fable"), segs
        assert segs["codex"].startswith(f"Codex{sep}GPT-6.1 Terra"), segs
        assert segs["local"].startswith(f"Any{sep}set up"), segs
        for s in ("claude", "codex", "local"):   # nothing cut at rest: each seat's words fit its segment
            assert page.evaluate(f"(() => {{ const e = document.querySelector('[data-seg={s}] span:not([aria-hidden])' + ('{s}' === 'claude' ? ':nth-child(2)' : '')); return e.scrollWidth <= e.clientWidth + 1 }})()"), s

        # Claude: its own list, each model with its version and one line
        row.locator("[data-seg=claude]").click()
        board = page.locator("[data-seatboard][data-focus=claude]")
        board.wait_for(timeout=3000)
        assert board.locator("[data-seat]").count() == 1
        rows = board.locator("[data-modelrow]")
        assert [rows.nth(i).get_attribute("data-modelrow") for i in range(4)] == ["fable", "opus", "sonnet", "haiku"]
        t = board.inner_text()
        assert "Fable 5.2" in t and "strongest" in t and "Haiku 5.5" in t and "fastest and cheapest" in t
        assert board.locator("[data-seattab=codex]").count() == 1
        board.locator("[data-older]").click()
        assert board.locator("[data-seatchip]", has_text="Opus 4.8").count() == 1
        _shot(page, f"after-1-claude-{width}.png")
        board.locator("[data-modelrow=opus]").click()
        page.wait_for_timeout(400)
        assert page.locator("[data-seatboard]").count() == 0
        assert row.locator("[data-seatpill]").inner_text().replace(" · ", " ").startswith("Claude Opus")
        assert h.calls("POST", "/cc/seats/hold")[-1][3] == {"thread": T["chat"], "seat": "claude", "model": "opus"}

        # Codex: its own list, the CLI's lines, the refused model faded with its reason
        row.locator("[data-seg=codex]").click()
        board = page.locator("[data-seatboard][data-focus=codex]")
        board.wait_for(timeout=3000)
        assert row.locator("[data-seatpill]").inner_text().replace(" · ", " ").startswith("Claude Opus")     # opening is not switching
        t = board.inner_text()
        assert "excels at visual understanding" in t and "Fast and affordable model for easier tasks" in t
        astra = board.locator("[data-modelrow='gpt-6-astra']")
        assert astra.get_attribute("aria-disabled") == "true" and "cannot use it in Codex" in astra.inner_text()
        _shot(page, f"after-2-codex-{width}.png")
        n = len(h.calls("POST", "/cc/seats/hold"))
        astra.click(force=True)
        page.wait_for_timeout(300)
        assert len(h.calls("POST", "/cc/seats/hold")) == n                               # a faded model does nothing
        board.locator("[data-modelrow='gpt-6.1-sol']").click()
        page.wait_for_timeout(400)
        assert row.locator("[data-seatpill]").inner_text().replace(" · ", " ").startswith("Codex GPT-6.1-Sol")
        assert h.calls("POST", "/cc/seats/hold")[-1][3] == {"thread": T["chat"], "seat": "codex", "model": "gpt-6.1-sol"}
        assert row.locator("[data-seg=claude]").inner_text().replace(" · ", " ").startswith("Claude Opus")    # Claude keeps its model at rest
        _ss._type(page, "on sol now")
        sent = h.calls("POST", "/cc/chat")[-1][3]
        assert sent["reasoner"] == "codex" and sent["model"] == "gpt-6.1-sol"
        _shot(page, f"after-3-switched-{width}.png")

        # the other seats are one press away inside a list
        row.locator("[data-seg=codex]").click()
        page.locator("[data-seatboard][data-focus=codex] [data-seattab=claude]").click()
        page.locator("[data-seatboard][data-focus=claude]").wait_for(timeout=3000)
        page.keyboard.press("Escape")
        page.wait_for_timeout(200)

        # /model keeps working
        _ss._type(page, "/model haiku")
        assert row.locator("[data-seatpill]").inner_text().replace(" · ", " ").startswith("Claude Haiku")
        assert page.get_by_text("Now Claude · Haiku, for this thread.").count() == 1
        if width < 600:
            sw = page.evaluate("document.documentElement.scrollWidth")
            assert sw <= width + 1, f"horizontal overflow at {width}: {sw}"
        assert not errors, errors
        b.close()
