"""Ways of working on the home: the layout key `surfaces` and the home it renders (SURFACES-PICK-1).
Created 2026-11-13. No network, no reasoner.

    pytest tests/test_surfaces_pick.py -v
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "cc"))
import cc_catalog as C  # noqa: E402
import cc_layout as L  # noqa: E402

from tests.test_cc_bridge import _load  # noqa: E402
from tests.test_cc_layout import _node_json  # noqa: E402


# ---- the layout key ----

def test_default_is_every_surface():
    assert L.DEFAULT["surfaces"] is None
    assert L.validate({})["surfaces"] is None
    assert "home shows" not in L.summary({})


def test_surfaces_normalize_and_keep_the_conversation():
    lay = L.validate({"surfaces": ["terminal", "systems", "systems"]})
    assert lay["surfaces"] == ["chat", "systems", "terminal"]          # catalogue order, chat always in
    assert L.validate({"surfaces": []})["surfaces"] == ["chat"]
    assert L.validate({"surfaces": None})["surfaces"] is None
    assert L.summary({"surfaces": ["talkthrough"]}) == "home shows chat, talk-through"


@pytest.mark.parametrize("bad", [{"surfaces": "chat"}, {"surfaces": ["court"]}, {"surfaces": [1]}, {"surfaces": {"chat": True}}])
def test_surfaces_closed_list(bad):
    with pytest.raises(L.LayoutError):
        L.validate(bad)


def test_question_after_the_look_with_a_sentence_each():
    ids = [q["id"] for q in L.QUESTIONS]
    assert ids[-1] == "surfaces" and ids.index("surfaces") > ids.index("voice")
    q = L.QUESTIONS[-1]
    assert q["multi"] and [o[0] for o in q["options"]] == list(L.SURFACES)
    assert set(q["about"]) == set(L.SURFACES) and all(len(s.split()) >= 6 for s in q["about"].values())
    # generic words only: the template is public
    words = " ".join(w + " " + q["about"][k] for k, w in q["options"]).lower()
    for name in ("court", "telegram", "claude"):
        assert name not in words, name


def test_answers_marker_and_presets():
    assert L.from_answers({"surfaces": ["systems"]})["surfaces"] == ["chat", "systems"]
    assert L.validate_answers({"surfaces": ["terminal", "chat"]}) == {"surfaces": ["chat", "terminal"]}
    with pytest.raises(L.LayoutError):
        L.from_answers({"surfaces": ["nope"]})
    _, lay, err = L.parse_marker('ok <layout>{"preset": "owner", "answers": {"surfaces": ["decisions"]}}</layout>')
    assert err is None and lay["surfaces"] == ["chat", "decisions"]
    # defaults by person: a newcomer gets chat and talk-through, the owner everything
    assert L.from_answers({}, "member")["surfaces"] == ["chat", "talkthrough"]
    assert L.from_answers({}, "org")["surfaces"] == ["chat", "talkthrough"]
    assert L.from_answers({}, "owner")["surfaces"] is None
    # the answers a layout reproduces carry the list back
    lay = L.from_answers({"surfaces": ["phone", "sidepane"]})
    assert L.from_answers(C.layout_to_answers(lay))["surfaces"] == lay["surfaces"]


def test_interview_doc_names_every_surface_and_its_sentence():
    doc = (ROOT / "docs" / "personalize-interview.md").read_text()
    assert "| surfaces | Which ways of working" in doc
    for k, _w, about in L.SURFACE_LIST:
        assert f"| {k} | {about}" in doc, k


# ---- the bridge: the view carries the question, the pages, and saves the key ----

def test_bridge_view_pages_and_save(monkeypatch, tmp_path):
    m = _load(monkeypatch, tmp_path, with_key=False)
    monkeypatch.setenv("CC_PAGE_DECISIONS", str(tmp_path / "nowhere.html"))
    monkeypatch.setattr(m, "TAPE", m.cc_tape.Tape(tmp_path / "tape dir"))
    st, d = m._layout_api("GET", "/layout", None, {})
    assert st == 200 and d["pages"] == {}
    sq = next(q for q in d["questions"] if q["id"] == "surfaces")
    assert sq["about"]["talkthrough"] and sq["options"][0] == ["chat", "chat"]
    (tmp_path / "tape dir").mkdir()
    (tmp_path / "tape dir" / "index.html").write_text("<p>the old desk page</p>")
    assert m._layout_api("GET", "/layout", None, {})[1]["pages"] == {}      # no tape until the watcher writes index.json
    (tmp_path / "tape dir" / "index.json").write_text('{"memos": []}')
    d = m._layout_api("GET", "/layout", None, {})[1]
    assert d["pages"] == {"tape": "/tape"}                                    # the console's own page (TAPE-2)
    st, d = m._layout_api("POST", "/layout/save", {"layout": {**L.DEFAULT, "surfaces": ["systems"]}, "answers": {"surfaces": ["systems"]}}, {})
    assert st == 200 and d["layout"]["surfaces"] == ["chat", "systems"] and d["answers"]["surfaces"] == ["chat", "systems"]
    st, d = m._layout_api("POST", "/layout/save", {"layout": {"surfaces": ["court"]}}, {})
    assert st == 400 and "surfaces" in d["error"]
    # the interview may open the pick-list beside the conversation
    clean, pane = m._extract_pane("Pick here. <pane>/layout?step=surfaces</pane>")
    assert pane == {"route": "/layout?step=surfaces", "title": "Ways of working"} and clean == "Pick here."


def test_bridge_ink_page(monkeypatch, tmp_path):
    # INK-DOOR-1 (2026-12-09): the writing page is named in the owner's env and only as a /cc/page/ route
    m = _load(monkeypatch, tmp_path, with_key=False)
    monkeypatch.setenv("CC_PAGE_DECISIONS", str(tmp_path / "nowhere.html"))
    monkeypatch.setattr(m, "TAPE", m.cc_tape.Tape(tmp_path / "no tape"))
    monkeypatch.delenv("CC_PAGE_INK", raising=False)
    assert "ink" not in m._surface_pages()
    for ok in ("/cc/page/rooms/ink-paper/", "/cc/page/ink/", " /cc/page/rooms/ink-paper/ "):
        monkeypatch.setenv("CC_PAGE_INK", ok)
        assert m._surface_pages() == {"ink": ok.strip()}, ok
        assert m._layout_api("GET", "/layout", None, {})[1]["pages"]["ink"] == ok.strip()
    for bad in ("", "/cc/page/rooms/ink-paper", "/cc/page/../x/", "https://evil.example/cc/page/x/",
                "/cc/page/a/b/c/", "/cc/files/raw/home/x.html", "/cc/page/Rooms/", "/cc/page/x/?a=1", "/cc/page/x y/"):
        monkeypatch.setenv("CC_PAGE_INK", bad)
        assert "ink" not in m._surface_pages(), bad
    # the reasoner may answer "open ink" with the page as a pane
    clean, pane = m._extract_pane("Here. <pane>/cc/page/rooms/ink-paper/</pane>")
    assert pane == {"route": "/cc/page/rooms/ink-paper/", "title": "ink-paper"} and clean == "Here."
    for bad in ("/cc/page/../etc/", "/cc/page/x", "/cc/page/x/y/z/", "/cc/pages/x/"):
        assert m._extract_pane(f"no <pane>{bad}</pane>")[1] is None, bad


# ---- the home rendering: the page glue (ui/lib/layout.js) and the console page that uses it ----

def _home(layout, pages):
    return _node_json("const l=require('./layout.js');const lay=%s,pg=%s;"
                      "console.log(JSON.stringify({keys:l.SURFACE_KEYS,on:Object.fromEntries(l.SURFACE_KEYS.map(k=>[k,l.surfaceOn(lay,k)])),"
                      "buttons:l.homeButtons(lay,pg)}))" % (json.dumps(layout), json.dumps(pages)))


PAGES = {"decisions": "/cc/files/raw/x/decisions/index.html", "tape": "/tape"}


def test_js_list_matches_the_box():
    assert _home(None, {})["keys"] == list(L.SURFACES)


def test_home_stock_shows_everything():
    for lay in (None, L.DEFAULT):
        out = _home(lay, PAGES)
        assert all(out["on"].values())
        assert [b["id"] for b in out["buttons"]] == ["decisions", "systems", "wall", "talkthrough"]   # tape rides on talk-through; wall rides on systems (WALL-4)


def test_home_newcomer_pick():
    out = _home(L.from_answers({}, "member"), PAGES)
    assert {k for k, v in out["on"].items() if v} == {"chat", "talkthrough"}
    assert out["buttons"] == [{"id": "talkthrough", "label": "talk through", "route": PAGES["tape"]}]


def test_home_second_pick_and_missing_pages():
    lay = L.from_answers({"surfaces": ["decisions", "systems", "phone", "terminal"]})
    out = _home(lay, PAGES)
    assert [b["id"] for b in out["buttons"]] == ["decisions", "systems", "wall", "phone"]
    assert out["on"]["terminal"] and not out["on"]["sidepane"] and not out["on"]["thoughts"]
    # a brain without the desk pages shows only what has an address
    assert [b["id"] for b in _home(lay, {})["buttons"]] == ["systems", "wall"]
    # an unknown id from an old file is ignored, the conversation stays
    out = _home({"surfaces": ["nope"]}, PAGES)
    assert out["on"]["chat"] and out["buttons"] == []


def _ink(layout, pages):
    return _node_json("const l=require('./layout.js');console.log(JSON.stringify(l.inkButton(%s,%s)))"
                      % (json.dumps(layout), json.dumps(pages)))


def test_ink_button_beside_thoughts():
    ink = {**PAGES, "ink": "/cc/page/rooms/ink-paper/"}
    want = {"id": "ink", "label": "ink", "route": "/cc/page/rooms/ink-paper/"}
    assert _ink(None, ink) == want and _ink(L.DEFAULT, ink) == want
    assert _ink(None, PAGES) is None and _ink(None, {}) is None and _ink(None, None) is None     # no page named
    assert _ink(L.from_answers({"surfaces": ["systems"]}), ink) is None                           # thoughts off
    assert _ink(None, {"ink": "https://evil.example/"}) is None and _ink(None, {"ink": "/cc/page/x"}) is None
    # the header row stays as it was: ink is not one of its buttons
    assert [b["id"] for b in _home(None, ink)["buttons"]] == ["decisions", "systems", "wall", "talkthrough"]
    src = (ROOT / "ui" / "pages" / "cc.js").read_text()
    i, j = src.index("'thoughts: on' : 'just thoughts'"), src.index("inkButton(layoutBase, surfacePages)")
    assert 0 < j - i < 400 and "togglePaneRoute(ink.route, ink.label)" in src
    assert "b.route.startsWith('/cc/page/')" in src


def test_console_page_gates_each_surface():
    src = (ROOT / "ui" / "pages" / "cc.js").read_text()
    for k in ("terminal", "sidepane", "thoughts", "phone"):
        assert f"surfaceOn(layoutBase, '{k}')" in src, k
    assert "homeButtons(layoutBase, surfacePages)" in src
    assert re.search(r"d\.pages\) setSurfacePages\(d\.pages\)", src)
    lay_src = (ROOT / "ui" / "pages" / "layout.js").read_text()
    assert "step') === 'surfaces'" in lay_src and "<select" not in lay_src
