"""tests/browser/test_press_talk.py: press a word and talk about it; the "yours to do" dock (PRESS-TALK-1, 2026-12-03).

hbar, verbatim: "from now on I want to simply be able to press ... a word, whatever, some snippet, and it just straight
goes to 'About this' or the ask button equivalent. I don't want to highlight then press ask and then type it. I just
press and then talk about it." And: "things pop up that I gotta do and I can hide them ... telegram I can't interact".

    Chromium (Playwright) -> the PANES-FIX-1 front (test_panes_health.py's Harness, through test_line_talk.py's
    LineHarness): /cc/* from a fake bridge that logs every request, a fake SpeechRecognition that hears one phrase.

Checks:
  talk   one press on a word of a plain sentence: About this: "<the sentence>" in the composer, the cursor there,
         listening started (the heard words land after the line), nothing sent; wider moves the same line.
  talk   a press on a bold phrase: About this: "<it>", no card; the chevron after it opens the old card (go deeper,
         copy, what do you need from me, send an agent).
  talk   a press inside a quoted command ("push the site hygiene commits"): the phrase alone; "send as is" sends it as
         it is and takes the About line back out; a bold quoted command offers the same beside it.
  phone  at 390 a tap does the same.
  dock   /talk: the cards (card, word, report, next, task), each with its full link; a word's press sends the
         steward's exact word; x hides a card and it stays hidden after a reload; the dock folds to a count and
         stays folded. /wall: the same dock; a word goes to the central thread.
No page error in any of it. With PT1_SHOTS=<dir> the pages are saved there at 1440 and 390 for the report.

Run:  NOUS_CONSOLE_BUILD=<ui> /home/hands/.local/venvs/nous-browser/bin/python -m pytest tests/browser/test_press_talk.py -q
"""
from __future__ import annotations

import importlib.util as _ilu
import json
import os
import shutil
import tempfile
from pathlib import Path

import pytest

_spec = _ilu.spec_from_file_location("pt1_line_talk", Path(__file__).with_name("test_line_talk.py"))
_lt = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(_lt)
_ph, T, MIC, LineHarness = _lt._ph, _lt.T, _lt.MIC, _lt.LineHarness
SERVER_JS, BUILD, launch = _ph.SERVER_JS, _ph.BUILD, _ph.launch

SHOTS = os.environ.get("PT1_SHOTS")
ANSWER = ("## Where it stands\n\n"
          "- **The court:** three rulings wait\n"
          "- the trailer is cut to 40 s\n\n"
          "A plain sentence here, with some words to press. And another one after it.\n\n"
          "To ship it, say \"push the site hygiene commits\" when you are ready.\n\n"
          "The other word is **\"merge thread-swap-1\"** for the swap.\n")
_ph.API.update({f"/sessions/{T['chat']}/messages": {"messages": [{"role": "user", "content": "where are we"},
                                                                   {"role": "assistant", "content": ANSWER, "created_at": "2026-12-03T10:00:00Z"}]},
                "/tasks": {"tasks": [{"id": 7, "text": "call the bank about the transfer", "due": "2026-12-01T09:00:00Z", "done": False}]}})

WORDS = [{"repo": "systems/hbar.art/repos/site", "what": "1 commit(s): public site", "word": "push systems/hbar.art/repos/site"},
         {"repo": "systems/hbar.game/repos/site", "what": "branch game-4d-1 has no upstream", "word": "push systems/hbar.game/repos/site game-4d-1 first time"}]


class PressHarness(LineHarness):
    def cc(self, method, path, body):
        p = path.split("?", 1)[0]
        if p == "/cc/permits" and method == "GET":
            self.cc_log(method, path, body)
            return 200, {"pending": [{"id": "pm1", "status": "pending", "summary": "Write ops/calendar/events.jsonl", "platform": "box", "method": "edit"}], "writes": True, "auto": []}
        if p == "/cc/dashboard":
            self.cc_log(method, path, body)
            return 200, {"map": None, "world": True, "live": {"threads": [], "jobs": [], "pushes": [], "words": WORDS}}
        if p == "/cc/actions" and method == "GET":
            self.cc_log(method, path, body)
            return 200, {"next": [{"id": "1203-aaaaaa", "what": "rename the album to Orbit", "why": "on his word", "repo": "systems/hbar.music"}],
                         "next_box": True, "jobs": [{"id": "pr-pass-2", "title": "PR-PASS-2", "status": "needs-you", "line": "two ways to land it",
                                                     "options": ["take the short one", "take the long one"], "ended": 1}]}
        return super().cc(method, path, body)

    def cc_log(self, method, path, body):
        import time as _t
        with self.lock:
            self.log.append((_t.time(), method, path, json.loads(body) if body else None))


@pytest.fixture(scope="module")
def harness():
    pytest.importorskip("playwright.sync_api", reason="python playwright not installed (browser tests)")
    if not SERVER_JS.exists():
        pytest.skip(f"no console build at {BUILD} (set NOUS_CONSOLE_BUILD after npm run build)")
    _ph.HEALTH_DELAY = 0
    root = Path(tempfile.mkdtemp(prefix="press-talk-"))
    h = PressHarness(root).start()
    yield h
    h.stop()
    shutil.rmtree(root, ignore_errors=True)


def _page(p, h, path, width=1440, local=None, touch=False):
    b = launch(p)
    ctx = b.new_context(viewport={"width": width, "height": 900 if width > 600 else 844}, has_touch=touch, is_mobile=touch)
    ctx.add_init_script("try { if (!sessionStorage.getItem('__pt')) { localStorage.clear(); sessionStorage.setItem('__pt', '1');"
                        f" const s = {json.dumps(local or {})}; for (const k in s) localStorage.setItem(k, s[k]) }} }} catch (e) {{}}")
    ctx.add_init_script(MIC)
    page = ctx.new_page()
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(h.url + path)
    return b, page, errors


def _word(page, loc, word):
    """One press on `word` inside `loc` (its own box, from a Range)."""
    r = loc.evaluate("""(el, w) => { const tw = document.createTreeWalker(el, NodeFilter.SHOW_TEXT); let n
        while ((n = tw.nextNode())) { const i = n.nodeValue.indexOf(w); if (i >= 0) { const g = document.createRange(); g.setStart(n, i); g.setEnd(n, i + w.length)
          const q = g.getBoundingClientRect(); return { x: q.left + q.width / 2, y: q.top + q.height / 2 } } } return null }""", word)
    assert r, word
    page.mouse.click(r["x"], r["y"])


def _box(page):
    return page.locator("textarea[rows]").last


def _shot(page, name):
    if SHOTS:
        Path(SHOTS).mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(Path(SHOTS) / name))


def test_press_a_word_talks_about_it(harness):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b, page, errors = _page(p, harness, f"/talk?thread={T['chat']}", local={"cc.yours.off": "1"})
        para = page.locator("[data-bubble] p", has_text="A plain sentence")
        para.wait_for(timeout=20000)
        page.wait_for_timeout(600)
        n0 = len(harness.calls("POST", "/cc/chat"))
        _word(page, para, "words")
        page.wait_for_timeout(80)
        box = _box(page)
        assert box.input_value().startswith('About this: "A plain sentence here, with some words to press."')
        assert page.evaluate("document.activeElement && document.activeElement.tagName") == "TEXTAREA"
        assert page.evaluate("window.__sr") == 1                                        # listening at once
        page.wait_for_timeout(400)
        assert box.input_value() == 'About this: "A plain sentence here, with some words to press." take the first'
        _shot(page, "talk-press-1440.png")
        # wider: the same line moves, nothing new
        page.locator("[data-pickui] >> text=wider").click()
        page.wait_for_timeout(100)
        assert box.input_value().startswith('About this: "A plain sentence here, with some words to press. And another one after it."')
        page.keyboard.press("Escape")
        page.wait_for_timeout(1800)                                                     # the recogniser's run ends
        # a bold phrase: talks, no card; the chevron opens the old card
        box.fill("")
        page.locator("[data-bubble] strong", has_text="The court").click()
        page.wait_for_timeout(150)
        assert page.locator("[data-infocard]").count() == 0
        assert box.input_value().startswith('About this: "The court:"')
        chev = page.locator("[data-bubble] [data-pressui][aria-expanded]")
        assert chev.count() == 1
        chev.click()
        page.wait_for_timeout(150)
        card = page.locator("[data-infocard]")
        assert card.count() == 1
        for door in ("go deeper", "copy", "what do you need from me", "send an agent"):
            assert card.locator(f"text={door}").count() == 1, door
        _shot(page, "talk-chevron-card-1440.png")
        chev.click()
        page.wait_for_timeout(150)
        assert page.locator("[data-infocard]").count() == 0
        page.wait_for_timeout(1800)
        # a quoted command: the phrase alone; send as is
        box.fill("")
        q = page.locator("[data-bubble] p", has_text="To ship it")
        _word(page, q, "hygiene")
        page.wait_for_timeout(100)
        assert page.locator("[data-bubble] [data-pressui][aria-expanded]").count() == 0     # the bold door pressed before is disarmed
        assert box.input_value().startswith('About this: "push the site hygiene commits"')
        asis = page.locator("[data-pickui] >> text=send as is")
        assert asis.count() == 1
        _shot(page, "talk-quoted-1440.png")
        asis.click()
        page.wait_for_timeout(900)
        sent = harness.calls("POST", "/cc/chat")[n0:]
        assert [s[3]["message"] for s in sent] == ["push the site hygiene commits"], sent
        assert "About this" not in box.input_value()
        # a bold quoted command: send as is beside it
        page.wait_for_timeout(1500)
        page.locator("[data-bubble] strong", has_text="merge thread-swap-1").click()
        page.wait_for_timeout(150)
        chip = page.locator("[data-bubble] [data-pressui]", has_text="send as is")
        assert chip.count() == 1
        chip.click()
        page.wait_for_timeout(900)
        sent = harness.calls("POST", "/cc/chat")[n0:]
        assert sent[-1][3]["message"] == "merge thread-swap-1"
        assert not errors, errors
        b.close()


def test_phone_tap_talks(harness):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b, page, errors = _page(p, harness, f"/talk?thread={T['chat']}", width=390, touch=True)
        para = page.locator("[data-bubble] p", has_text="A plain sentence")
        para.wait_for(timeout=20000)
        page.wait_for_timeout(600)
        r = para.evaluate("""el => { const tw = document.createTreeWalker(el, NodeFilter.SHOW_TEXT); const n = tw.nextNode(); const i = n.nodeValue.indexOf('words')
            const g = document.createRange(); g.setStart(n, i); g.setEnd(n, i + 5); const q = g.getBoundingClientRect(); return { x: q.left + 4, y: q.top + q.height / 2 } }""")
        page.touchscreen.tap(r["x"], r["y"])
        page.wait_for_timeout(300)
        assert _box(page).input_value().startswith('About this: "A plain sentence here, with some words to press."')
        # the dock opens folded on a phone: the count only
        pill = page.locator(".yd .yd-pill")
        assert pill.count() == 1 and page.locator(".yd .yd-card").count() == 0
        _shot(page, "talk-press-390.png")
        pill.tap()
        page.wait_for_timeout(200)
        assert page.locator(".yd .yd-card").count() >= 5
        _shot(page, "talk-dock-390.png")
        assert not errors, errors
        b.close()


def test_dock_on_talk_and_wall(harness):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b, page, errors = _page(p, harness, f"/talk?thread={T['chat']}")
        page.locator(".yd .yd-card").first.wait_for(timeout=20000)
        cards = page.locator(".yd .yd-card")
        kinds = [cards.nth(i).get_attribute("data-kind") for i in range(cards.count())]
        assert kinds == ["card", "word", "word", "job", "next", "task"], kinds
        for i in range(cards.count()):
            href = cards.nth(i).locator(".yd-link").get_attribute("href")
            assert href.startswith(harness.url + "/"), href                           # the full link, shown and pressable
            assert cards.nth(i).locator(".yd-link").inner_text() == href
        assert page.locator(".yd .yd-pill b").inner_text() == "6"
        _shot(page, "talk-dock-1440.png")
        n0 = len(harness.calls("POST", "/cc/chat"))
        cards.nth(1).locator(".yd-act").click()                                          # the word, sent as the steward wrote it
        page.wait_for_timeout(900)
        sent = harness.calls("POST", "/cc/chat")[n0:]
        assert [s[3]["message"] for s in sent] == ["push systems/hbar.art/repos/site"], sent
        # a report's option rules through the bridge's door
        page.locator(".yd .yd-card[data-kind=job] .yd-act", has_text="take the short one").click()
        page.wait_for_timeout(400)
        rule = harness.calls("POST", "/cc/actions/job")
        assert rule and rule[-1][3] == {"id": "pr-pass-2", "act": "rule", "choice": "take the short one"}
        # hide one card: 5 left, still hidden after a reload
        page.locator(".yd .yd-card[data-kind=task] .yd-x").click()
        page.wait_for_timeout(150)
        assert page.locator(".yd .yd-card").count() == 5 and page.locator(".yd .yd-pill b").inner_text() == "5"
        page.reload()
        page.locator(".yd .yd-card").first.wait_for(timeout=20000)
        assert page.locator(".yd .yd-card[data-kind=task]").count() == 0
        # fold the dock: the count only; still folded after a reload
        page.locator(".yd .yd-pill").click()
        page.wait_for_timeout(150)
        assert page.locator(".yd .yd-card").count() == 0 and page.locator(".yd .yd-pill b").inner_text() == "5"
        page.reload()
        page.locator(".yd .yd-pill").wait_for(timeout=20000)
        page.wait_for_timeout(500)
        assert page.locator(".yd .yd-card").count() == 0
        assert not errors, errors
        b.close()

        b, page, errors = _page(p, harness, "/wall")
        page.locator(".yd .yd-card").first.wait_for(timeout=20000)
        page.wait_for_timeout(500)
        _shot(page, "wall-dock-1440.png")
        n0 = len(harness.calls("POST", "/cc/threads/"))
        page.locator(".yd .yd-card[data-kind=word] .yd-act").first.click()
        page.wait_for_timeout(900)
        said = [c for c in harness.calls("POST", "/cc/threads/")[n0:] if c[2].endswith("/say")]
        assert said and said[-1][3]["message"] == "push systems/hbar.art/repos/site" and T["world"] in said[-1][2], said
        assert not errors, errors
        b.close()
        b, page, errors = _page(p, harness, "/wall", width=390, touch=True)
        page.locator(".yd .yd-pill").wait_for(timeout=20000)
        page.wait_for_timeout(500)
        _shot(page, "wall-dock-390.png")
        assert not errors, errors
        b.close()
