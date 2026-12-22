"""tests/browser/test_slash_list.py: the "/" list in the composer (SEATS-2, 2026-12-21).

hbar, verbatim: "we should surface Claude code to terminal offers such that it can be offered now here through the UI
similarly what is offered in codex and similarly in the ui of the apps of both?"

    Chromium (Playwright) -> the PANES-FIX-1 front through test_seat_switch.py's SeatHarness: /cc/commands answers
    with the real scripts/cc/cc_commands.py for the seat asked, /cc/seat-command, /cc/threads/effort and /plan are
    logged and answered, and the switchboard carries one Settings address (fal, a Qwen model) on the Any-model seat.

Checks, at 1440 and at 390:
  list     "/" opens the list for Claude: its own commands (/context, /compact), the console's (/new, /model) and a
           skill (/verify), each with its line; nothing native (no <select>).
  search   "/com" puts /compact first; "/summar" finds /compact by its line; Esc closes, a new "/" opens again.
  keys     ArrowDown moves the highlight; Enter on part of a command takes the highlighted one ("/compact "); Enter
           again runs it: POST /cc/seat-command {thread, text: "/compact"}, the seat's answer shows in the thread.
  effort   "/effort high": POST /cc/threads/effort, and "effort high" stands beside the seat at rest.
  per seat one press on Codex: "/" shows /effort but not /context or /verify; on the Any-model seat (fal · qwen) the
           list has neither /posture nor /effort nor /context.
No page error. With SL_SHOTS=<dir> the pages are saved there for the report (slash-open-1440.png is its first picture).

Run:  NOUS_CONSOLE_BUILD=<ui> /home/hands/.local/venvs/nous-browser/bin/python -m pytest tests/browser/test_slash_list.py -q
"""
from __future__ import annotations

import importlib.util as _ilu
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

_spec = _ilu.spec_from_file_location("sl_seat_switch", Path(__file__).with_name("test_seat_switch.py"))
_ss = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(_ss)
T, SeatHarness, SERVER_JS, BUILD, _ph = _ss.T, _ss.SeatHarness, _ss.SERVER_JS, _ss.BUILD, _ss._ph
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "cc"))
import cc_commands  # noqa: E402
import cc_general  # noqa: E402

SHOTS = os.environ.get("SL_SHOTS")
SKILLS = [{"name": "verify", "description": "Fact-check and triage anything hbar sends: a screenshot, link or claim."},
          {"name": "dataviz", "description": "Design guidance for any chart, graph or dashboard."}]
EP = cc_general.validate({"name": "fal", "base": "https://fal.run/openrouter/router/openai/v1", "auth": "key", "key": "sk-never-on-the-page",
                          "models": "qwen/qwen3-30b-a3b-instruct-2507", "tools": True})


class SlashHarness(SeatHarness):
    def cat(self):
        c = super().cat()
        for s in c["seats"]:
            if s["seat"] == "local":
                chips = cc_general.chips([EP])
                chips[0]["default"] = True
                for k in ("why", "step", "route"):
                    s.pop(k, None)
                s.update({"usable": True, "models": chips, "default_model": chips[0]["id"]})
        return c

    def cc(self, method, path, body):
        p = path.split("?", 1)[0]
        b = json.loads(body) if body else {}
        e = self.held.setdefault(T["chat"], {})
        if p in ("/cc/seat-command", "/cc/threads/effort", "/cc/threads/plan"):
            self.cc_log(method, path, b)
        if p == "/cc/commands":
            from urllib.parse import parse_qs, urlsplit
            seat = (parse_qs(urlsplit(path).query).get("seat") or ["claude"])[0]
            usage = {"used": 120_000, "window": 1_000_000} if seat == "claude" else None
            return 200, {"seat": seat, "items": cc_commands.catalog(seat, SKILLS), "rest": cc_commands.at_rest(e, seat, usage, 0)}
        if p == "/cc/seat-command":
            return 200, {"ok": True, "command": b["text"].split()[0][1:], "text": "Compacted: this thread goes on from a summary of itself."}
        if p == "/cc/threads/effort":
            cc_commands.hold_effort(e, b["seat"], b["level"])
            return 200, {"ok": True, "effort": (e.get("effort") or {}).get(b["seat"], "")}
        if p == "/cc/threads/plan":
            e["plan"] = bool(b.get("on"))
            return 200, {"ok": True, "plan": e["plan"]}
        return super().cc(method, path, body)


@pytest.fixture()
def harness():
    pytest.importorskip("playwright.sync_api", reason="python playwright not installed (browser tests)")
    if not SERVER_JS.exists():
        pytest.skip(f"no console build at {BUILD} (set NOUS_CONSOLE_BUILD after npm run build)")
    _ph.HEALTH_DELAY = 0
    root = Path(tempfile.mkdtemp(prefix="slash-list-"))
    h = SlashHarness(root).start()
    yield h
    h.stop()
    shutil.rmtree(root, ignore_errors=True)


def _shot(page, name):
    if SHOTS:
        Path(SHOTS).mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(Path(SHOTS) / name))


def _list(page):
    return page.locator("[data-slashlist]")


def _cmds(page):
    return [x.get_attribute("data-cmd") for x in _list(page).locator("[data-cmd]").all()]


def _logged(h, route):
    return [b for (_, _m, p, b) in list(h.log) if p.split("?", 1)[0] == route]


@pytest.mark.parametrize("width", [1440, 390])
def test_slash_list(harness, width):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b, page, errors = _ss._page(p, harness, width)
        box = _ss._box(page)

        # list: "/" opens what Claude offers, each with a line
        box.fill("/")
        _list(page).wait_for(timeout=5000)
        cs = _cmds(page)
        for c in ("/new", "/model", "/context", "/compact", "/effort", "/plan", "/verify"):
            assert c in cs, (c, cs)
        assert "Fact-check and triage" in _list(page).inner_text()
        assert page.locator("select").count() == 0
        page.wait_for_timeout(300)
        _shot(page, f"slash-open-{width}.png")

        # search
        box.fill("/com")
        page.wait_for_timeout(200)
        assert _cmds(page)[0] == "/compact"
        box.fill("/summar")
        page.wait_for_timeout(200)
        assert "/compact" in _cmds(page) and "/recap" in _cmds(page)
        _shot(page, f"slash-search-{width}.png")
        box.press("Escape")
        page.wait_for_timeout(200)
        assert _list(page).count() == 0
        box.fill("/")
        _list(page).wait_for(timeout=3000)

        # keys: down moves, Enter takes part of a command, Enter again runs it
        box.fill("/co")
        page.wait_for_timeout(200)
        first = _cmds(page)
        assert first[:2] == ["/context", "/compact"], first
        box.press("ArrowDown")
        page.wait_for_timeout(100)
        assert _list(page).locator('[aria-selected="true"]').get_attribute("data-cmd") == "/compact"
        box.press("Enter")
        page.wait_for_timeout(200)
        assert box.input_value() == "/compact "
        box.press("Enter")
        page.wait_for_timeout(900)
        sent = _logged(harness, "/cc/seat-command")
        assert sent and sent[-1] == {"thread": T["chat"], "text": "/compact"}, sent
        page.get_by_text("Compacted: this thread goes on from a summary of itself.").wait_for(timeout=5000)

        # effort: held on the thread, shown at rest
        _ss._type(page, "/effort high")
        eff = _logged(harness, "/cc/threads/effort")
        assert eff and eff[-1] == {"thread": T["chat"], "seat": "claude", "level": "high"}
        if width > 600:
            page.locator("[data-restwords]").wait_for(timeout=5000)
            rest = page.locator("[data-restwords]").inner_text()
            assert "12% context" in rest and "effort high" in rest, rest
            _shot(page, f"slash-rest-{width}.png")

        # per seat: Codex has effort but not Claude's own commands or skills
        if width > 600:   # SEATS-3: a press on the seat opens its own list; one press on a model switches
            page.locator('[data-seg="codex"]').click()
            page.locator("[data-seatboard][data-focus=codex] [data-modelrow]").first.click()
        else:
            _ss._type(page, "/model codex")
        page.wait_for_timeout(600)
        box.fill("/")
        _list(page).wait_for(timeout=5000)
        page.wait_for_timeout(400)
        cs = _cmds(page)
        assert "/effort" in cs and "/context" not in cs and "/verify" not in cs, cs
        box.press("Escape")

        # the Any-model seat (a Settings address): neither posture nor effort nor Claude's commands
        box.fill("")
        _ss._type(page, "/model qwen")
        page.get_by_text("Now Any model · fal · qwen3-30b-a3b-instruct-2507").wait_for(timeout=5000)
        box.fill("/")
        _list(page).wait_for(timeout=5000)
        page.wait_for_timeout(400)
        cs = _cmds(page)
        for c in ("/posture", "/effort", "/context", "/verify"):
            assert c not in cs, (c, cs)
        assert "/new" in cs and "/model" in cs
        assert "sk-never-on-the-page" not in page.content()
        _shot(page, f"slash-any-{width}.png")

        assert not errors, errors
        b.close()
