"""tests/browser/test_models1.py: open models in the seat list, the start card, the plain refusal (MODELS-1, 2026-12-22).

hbar 2026-12-21: "I want to see open source available for ease of switching to various models ... the selection should
have a pop-up that says would you like to spin up a server with quick small card with the conditions and if persons
presses, 'da' ; oh, it says issue with the selected model alone it may not exist."

    Chromium (Playwright) -> the console build, /cc/* from test_seats_models.py's fake bridge, its catalog now carrying
    the box's open models (cc_open over the shape of hbar's own file: gpt-oss 120B and Qwen3 Coder 30B on an H100 at
    the measured USD 4.39/h, idle stop 20 min). /cc/open/card is the real cc_open.card; /cc/open/start only records.

Checks, at 1440 and 390:
  list     /model alone: an "Open models" section under the seats, each model with its GPU, price and licence.
  card     a press on an open model that is not running opens its card: what starts, the price per hour, how it stops,
           where the data stays, "Da, start it" and "No". No starts nothing; Da posts {id, yes: true, thread} once.
  typed    "/model qwen coder" opens Qwen's card the same way.
  refused  a turn the CLI refused shows one plain line ("That model is not available on this seat."), never the CLI's
           words, and the seat's list opens with "Pick a model that answers here:".
No horizontal overflow at 390, no page error, no native select. MODELS1_SHOTS=<dir> saves the pages.

Run:  NOUS_CONSOLE_BUILD=<ui> /home/hands/.local/venvs/nous-browser/bin/python -m pytest tests/browser/test_models1.py -q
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

_spec = _ilu.spec_from_file_location("m1_seats_models", Path(__file__).with_name("test_seats_models.py"))
_sm = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(_sm)
_ss, T, SERVER_JS, BUILD, _ph = _sm._ss, _sm.T, _sm.SERVER_JS, _sm.BUILD, _sm._ph
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "cc"))
import cc_open  # noqa: E402

SHOTS = os.environ.get("MODELS1_SHOTS")
CONF = {"idle_minutes": 20, "models": [
    {"id": "gpt-oss-120b", "label": "gpt-oss 120B", "licence": "Apache-2.0", "line": "large open model, strong at code and tools",
     "profile": "seat", "gpu": "1x H100 80GB", "usd_per_hour": 4.39, "price_from": "RunPod secure cloud, measured 2026-11-29",
     "start_minutes": 15, "cap_minutes": 240},
    {"id": "qwen3-coder-30b", "label": "Qwen3 Coder 30B", "licence": "Apache-2.0", "line": "open coding model, fast",
     "profile": "seat", "pull": "Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8", "served": "qwen3-coder-30b", "gpu": "1x H100 80GB",
     "usd_per_hour": 4.39, "price_from": "RunPod secure cloud, measured 2026-11-29", "start_minutes": 12, "cap_minutes": 180},
]}


class OpenHarness(_sm.ModelsHarness):
    def __init__(self, root):
        super().__init__(root)
        f = Path(root) / "open-models.json"
        f.write_text(json.dumps(CONF))
        self.conf = cc_open.load(f)

    def cat(self):
        c = super().cat()
        return dict(c, open=cc_open.listing(self.conf, set(), None))

    def cc(self, method, path, body):
        p = path.split("?", 1)[0]
        b = json.loads(body) if body else {}
        if p in ("/cc/open/card", "/cc/open/start"):
            self.cc_log(method, path, b)
        if p == "/cc/open/card":
            m = cc_open.find(self.conf, b.get("id", ""))
            return (200, cc_open.card(m, self.conf, True)) if m else (404, {"ok": False, "error": "no such open model"})
        if p == "/cc/open/start":
            m = cc_open.find(self.conf, b.get("id", ""))
            if b.get("yes") is not True or not m:
                return 400, {"ok": False, "error": "nothing starts without the Da press"}
            return 200, {"ok": True, "sitting": {"id": m["id"], "state": "starting"},
                         "line": f"Starting {m['label']} on {m['gpu']}; ready in about {m['start_minutes']} min. It stops itself after 20 idle minutes."}
        if p == "/cc/chat" and b.get("message") == "use the broken one":
            self.cc_log(method, path, b)
            return 200, {"reply": cc_open.NOT_AVAILABLE, "thread": T["chat"], "reasoner": "claude", "ms": 900, "error": True,
                         "model_refused": True, "seat_model": "", "meta": {"model": "claude-opus-4-1"}}
        return super().cc(method, path, body)


@pytest.fixture()
def harness():
    pytest.importorskip("playwright.sync_api", reason="python playwright not installed (browser tests)")
    if not SERVER_JS.exists():
        pytest.skip(f"no console build at {BUILD} (set NOUS_CONSOLE_BUILD after npm run build)")
    _ph.HEALTH_DELAY = 0
    root = Path(tempfile.mkdtemp(prefix="models-1-"))
    h = OpenHarness(root).start()
    yield h
    h.stop()
    shutil.rmtree(root, ignore_errors=True)


def _shot(page, name, el=None):
    if SHOTS:
        Path(SHOTS).mkdir(parents=True, exist_ok=True)
        (el or page).screenshot(path=str(Path(SHOTS) / name))


@pytest.mark.parametrize("width", [1440, 390])
def test_open_models_card_and_plain_refusal(harness, width):
    from playwright.sync_api import sync_playwright
    h = harness
    with sync_playwright() as p:
        b, page, errors = _ss._page(p, h, width)
        row = page.locator("[data-seatrow]")
        assert page.locator("select").count() == 0

        # list: /model alone shows the open models under the seats
        _ss._type(page, "/model")
        board = page.locator("[data-seatboard]")
        board.wait_for(timeout=3000)
        op = board.locator("[data-seat=open]")
        op.wait_for(timeout=3000)
        t = op.inner_text()
        assert "Open models" in t and "gpt-oss 120B" in t and "Qwen3 Coder 30B" in t
        assert "1x H100 80GB, about USD 4.39/h" in t and "Apache 2.0" in t
        _shot(page, f"1-list-{width}.png")

        # card: a press on an open model that is not running; No starts nothing
        op.locator("[data-modelrow='gpt-oss-120b']").click()
        card = page.locator("[data-opencard='gpt-oss-120b']")
        card.wait_for(timeout=3000)
        page.locator("[data-opencard] [data-da]").wait_for(timeout=3000)
        ct = card.inner_text()
        assert "Start gpt-oss 120B on a GPU?" in ct
        assert "1x H100 80GB, rented for this sitting; ready in about 15 min" in ct
        assert "about USD 4.39 per hour (RunPod secure cloud, measured 2026-11-29)" in ct
        assert "stops itself after 20 idle minutes, at 240 min at the latest" in ct
        assert "memory and files stay on this box" in ct
        assert card.locator("[data-da]").inner_text() == "Da, start it" and card.locator("[data-no]").inner_text() == "No"
        page.wait_for_timeout(200)
        vh = page.viewport_size["height"]
        for sel in ("[data-da]", "[data-no]"):   # the two presses are on screen without scrolling, phone included
            bb = card.locator(sel).bounding_box()
            assert bb and 0 <= bb["y"] and bb["y"] + bb["height"] <= vh, (sel, bb, vh)
            inner = page.evaluate("(s) => { const e = document.querySelector('[data-opencard] ' + s); const b = document.querySelector('[data-seatboard]').getBoundingClientRect(); const r = e.getBoundingClientRect(); return r.top >= b.top - 1 && r.bottom <= b.bottom + 1 }", sel)
            assert inner, f"{sel} hidden inside the list's scroll"
        _shot(page, f"2-card-{width}.png")
        _shot(page, f"2-card-only-{width}.png", el=card)
        card.locator("[data-no]").click()
        page.wait_for_timeout(200)
        assert page.locator("[data-opencard]").count() == 0 and not h.calls("POST", "/cc/open/start")
        assert row.locator("[data-seatpill]").inner_text().replace(" · ", " ").startswith("Claude Fable")   # nothing switched

        # Da: one start, with the yes and this thread
        op.locator("[data-modelrow='gpt-oss-120b']").click()
        page.locator("[data-opencard] [data-da]").wait_for(timeout=3000)
        page.locator("[data-opencard] [data-da]").click()
        page.locator("[data-opensaid]").wait_for(timeout=3000)
        starts = h.calls("POST", "/cc/open/start")
        assert len(starts) == 1 and starts[0][3] == {"id": "gpt-oss-120b", "yes": True, "thread": T["chat"]}
        assert page.locator("[data-opensaid]").inner_text().startswith("Starting gpt-oss 120B on 1x H100 80GB")
        _shot(page, f"3-da-{width}.png")
        page.keyboard.press("Escape")
        page.wait_for_timeout(200)

        # typed: /model qwen coder opens Qwen's card
        _ss._type(page, "/model qwen coder")
        page.locator("[data-opencard='qwen3-coder-30b']").wait_for(timeout=3000)
        page.keyboard.press("Escape")
        page.wait_for_timeout(200)

        # refused: one plain line, the list opens
        _ss._type(page, "use the broken one")
        page.get_by_text(cc_open.NOT_AVAILABLE).first.wait_for(timeout=5000)
        body = page.inner_text("body")
        assert "issue with the selected model" not in body and "--model" not in body
        board = page.locator("[data-seatboard]")
        board.wait_for(timeout=3000)
        assert "Pick a model that answers here:" in board.inner_text()
        _shot(page, f"4-refused-{width}.png")
        if width < 600:
            sw = page.evaluate("document.documentElement.scrollWidth")
            assert sw <= width + 1, f"horizontal overflow at {width}: {sw}"
        assert not errors, errors
        b.close()
