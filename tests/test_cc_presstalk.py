"""Press to talk and the "yours to do" dock (PRESS-TALK-1, 2026-12-03).

hbar, verbatim: "from now on I want to simply be able to press ... a word, whatever, some snippet, and it just straight
goes to 'About this' or the ask button equivalent. I don't want to highlight then press ask and then type it. I just
press and then talk about it." And: "things pop up that I gotta do and I can hide them ... telegram I can't interact".

Pins, without a browser (tests/browser/test_press_talk.py presses the real pages):
  - ui/lib/presstalk.js under node: the quoted phrase a press sits in, the span a press takes (quoted phrase, else the
    sentence), the About line, its place in the composer (replaced while untouched, else under what is there), wider
    and narrower moving it in place, "send as is" taking it back out, which quoted phrases are commands.
  - ui/lib/yours.js under node: one list from the five sources, each card with its full link and its presses; hide,
    prune, the count.
  - scripts/cc/cc_dashboard.py words(): the steward's "Waiting for his word" lines with their exact words.
  - the pages' wiring: bold and action phrases talk on a press and keep their card behind a chevron; the dock sits on
    /talk and /wall.

Run from repo root:
    pytest tests/test_cc_presstalk.py -v
"""
from __future__ import annotations

import json
import pathlib
import shutil
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
UI = ROOT / "ui"
sys.path.insert(0, str(ROOT / "scripts" / "cc"))
import cc_dashboard  # noqa: E402


def _node(script: str):
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=30, cwd=str(UI / "lib"))
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


TEXT = 'Next: say "push the site hygiene commits" and it goes. Another sentence here, with words.\nA “curly quoted” one.'


def test_a_press_takes_the_quoted_phrase_else_the_sentence():
    d = _node("const P = require('./presstalk'); const t = " + json.dumps(TEXT) + r""";
      const at = (w) => t.indexOf(w)
      const span = (w) => { const s = P.pressSpans(t, at(w)); return { all: s.lad.map(x => t.slice(x[0], x[1])), took: t.slice(...s.lad[s.level]) } }
      console.log(JSON.stringify({
        q: P.quotedAt(t, at('hygiene')) && t.slice(...P.quotedAt(t, at('hygiene'))),
        none: P.quotedAt(t, at('Another')),
        curly: t.slice(...P.quotedAt(t, at('curly'))),
        inQuote: span('hygiene'), plain: span('words'), word: span('Another'),
      }))""")
    assert d["q"] == "push the site hygiene commits"
    assert d["none"] is None
    assert d["curly"] == "curly quoted"
    assert d["inQuote"]["took"] == "push the site hygiene commits"
    assert d["inQuote"]["all"][1] == 'say "push the site hygiene commits" and it goes.'   # wider goes on from the phrase
    assert d["plain"]["took"] == "Another sentence here, with words."
    assert d["word"]["took"] == "Another sentence here, with words."


def test_about_line_and_its_place_in_the_composer():
    d = _node(r"""const P = require('./presstalk');
      const a = P.aboutLine('the court'), b = P.aboutLine('“push it”')
      console.log(JSON.stringify({
        a, b, long: P.aboutLine('x'.repeat(600)).length,
        empty: P.placeAbout('', '', a),
        replace: P.placeAbout(a, a, b),
        under: P.placeAbout('my own words', a, b),
        afterSpoken: P.placeAbout(a + 'and then this', a, b),
        swap: P.swapAbout('first\n' + a + 'and more', a, b),
        swapGone: P.swapAbout('typed over', a, b),
        drop1: P.dropAbout(a, a), drop2: P.dropAbout('mine\n' + a, a), drop3: P.dropAbout('nothing', a),
      }))""")
    assert d["a"] == 'About this: "the court" '
    assert d["b"] == 'About this: "push it" '            # the quote marks are not doubled
    assert d["long"] < 420
    assert d["empty"] == d["a"]
    assert d["replace"] == d["b"]                       # pressed again before anything was typed: one line
    assert d["under"] == 'my own words\nAbout this: "push it" '
    assert d["afterSpoken"].endswith('and then this\nAbout this: "push it" ')
    assert d["swap"] == 'first\nAbout this: "push it" and more'
    assert d["swapGone"] == 'typed over\nAbout this: "push it" '
    assert d["drop1"] == "" and d["drop2"] == "mine" and d["drop3"] == "nothing"


def test_which_quoted_phrases_are_commands():
    d = _node(r"""const P = require('./presstalk');
      console.log(JSON.stringify(['"push the site hygiene commits"', 'push systems/hbar.art/repos/site', '“merge thread-swap-1”',
        '"the court"', '"push what?"', '"' + 'go '.repeat(14) + '"', 'Update', ''].map(P.isCommand)))""")
    assert d == [True, True, True, False, False, False, True, False]


SRC = {
    "permits": [{"id": "p1", "summary": "Edit ops/x.md", "platform": "box", "method": "edit"}],
    "words": [{"repo": "systems/hbar.art/repos/site", "what": "1 commit(s): public site", "word": "push systems/hbar.art/repos/site"}],
    "actions": {"jobs": [{"id": "j1", "title": "PR-PASS-2", "status": "needs-you", "line": "pick one", "options": ["take A", "take B"]},
                         {"id": "j2", "title": "OSINT-1", "status": "blocked", "line": "no key", "options": []}],
                "next": [{"id": "1203-aaaaaa", "what": "rename the album", "why": "on his word"},
                         {"id": "1203-bbbbbb", "what": "tidy the logs", "why": "small"}]},
    "tasks": [{"id": 7, "text": "call the bank", "due": "2026-12-03T09:00:00Z", "done": False},
              {"id": 8, "text": "later thing", "due": "2026-12-20T09:00:00Z", "done": False},
              {"id": 9, "text": "no date", "due": None, "done": False},
              {"id": 10, "text": "done one", "due": "2026-12-03T09:00:00Z", "done": True}],
}


def test_dock_items_links_and_presses():
    d = _node("const Y = require('./yours'); const l = Y.items(" + json.dumps(SRC) + r""", 'https://console.example', Date.parse('2026-12-03T16:00:00Z'));
      const h = Y.hide(Y.hide([], l[0].key), l[0].key)
      console.log(JSON.stringify({ l, h, shown: Y.shown(l, h).length, badge: Y.badge(l, h), prune: Y.prune(['gone', l[1].key], l),
        store: Y.STORE, cap: Y.hide(Array.from({ length: 450 }, (_, i) => 'k' + i), 'last').length }))""")
    l = d["l"]
    assert [x["kind"] for x in l] == ["card", "word", "job", "job", "next", "task"]   # tidy-the-logs, later, undated, done: not his now
    assert all(x["link"].startswith("https://console.example/") for x in l)            # every card carries its full link
    assert l[0]["acts"] == [{"id": "allow", "label": "allow"}, {"id": "deny", "label": "deny"}]
    assert l[1]["acts"][0]["word"] == "push systems/hbar.art/repos/site"                  # the steward's exact word, sent as is
    assert l[1]["link"] == "https://console.example/cc/files/raw?path=ops%2Fsteward%2Fqueue.md"
    assert [a["word"] for a in l[2]["acts"]] == ["take A", "take B"] and l[3]["acts"][0]["id"] == "done"
    assert l[5]["text"] == "call the bank" and l[5]["sub"] == "past due"
    assert d["h"] == [l[0]["key"]] and d["shown"] == 5 and d["badge"] == 5
    assert d["prune"] == [l[1]["key"]]
    assert d["store"] == {"hidden": "cc.yours.hidden", "off": "cc.yours.off"}
    assert d["cap"] == 400


QUEUE = """# Steward queue, 2026-12-03 16:31Z

## Push stage this run

- world (main): pushed, 5 commit(s), GitHub tip a5cf9357c2

## Waiting for his word (never pushed by the steward)

- systems/hbar.art/repos/site: 1 commit(s): public site (PUBLIC SITES DO NOT AUTOPUSH, hbar 2026-11-24). Word: "push systems/hbar.art/repos/site"
- systems/hbar.legal/repos/notes: a5c849f Rocky call prep: leak check: 0 secret-shaped. Word: "cure a5c849f in systems/hbar.legal/repos/notes (the helper's leak gate refuses it as is)"
- a line without a word
- systems/x: something. Word: "a word with a "quote" inside"

## Other

- systems/y: not waiting. Word: "push systems/y"
"""


def test_steward_words(tmp_path):
    q = tmp_path / "ops" / "steward"
    q.mkdir(parents=True)
    (q / "queue.md").write_text(QUEUE)
    w = cc_dashboard.words(tmp_path)
    assert [x["word"] for x in w] == ["push systems/hbar.art/repos/site",
                                      "cure a5c849f in systems/hbar.legal/repos/notes (the helper's leak gate refuses it as is)"]
    assert w[0]["repo"] == "systems/hbar.art/repos/site" and w[0]["what"].startswith("1 commit(s): public site")
    assert cc_dashboard.words(None) == [] and cc_dashboard.words(tmp_path / "nowhere") == []
    assert cc_dashboard.view(tmp_path, [], [])["live"]["words"] == w


def test_pages_are_wired():
    cc = (UI / "pages" / "cc.js").read_text()
    wall = (UI / "pages" / "wall.js").read_text()
    # a bold phrase talks on its press; its card is behind the chevron; a quoted command offers send as is
    assert "card.setOpen(false); about.talk(txt)" in cc
    assert "<Chevron open={card.open} onClick={card.toggle}" in cc
    assert "isCommand(txt) && <SendAsIs text={unquote(txt)} />" in cc
    # an action phrase talks about its sentence
    assert "about.talk(ref.current.sentence || phrase)" in cc
    # a plain press takes pressSpans' span and talks; a tap on a point line no longer opens the slot (a hold does)
    assert "ccEmit('cc-about', { id: 0 }); talkAbout(spanRef.current.quote, again)" in cc
    assert "if (pt) { openLine(pt); return }" not in cc and "slotMic(openLine(pt))" in cc
    assert "if (!swap && canTalk && !transcribing && !listeningRef.current) startListening(nd)" in cc
    assert "window.addEventListener('cc-about', onAbout)" in cc and "window.addEventListener('cc-send-as-is', onAsIs)" in cc
    # the dock on both pages
    assert "<YoursDock top={68} phoneTop={84}" in cc and "<YoursDock bottom={0} onWord={(w) => onSend(CENTRE, w)} />" in wall   # CORNERS-1: the br stack lifts it over Ask hbar
