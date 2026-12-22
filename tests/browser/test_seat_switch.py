"""tests/browser/test_seat_switch.py: the switchboard in the composer (SEAT-SWITCH-1, 2026-12-21).

hbar, verbatim: "it's not that easy to switch seats in my opinion to an open model or even codex next to it and other
details, for example if I type in "/model" and provide you with one. I don't think it's so easy to switch to some
specific."

    Chromium (Playwright) -> the PANES-FIX-1 front (test_panes_health.py's Harness, through test_line_talk.py's
    LineHarness): /cc/* from a fake bridge that answers /cc/seats, /cc/seats/match and /cc/seats/hold with the real
    scripts/cc/cc_seats.py over hbar's measured facts (Claude on fable, Codex signed in and gated, no open model set,
    the stack's Ollama answering with three small models), and logs every request.

Checks, at 1440 and at 390:
  codex   one press on "Codex" in the composer row: the row reads "Codex", the thread is held on Codex
          (POST /cc/seats/hold), the next message goes with reasoner codex, the answer says "Codex · <model>".
  open    one press on the faded "Open": the list opens with the open-model seat faded, its one step (the exact command)
          and the place it is taken (/terminal); nothing switches.
  model   "/model sol" + Enter: one line "Now Codex · GPT-6.1-Sol, for this thread.", held, sent with that model;
          "/model" alone opens the same list; "/model gtp6" answers with the nearest names, nothing switches.
  chips   in the list, one press on "Opus" switches to Claude Opus and closes the list. No native select anywhere.
No page error. With SS1_SHOTS=<dir> the pages are saved there for the report.

Run:  NOUS_CONSOLE_BUILD=<ui> /home/hands/.local/venvs/nous-browser/bin/python -m pytest tests/browser/test_seat_switch.py -q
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

_spec = _ilu.spec_from_file_location("ss1_line_talk", Path(__file__).with_name("test_line_talk.py"))
_lt = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(_lt)
_ph, T, LineHarness = _lt._ph, _lt.T, _lt.LineHarness
SERVER_JS, BUILD, launch = _ph.SERVER_JS, _ph.BUILD, _ph.launch
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "cc"))
import cc_seats  # noqa: E402

SHOTS = os.environ.get("SS1_SHOTS")
CODEX_LIST = [("gpt-6.1-terra", "GPT-6.1 Terra"), ("gpt-6.1-sol", "GPT-6.1-Sol"), ("gpt-6-astra", "GPT-6-Astra"),
              ("gpt-6-sol", "GPT-6-Sol"), ("gpt-6-luna", "GPT-6-Luna"), ("gpt-5.6-luna", "GPT-5.6-Luna")]
HERE = ["llama3.2:3b", "llama3.2:1b", "qwen2.5:1.5b-instruct-q4_K_M"]
CODEX = {"installed": True, "signedIn": True, "method": "chatgpt", "mode": "gated", "label": "Codex (gated)"}
LOCAL = {"configured": False, "reachable": None, "model": None, "host": None, "mode": "read-only", "label": "Local (read-only)",
         "engine": "codex", "private": False, "chosen": False, "line": "local model: no endpoint configured"}


class SeatHarness(LineHarness):
    def __init__(self, root):
        super().__init__(root)
        self.held: dict = {}            # thread -> {"reasoner", "models"}

    def health(self) -> dict:
        return {**super().health(), "box": True, "posture": "auto", "model": "fable", "codex": CODEX, "local": LOCAL,
                "reasoners": ["claude", "codex", "local"]}

    def cat(self):
        return cc_seats.catalog(claude_in=True, claude_default="fable", codex=CODEX, codex_list=CODEX_LIST, codex_default="gpt-6.1-terra",
                                local=LOCAL, local_list=[], ollama_here=HERE)

    def cc(self, method, path, body):
        p = path.split("?", 1)[0]
        b = json.loads(body) if body else {}
        if p in ("/cc/seats", "/cc/seats/match", "/cc/seats/hold", "/cc/threads", "/cc/chat"):
            self.cc_log(method, path, b)
        if p == "/cc/seats":
            return 200, self.cat()
        if p == "/cc/seats/match":
            return 200, cc_seats.match(b.get("q", ""), self.cat(), b.get("seat") or "claude")
        if p == "/cc/seats/hold":
            e = self.held.setdefault(b["thread"], {})
            cc_seats.hold(e, b["seat"], b.get("model", ""))
            return 200, {"ok": True, "thread": {"brain": b["thread"], **e}, "label": cc_seats.label(b["seat"], b.get("model", ""), self.cat())}
        if p == "/cc/threads":
            th = {"brain": T["chat"], "claude": None, "title": "CC: where are we", "started": "2026-11-25T09:00:00Z", "last": "2026-11-25T10:00:00Z",
                  **self.held.get(T["chat"], {})}
            return 200, {"threads": [th], "archived_count": 0}
        if p == "/cc/chat":
            e = self.held.get(T["chat"], {})
            seat = b.get("reasoner") or e.get("reasoner") or "claude"
            model = b["model"] if "model" in b else (e.get("models") or {}).get(seat, "")
            ran = model or {"claude": "claude-fable-5-2", "codex": "gpt-6.1-terra"}.get(seat, seat)
            return 200, {"reply": f"answered on {seat}", "thread": T["chat"], "reasoner": seat, "ms": 1200, "error": False,
                         "meta": {"model": ran, "in": 10, "out": 5}}
        return super().cc(method, path, body)

    def cc_log(self, method, path, b):
        import time as _t
        with self.lock:
            self.log.append((_t.time(), method, path, b))


@pytest.fixture()
def harness():
    pytest.importorskip("playwright.sync_api", reason="python playwright not installed (browser tests)")
    if not SERVER_JS.exists():
        pytest.skip(f"no console build at {BUILD} (set NOUS_CONSOLE_BUILD after npm run build)")
    _ph.HEALTH_DELAY = 0
    root = Path(tempfile.mkdtemp(prefix="seat-switch-"))
    h = SeatHarness(root).start()
    yield h
    h.stop()
    shutil.rmtree(root, ignore_errors=True)


def _page(p, h, width):
    b = launch(p)
    ctx = b.new_context(viewport={"width": width, "height": 900 if width > 600 else 844})
    ctx.add_init_script("try { if (!sessionStorage.getItem('__ss')) { localStorage.clear(); sessionStorage.setItem('__ss', '1');"
                        " localStorage.setItem('cc.yours.off', '1') } } catch (e) {}")
    page = ctx.new_page()
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(h.url + f"/talk?thread={T['chat']}")
    page.locator("[data-seatrow]").wait_for(timeout=20000)
    page.wait_for_timeout(500)
    return b, page, errors


def _shot(page, name):
    if SHOTS:
        Path(SHOTS).mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(Path(SHOTS) / name))


def _box(page):
    return page.locator("textarea[rows]").last


def _type(page, text):
    box = _box(page)
    box.fill(text)
    box.press("Enter")
    page.wait_for_timeout(700)


@pytest.mark.parametrize("width", [1440, 390])
def test_three_switches_one_action_each(harness, width):
    from playwright.sync_api import sync_playwright
    h = harness
    with sync_playwright() as p:
        b, page, errors = _page(p, h, width)
        row = page.locator("[data-seatrow]")
        assert row.locator("[data-seatpill]").inner_text().replace(" · ", " ").startswith("Claude Fable")     # at rest: seat and model
        assert page.locator("select").count() == 0
        _shot(page, f"after-0-rest-{width}.png")

        # 1. main seat to Codex: since SEATS-3 a press on the seat opens Codex's own list, one press on a model switches
        row.locator("[data-seg=codex]").click()
        page.locator("[data-seatboard][data-focus=codex]").wait_for(timeout=3000)
        page.locator("[data-seatboard] [data-modelrow='gpt-6.1-terra']").click()
        page.wait_for_timeout(400)
        assert row.locator("[data-seatpill]").inner_text().replace(" · ", " ").startswith("Codex")
        holds = h.calls("POST", "/cc/seats/hold")
        assert holds and holds[-1][3] == {"thread": T["chat"], "seat": "codex", "model": ""}   # the default row: the seat's default
        _type(page, "hello codex")
        sent = h.calls("POST", "/cc/chat")[-1][3]
        assert sent["reasoner"] == "codex" and sent["model"] == "" and sent["message"] == "hello codex"
        page.locator("[data-answeredby]").last.wait_for(timeout=5000)
        assert page.locator("[data-answeredby]").last.inner_text().strip() == "· Codex · gpt-6.1-terra"
        _shot(page, f"after-1-codex-{width}.png")

        # 2. main seat to an open model: one press; faded, so the list opens with the one step and its place
        assert row.locator("[data-seg=local]").get_attribute("data-usable") == "0"
        row.locator("[data-seg=local]").click()
        board = page.locator("[data-seatboard]")
        board.wait_for(timeout=3000)
        lo = board.locator("[data-seat=local]")
        assert lo.get_attribute("data-usable") == "0"
        t = lo.inner_text()
        assert "printf 1 | bash scripts/cc/set-env.sh CC_PRIVATE && sudo systemctl restart cc-bridge" in t and "open /terminal" in t
        assert row.locator("[data-seatpill]").inner_text().replace(" · ", " ").startswith("Codex")                # nothing switched
        _shot(page, f"after-2-open-{width}.png")
        page.keyboard.press("Escape")
        page.wait_for_timeout(200)
        assert page.locator("[data-seatboard]").count() == 0

        # 3. one model to another by typing: /model sol
        _type(page, "/model sol")
        assert row.locator("[data-seatpill]").inner_text().replace(" · ", " ").startswith("Codex GPT-6.1-Sol")
        assert page.get_by_text("Now Codex · GPT-6.1-Sol, for this thread.").count() == 1
        assert h.calls("POST", "/cc/seats/hold")[-1][3] == {"thread": T["chat"], "seat": "codex", "model": "gpt-6.1-sol"}
        _shot(page, f"after-3-model-{width}.png")
        _type(page, "and now")
        sent = h.calls("POST", "/cc/chat")[-1][3]
        assert sent["reasoner"] == "codex" and sent["model"] == "gpt-6.1-sol"

        # /model alone opens the list; a chip there switches in one press and closes it
        _type(page, "/model")
        board = page.locator("[data-seatboard]")
        board.wait_for(timeout=3000)
        assert board.locator("[data-seat]").first.get_attribute("data-seat") == "claude"     # no seat pressed: the list's own order
        assert board.locator("[data-seat=claude] [data-seatchip]").count() == 4
        assert board.locator("[data-seat=codex] [aria-pressed=true]").get_attribute("data-modelrow") == "gpt-6.1-sol"
        _shot(page, f"after-4-list-{width}.png")
        board.locator("[data-seat=claude] [data-seatchip]", has_text="Opus").click()
        page.wait_for_timeout(300)
        assert page.locator("[data-seatboard]").count() == 0
        assert row.locator("[data-seatpill]").inner_text().replace(" · ", " ").startswith("Claude Opus")
        assert h.calls("POST", "/cc/seats/hold")[-1][3] == {"thread": T["chat"], "seat": "claude", "model": "opus"}

        # an unknown name: the nearest, never silent, nothing switched
        _type(page, "/model gtp6")
        board = page.locator("[data-seatboard]")
        board.wait_for(timeout=3000)
        assert "No model called 'gtp6' here. Nearest: Codex · GPT-6" in board.inner_text()
        assert row.locator("[data-seatpill]").inner_text().replace(" · ", " ").startswith("Claude Opus")
        _shot(page, f"after-5-unknown-{width}.png")

        # /model open: the open-model seat cannot answer yet; the list opens with it first and its step, nothing switched
        page.keyboard.press("Escape")
        page.wait_for_timeout(200)
        _type(page, "/model open")
        board = page.locator("[data-seatboard]")
        board.wait_for(timeout=3000)
        assert "Any model cannot answer here yet: no open model is set for this brain." in board.inner_text()
        assert board.locator("[data-seat]").first.get_attribute("data-seat") == "local"
        assert "set-env.sh CC_PRIVATE" in board.locator("[data-seat=local] [data-step]").inner_text()
        assert row.locator("[data-seatpill]").inner_text().replace(" · ", " ").startswith("Claude Opus")

        # back to Codex: its list opens on the model this thread holds there; one press on it switches
        page.keyboard.press("Escape")
        page.wait_for_timeout(200)
        assert "GPT-6.1-Sol" in row.locator("[data-seg=codex]").inner_text()          # at rest, the held model shows
        row.locator("[data-seg=codex]").click()
        board = page.locator("[data-seatboard][data-focus=codex]")
        board.wait_for(timeout=3000)
        board.locator("[data-modelrow='gpt-6.1-sol']").click()
        page.wait_for_timeout(500)
        assert row.locator("[data-seatpill]").inner_text().replace(" · ", " ").startswith("Codex GPT-6.1-Sol")
        if width < 600:
            sw = page.evaluate("document.documentElement.scrollWidth")
            assert sw <= width + 1, f"horizontal overflow at {width}: {sw}"
        assert not errors, errors
        b.close()
