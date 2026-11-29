"""A cut line of the wall unfolds (WALL-LINE-1, 2026-11-29).

hbar, on the science body's line cut after two lines ("Next: task 19b8e23149a9: do: start paper trading 12-08..."):
"it would be nice to click on this and see the next full description".

Pins: cc_systems._line carries `full` (the whole text) only when its phrase was cut and `id` only when the line stands
for a job or a next row; board() puts both on job and next lines; now_item(world, sid, text) finds the open.tsv row a
card's Now line quotes (live rows first, at least NOW_KEY_MIN characters of its first words, links kept only when
https or a console route, a task says `due`); the bridge sets `now_item` on a tile whose card has a Now line and it
survives the slim board; ui/lib/wall.js under node (isCut, whenText, unfoldOf for the Now line, a running job and a
plain line); and the pages' wiring (WallUnfold on the orbit's now-line and live line, the grid's line, the skeleton).
The browser half is tests/browser/test_wall_line.py.

Run from repo root:
    pytest tests/test_cc_wall_line.py -v
"""
from __future__ import annotations

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "scripts" / "cc"))
import cc_systems as C  # noqa: E402
import test_cc_wall as WL  # noqa: E402
import test_cc_wall_depth as WD  # noqa: E402

HEAD = "rank\tkind\tid\tstate\twhen\twhat\tplaced\tlink\task\n"
NEXT_WHAT = ("task 19b8e23149a9: do: start paper trading 12-08 unasked (no money); the real-money step comes back as "
             "its own ask later")
NOW = "Next: task 19b8e23149a9: do: start paper trading 12-08 unasked (no money); 30 open (tasks, next rows and court, each once)."
ASK = "https://console.example/talk?ask=hbar.science%3A%20continue%20next%201128-402d6b"


def _world(tmp_path, rows: str, sid="hbar.science"):
    d = tmp_path / "ops" / "systems" / sid
    d.mkdir(parents=True, exist_ok=True)
    (d / "open.tsv").write_text(HEAD + rows)
    return tmp_path


def test_line_carries_full_only_when_cut_and_its_id():
    short = C._line("the trailer is cut", "/x", "jobs", 1, "")
    assert short["text"] == "the trailer is cut" and "full" not in short and "id" not in short
    long = C._line("CC: WALL-LINE-1: a press on a cut line of the wall shows all of it with its link", "/x", "jobs", 3, "", True, "J17")
    assert long["text"].endswith("...") and long["id"] == "J17"
    assert long["full"] == "WALL-LINE-1: a press on a cut line of the wall shows all of it with its link"
    huge = C._line("word " * 1000, "", "tasks", 1, "")
    assert len(huge["full"]) <= C.FULL_MAX


def test_board_puts_ids_on_job_and_next_lines(tmp_path):
    (tmp_path / "registry").mkdir()
    (tmp_path / "registry" / "systems.json").write_text(json.dumps({"systems": [{"id": "hbar.science", "status": "active"}]}))
    (tmp_path / "ops").mkdir()
    (tmp_path / "ops" / "next.tsv").write_text(
        "id\tts_utc\tthread\tagent_or_job\trepo\twhat\twhy\tcost\tstate\truled_by\tnote\n"
        f"1128-402d6b\t2026-11-28T15:38:40Z\t\t\t\thbar.science: {NEXT_WHAT}\t\t\tcandidate\t\t\n")
    jobs = [{"id": "J9", "title": "CC: hbar.science: rebuild the defense deck slides six to ten with the new figures", "started": 1764400000,
             "ended": None, "system": "hbar.science"}]
    d = C.board(tmp_path, jobs, now=C.datetime(2026, 11, 29, tzinfo=C.timezone.utc))
    sci = {t["id"]: t for t in d["tiles"]}["hbar.science"]
    run = sci["detail"]["running"]["lines"][0]
    assert run["id"] == "J9" and run["full"].startswith("hbar.science: rebuild the defense deck") and run["text"].endswith("...")
    nxt = sci["detail"]["next"]["lines"][0]
    assert nxt["id"] == "1128-402d6b" and nxt["full"].endswith("its own ask later")


def test_now_item_finds_the_row_the_line_quotes(tmp_path):
    w = _world(tmp_path,
               f"1\tcourt\ttaste:paper-s7\tdecision\t\tRegularization paper: the stabilizer sentence\tword paper\thttps://console.example/talk?thread=x\t{ASK}\n"
               f"2\tnext\t1128-402d6b\ttaken\t2026-11-28T15:38:40Z\t{NEXT_WHAT}\tword paper\thttps://console.example/cc/files/raw/next.tsv\t{ASK}\n")
    it = C.now_item(w, "hbar.science", NOW)
    assert it == {"kind": "next", "id": "1128-402d6b", "state": "taken", "when": "2026-11-28T15:38:40Z", "due": False,
                  "what": NEXT_WHAT, "link": "https://console.example/cc/files/raw/next.tsv", "ask": ASK, "system": "hbar.science"}
    # nothing quoted, no file, a bad id: nothing
    assert C.now_item(w, "hbar.science", "Nothing runs here now and no next step is filed.") is None
    assert C.now_item(w, "hbar.film", NOW) is None
    assert C.now_item(w, "../etc", NOW) is None and C.now_item(None, "hbar.science", NOW) is None and C.now_item(w, "hbar.science", "") is None


def test_now_item_live_rows_first_task_due_and_links_kept_safe(tmp_path):
    what = "send the slides to the committee before the defense on monday"
    w = _world(tmp_path,
               f"1\tcourt\tthread:aa\tin court (task)\t\t{what}\t\thttps://console.example/talk?thread=aa\t\n"
               f"2\ttask\t7f3e\topen\t2026-12-01T09:00:00Z\t{what}\t\tjavascript:alert(1)\thttp://plain.example/x\n")
    it = C.now_item(w, "hbar.science", f"Next: {what}; 2 open.")
    assert it["kind"] == "task" and it["id"] == "7f3e" and it["due"] is True and it["when"] == "2026-12-01T09:00:00Z"
    assert it["link"] == "" and it["ask"] == ""
    # too short a head never matches by chance
    w2 = _world(tmp_path, "1\tnext\tn1\ttaken\t\tdo it\t\t\t\n", sid="hbar.media")
    assert C.now_item(w2, "hbar.media", "Next: do it now; 1 open.") is None


def test_bridge_sets_now_item_from_the_card_and_slim_keeps_it(monkeypatch, tmp_path):
    m, _ = WD._depth_bridge(monkeypatch, tmp_path, WD.HIST)
    world = pathlib.Path(m.WORLD_DIR)
    (world / "ops" / "wall").mkdir(parents=True, exist_ok=True)
    (world / "ops" / "wall" / "cards").mkdir(parents=True, exist_ok=True)
    (world / "ops" / "wall" / "cards" / "hbar.film.md").write_text(f"# film\n\nNow: {NOW}\n")
    (world / "ops" / "wall" / "states.json").write_text(json.dumps({"states": {"hbar.film": "ops/wall/cards/hbar.film.md"}}))
    _world(world, f"1\tnext\t1128-402d6b\ttaken\t2026-11-28T15:38:40Z\t{NEXT_WHAT}\t\t\t{ASK}\n", sid="hbar.film")
    tl = {t["id"]: t for t in m._systems_view(slim=True)["tiles"]}
    assert tl["hbar.film"]["now_item"]["id"] == "1128-402d6b" and tl["hbar.film"]["now_item"]["what"] == NEXT_WHAT
    assert tl["hbar.music"]["now_item"] is None
    src = (ROOT / "scripts" / "cc" / "cc-bridge.py").read_text()
    assert 't["now_item"] = cc_systems.now_item(Path(WORLD_DIR), t["id"], card)' in src


def test_lib_unfold_under_node():
    d = WL._node(r"""
const W = require('./wall.js')
const at = Date.parse('2026-11-29T15:38:40Z')
const sci = { id: 'hbar.science', summary: { text: 'Next: task 19b8: do: start paper trading 12-08 unasked; 30 open.', from: 'card' },
  now_item: { kind: 'next', id: '1128-402d6b', when: '2026-11-28T15:38:40Z', due: false, what: '  task 19b8: do: start paper   trading ',
              link: 'https://console.example/cc/files/raw/next.tsv', ask: 'https://console.example/talk?ask=x', system: 'hbar.science' } }
const task = { id: 'hbar.science', now_item: { kind: 'task', id: '7f3e', when: '2026-12-08T13:00:00Z', due: true, what: 'the slides', link: '', ask: '' } }
const bad = { id: 'hbar.film', now_item: { kind: 'next', id: 'n1', what: 'x y', link: 'javascript:alert(1)', ask: '//evil.example' } }
const job = { id: 'hbar.film', detail: { running: { lines: [{ text: 'rebuild the defense deck...', full: 'rebuild the defense deck slides six to ten', id: 'J9',
  href: '/cc/files/raw/log', ts: '2026-11-29T15:08:40Z' }] } } }
const said = { id: 'hbar.music', said: { text: 'the set is open', live: false } }
console.log(JSON.stringify({
  cut: [W.isCut({ scrollHeight: 54, clientHeight: 34 }), W.isCut({ scrollHeight: 35, clientHeight: 34 }), W.isCut({ scrollHeight: 0, clientHeight: 0 }), W.isCut(null)],
  age: W.whenText('2026-11-28T15:38:40Z', false, at), mins: W.whenText('2026-11-29T15:30:40Z', false, at),
  days: W.whenText('2026-11-20T15:38:40Z', false, at), due: W.whenText('2026-12-08T13:00:00Z', true, at, 'Europe/Bratislava'),
  dueDay: W.whenText('2026-12-08', true, at, 'Europe/Bratislava'), none: [W.whenText('', false), W.whenText('soon', true)],
  now: W.unfoldOf(sci, 'now', null, at), task: W.unfoldOf(task, 'now', null, at, 'Europe/Bratislava'), bad: W.unfoldOf(bad, 'now', null, at),
  plain: W.unfoldOf({ id: 'hbar.film', summary: { text: 'The trailer is cut.', from: 'card' } }, 'now'),
  job: W.unfoldOf(job, 'line', null, at), said: W.unfoldOf(said, 'line'),
}))
""")
    assert d["cut"] == [True, False, False, False]
    assert d["age"] == "placed 24 h ago" and d["mins"] == "placed 8 min ago" and d["days"] == "placed 9 d ago"
    assert d["due"] == "due 08 Dec 14:00" and d["dueDay"] == "due 08 Dec" and d["none"] == ["", ""]
    assert d["now"] == {"text": "task 19b8: do: start paper trading", "id": "1128-402d6b", "kind": "next", "system": "hbar.science",
                        "when": "placed 24 h ago", "link": "https://console.example/talk?ask=x", "label": "its ask in talk",
                        "talk": "next 1128-402d6b: "}
    assert d["task"]["link"] == "/tasks" and d["task"]["label"] == "tasks" and d["task"]["when"] == "due 08 Dec 14:00" and d["task"]["talk"] == "task 7f3e: "
    assert d["bad"]["link"] == "" and d["bad"]["label"] == ""
    assert d["plain"] == {"text": "The trailer is cut.", "id": "", "kind": "", "system": "hbar.film", "when": "", "link": "", "label": "", "talk": ""}
    assert d["job"] == {"text": "rebuild the defense deck slides six to ten", "id": "J9", "kind": "job", "system": "hbar.film",
                        "when": "placed 30 min ago", "link": "/cc/files/raw/log", "label": "open", "talk": "job J9: "}
    assert d["said"]["text"] == "the set is open" and d["said"]["talk"] == ""


def test_pages_wiring():
    u = (ROOT / "ui" / "components" / "WallUnfold.js").read_text()
    o = (ROOT / "ui" / "components" / "WallOrbit.js").read_text()
    w = (ROOT / "ui" / "pages" / "wall.js").read_text()
    # measured, not guessed; only a cut line is a press; 180 ms; Esc folds before the page's own Esc
    assert "setCut(isCut(el.current))" in u and "ResizeObserver" in u and "180ms" in u
    assert "window.addEventListener('keydown', key, true)" in u and "e.stopPropagation()" in u
    assert "const pressable = cut || open || !!onRead" in u
    assert '<p className="wu-tx" onClick={() => setOpen(false)}>' in u
    # talk fills the box (no send), the link opens beside on this console
    assert "onTalk(item.talk)" in u and "onRoute({ route: inside" in u and "fetch(" not in u
    # laptop: over the line (the box never moves); phone: in the line's place
    assert ".wu-full{position:absolute" in u and "@media(max-width:759px)" in u and ".wu.open>.wu-ln{display:none}" in u
    # every clamped line of the wall
    assert '<Unfold as="p" className="wo-now" data-now-for={t.id}' in o and "item={unfoldOf(t, 'now', null, undefined, tz)}" in o
    assert "<Unfold as={onRead ? 'button' : 'p'} className={'wo-ln '" in o and "UNFOLD_CSS" in o
    assert '<Unfold as="button" className={\'wl-ln rd \' + ln.kind}' in w and '<Unfold as="p" className="wl-skl"' in w
    assert "onRoute={onRoute} />" in w and "UNFOLD_CSS" in w
