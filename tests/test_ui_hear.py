"""HEAR-1 (2026-11-28): the always-listening mic's controller (ui/lib/hear.js), run under node with a fake mic,
recorder and level meter. Off by default; on, it cuts whole pieces and uploads them in order with a note of the
pieces so far; silent pieces are dropped and counted; pause closes the mic; the hidden-tab option pauses and
resumes; a refused mic and a refused upload are said plainly; the switch draws its light and labels."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "ui" / "lib" / "hear.js"

FAKES = r"""
import * as H from '__MOD__';
const sleep = ms => new Promise(r => setTimeout(r, ms));
let LEVEL = 0.5, tracksStopped = 0, gumCalls = 0, refuse = false, uploadFails = 0;
const ups = [], notes = [];
class MR {
  constructor (stream, o) { this.mimeType = (o && o.mimeType) || 'audio/webm'; this.state = 'inactive' }
  static isTypeSupported (m) { return m === 'audio/webm;codecs=opus' }
  start () { this.state = 'recording' }
  stop () { this.state = 'inactive'; setTimeout(() => { this.ondataavailable({ data: { size: 10 } }); this.onstop() }, 1) }
}
const store = {};
const doc = { visibilityState: 'visible', addEventListener () {}, removeEventListener () {} };
const win = {
  document: doc, setTimeout, clearTimeout, setInterval, clearInterval, MediaRecorder: MR,
  Blob: class { constructor (p, o) { this.size = p.length; this.type = o.type } },
  localStorage: { getItem: k => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v) } },
  AudioContext: class {
    constructor () { this.state = 'running' }
    createMediaStreamSource () { return { connect () {}, disconnect () {} } }
    createAnalyser () { return { fftSize: 0, getFloatTimeDomainData (b) { b.fill(LEVEL) } } }
  },
  navigator: { mediaDevices: { getUserMedia () {
    gumCalls++
    if (refuse) { const e = new Error('no'); e.name = 'NotAllowedError'; return Promise.reject(e) }
    return Promise.resolve({ getTracks: () => [{ stop () { tracksStopped++ } }] })
  } } }
};
const io = {
  inbox: '/tape/inbox',
  upload (blob, name) {
    if (uploadFails > 0) { uploadFails--; return Promise.reject(new Error('503')) }
    ups.push(name); return Promise.resolve('/in/2026-11-28/' + name)
  },
  write (path, text) { notes.push([path, JSON.parse(text)]); return Promise.resolve({ ok: true }) }
};
const out = {};
"""


def _node(script: str, tmp_path: Path):
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    mod = tmp_path / "hear.mjs"
    mod.write_text(LIB.read_text())
    prog = tmp_path / "run.mjs"
    prog.write_text(FAKES.replace("__MOD__", mod.as_uri()) + script + "\nconsole.log(JSON.stringify(out));\n")
    r = subprocess.run([node, str(prog)], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_off_by_default_then_pieces_in_order_and_a_done_note(tmp_path):
    out = _node("""
const c = H.makeHear(win, io, { pieceMs: 40, minS: 0 });
out.first = c.get().mode;
await c.toggle();
out.on = c.get().mode; out.gum = gumCalls;
await sleep(400);
out.during = ups.length;
c.toggle();
out.closing = c.get().mode;
await sleep(300);
out.after = c.get().mode; out.ups = ups; out.stopped = tracksStopped;
out.last = notes[notes.length - 1];
""", tmp_path)
    assert out["first"] == "off" and out["on"] == "on" and out["gum"] == 1
    assert out["during"] >= 2
    assert out["closing"] == "closing" and out["after"] == "off"
    n = len(out["ups"])
    assert all(u.startswith("hear-") and u.endswith(".webm.part") for u in out["ups"])
    assert [u.rsplit("-", 1)[1] for u in out["ups"]] == [f"{i:04d}.webm.part" for i in range(1, n + 1)]
    path, note = out["last"]
    assert path.startswith("/tape/inbox/hear-") and path.endswith(".hear.json")
    assert note["done"] is True and len(note["parts"]) == n and note["ext"] == "webm"
    assert all(p["p"].startswith("/in/2026-11-28/hear-") and "at" in p and "s" in p for p in note["parts"])
    assert out["stopped"] >= 1


def test_silent_pieces_are_dropped_and_counted(tmp_path):
    out = _node("""
LEVEL = 0;   // pieces long enough for the 200 ms level reads
const c = H.makeHear(win, io, { pieceMs: 450, minS: 0.3 });
await c.toggle(); await sleep(1000); c.toggle(); await sleep(300);
out.ups = ups.length; out.quiet = c.get().quiet; out.mode = c.get().mode; out.notes = notes.length;
""", tmp_path)
    assert out["ups"] == 0 and out["quiet"] >= 2 and out["mode"] == "off" and out["notes"] == 0


def test_pause_closes_the_mic_and_resume_opens_it(tmp_path):
    out = _node("""
const c = H.makeHear(win, io, { pieceMs: 1000 });
await c.toggle(); await sleep(20);
c.pause('you');
out.paused = [c.get().mode, c.get().pausedBy, tracksStopped];
await sleep(20);
const n = ups.length;
await sleep(60);
out.noneWhilePaused = ups.length === n;
await c.resume();
out.resumed = [c.get().mode, gumCalls];
c.toggle(); await sleep(300);
out.end = c.get().mode;
""", tmp_path)
    assert out["paused"] == ["paused", "you", 1]
    assert out["noneWhilePaused"] is True
    assert out["resumed"] == ["on", 2]
    assert out["end"] == "off"


def test_hidden_tab_option(tmp_path):
    out = _node("""
const c = H.makeHear(win, io, { pieceMs: 1000 });
await c.toggle(); await sleep(10);
doc.visibilityState = 'hidden'; c.onVisibility();
out.keep = c.get().mode;                       // default: keep listening
doc.visibilityState = 'visible'; c.onVisibility();
c.setHidden('pause');
out.saved = store['cc.hear.hidden'];
doc.visibilityState = 'hidden'; c.onVisibility();
out.hidden = [c.get().mode, c.get().pausedBy];
doc.visibilityState = 'visible'; c.onVisibility(); await sleep(10);
out.back = c.get().mode;
c.pause('you'); doc.visibilityState = 'hidden'; c.onVisibility(); doc.visibilityState = 'visible'; c.onVisibility(); await sleep(10);
out.ownPauseHolds = c.get().mode;              // a pause he pressed is not undone by the tab coming back
c.toggle(); await sleep(20);
""", tmp_path)
    assert out["keep"] == "on"
    assert out["saved"] == "pause"
    assert out["hidden"] == ["paused", "hidden"]
    assert out["back"] == "on"
    assert out["ownPauseHolds"] == "paused"


def test_refused_mic_and_refused_upload_are_said(tmp_path):
    out = _node("""
refuse = true;
const c = H.makeHear(win, io, { pieceMs: 30, minS: 0 });
await c.toggle();
out.refused = [c.get().mode, c.get().error];
refuse = false; uploadFails = 1;
const seen = []; c.subscribe(x => { if (x.error) seen.push(x.error) });
await c.toggle(); await sleep(150);
out.retrying = seen.find(e => e.includes('did not take a piece')) || '';
await sleep(4000);
out.recovered = [c.get().error, ups.length >= 1];
c.toggle(); await sleep(40);
""", tmp_path)
    assert out["refused"][0] == "off" and "refused" in out["refused"][1]
    assert "did not take a piece" in out["retrying"]
    assert out["recovered"][0] == "" and out["recovered"][1] is True


def test_names_and_clock(tmp_path):
    out = _node("""
out.name = H.pieceName('20261128-135210-ab12', 7, 'webm');
out.clock = [H.clock(5), H.clock(65), H.clock(3725)];
out.id = /^\\d{8}-\\d{6}-[a-z0-9]{1,4}$/.test(H.hearId(new Date()));
""", tmp_path)
    assert out["name"] == "hear-20261128-135210-ab12-0007.webm.part"
    assert out["clock"] == ["0:05", "1:05", "1:02:05"]
    assert out["id"] is True


def test_bridge_lets_the_page_write_only_its_note(tmp_path):
    import sys
    sys.path.insert(0, str(ROOT / "scripts" / "cc"))
    import cc_tape
    root = tmp_path / "memos"; root.mkdir(); (root / "index.json").write_text("{}")
    t = cc_tape.Tape(root)
    ok = t.write("inbox/hear-20261128-135210-ab12.hear.json", '{"id":"x"}\n')
    assert ok["ok"], ok
    for bad in ("inbox/hear-../x.hear.json", "transcripts/2026-11-28.md", "inbox/hear-x.hear.json.bad", "inbox/hear-.hear.json"):
        assert not t.write(bad, "x")["ok"], bad
    (root / "transcripts").mkdir(); (root / "transcripts" / "2026-11-28.md").write_text("# heard\n")
    p, why = t.readable("transcripts/2026-11-28.md")
    assert p is not None, why


def test_app_mounts_the_switch_top_level_only():
    app = (ROOT / "ui" / "pages" / "_app.js").read_text()
    assert "{!embedded && <MicSwitch />}" in app
    sw = (ROOT / "ui" / "components" / "MicSwitch.js").read_text()
    assert "window.self !== window.top" in sw and "t.tape" in sw
