"""
The music door (MUSIC-DOOR-1, 2026-12-03): scripts/cc/cc_music.py and the bridge's /music/* routes.
Treblo is a stub HTTP server on 127.0.0.1; no paid call, no real key.

Run from repo root:
    pytest tests/test_music_door.py -v
"""
import importlib.util
import json
import os
import pathlib
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "cc"))

import cc_music  # noqa: E402

KEY = "test-treblo-key-not-real"
REQ = {"name": "night bed", "prompt": "warm deep house bed, rolling bass", "tags": ["house", "deep house"],
       "bpm": 124, "num_songs": 2, "seed": 7}


class Stub:
    """A Treblo stand-in: balance, v2 submit, status, generation, and the CDN files."""

    def __init__(self, balance=1000):
        self.calls, self.balance, self.status = [], balance, "SUCCESS"
        stub = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _out(self, code, obj, raw=False):
                b = obj if raw else json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def do_GET(self):
                stub.calls.append(("GET", self.path, self.headers.get("Authorization")))
                if self.path.endswith("/credits/balance"):
                    return self._out(200, {"num_credits": stub.balance})
                if "/generations/status/" in self.path:
                    return self._out(200, stub.status)
                if self.path.startswith("/v1/generations/"):
                    base = f"http://127.0.0.1:{stub.port}/cdn"
                    return self._out(200, {"song_paths": [f"{base}/a.wav", f"{base}/b.wav"]})
                if self.path.startswith("/cdn/"):
                    return self._out(200, b"RIFF....WAVEfake", raw=True)
                return self._out(404, {"detail": "no"})

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n) or b"{}")
                stub.calls.append(("POST", self.path, self.headers.get("Authorization"), body))
                if self.path.endswith("/generations/v2"):
                    if "nope" in body.get("tags", []):
                        return self._out(422, {"detail": "invalid tag nope"})
                    stub.balance -= 150
                    return self._out(200, {"task_id": "task-0000-abcd"})
                return self._out(404, {"detail": "no"})

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def paid(self):
        return [c for c in self.calls if c[0] == "POST"]


@pytest.fixture
def stub(monkeypatch):
    s = Stub()
    monkeypatch.setattr(cc_music, "API", f"http://127.0.0.1:{s.port}/v1")
    yield s
    s.srv.shutdown()


def _cdn(url, dst):
    # the door refuses non-https file links; the stub is http, so tests download through the same urllib path
    import urllib.request
    with urllib.request.urlopen(url) as r:
        dst.write_bytes(r.read())
    os.chmod(dst, 0o664)


def _door(tmp_path, ask, env=None, style=None):
    return cc_music.Door(tmp_path / "out", tmp_path / "state", style, ask, env={"TREBLO_API_KEY": KEY} if env is None else env,
                         fetch=_cdn, sleep=lambda s: None, timeout_s=5)


def allow(*a):
    return {"behavior": "allow"}


# ---- the request ----

def test_clean_takes_a_request_and_refuses_bad_ones():
    r, why = cc_music.clean(REQ)
    assert not why and r["name"] == "night-bed" and r["bpm"] == 124 and r["instrumental"] is True and r["num_songs"] == 2
    for bad in ({"name": ""}, {"prompt": ""}, {"bpm": None}, {"bpm": 400}, {"num_songs": 3}, {"tags": "[1,2]"},
                {"tags": ["x" * 50]}, {"seed": -1}):
        assert cc_music.clean({**REQ, **bad})[0] is None, bad


def test_price_and_card_line():
    assert cc_music.price(1) == 100 and cc_music.price(2) == 150
    r, _ = cc_music.clean({**REQ, "prompt": "p" * 500})
    line = cc_music.summary(r, 150, 900)
    assert "PAID about 150 Treblo credits; balance 900" in line and "124 bpm" in line and "CUT" in line


def test_register_appends_the_owners_block(tmp_path):
    st = tmp_path / "style.json"
    st.write_text(json.dumps({"registers": {"house": {"block": "four on the floor"}}, "negative": "no vocals"}))
    assert cc_music.styled("a bed", "house", st) == "a bed. four on the floor no vocals."
    assert cc_music.styled("a bed", None, None) == "a bed"
    with pytest.raises(ValueError):
        cc_music.styled("a bed", "jazz", st)
    with pytest.raises(ValueError):
        cc_music.styled("a bed", "house", tmp_path / "none.json")


# ---- the door ----

def test_no_key_no_call(stub, tmp_path):
    d = _door(tmp_path, allow, env={})
    assert d.generate(REQ)[0] == 409 and d.balance()[0] == 409
    assert stub.calls == []


def test_balance_is_free_and_needs_no_card(stub, tmp_path):
    asked = []
    code, b = _door(tmp_path, lambda *a: asked.append(a) or allow()).balance()
    assert code == 200 and b["balance"] == 1000 and not asked and not stub.paid()


def test_refused_card_spends_nothing(stub, tmp_path):
    cards = []
    code, d = _door(tmp_path, lambda tool, inp, *a: cards.append((tool, inp)) or {"behavior": "deny", "message": "the person refused this action"}).generate(REQ)
    assert code == 403 and not stub.paid()
    tool, inp = cards[0]
    assert tool == "music_generate" and inp["price_credits"] == 150 and inp["balance"] == 1000
    assert "PAID about 150" in inp["summary"]
    row = json.loads((tmp_path / "state" / cc_music.LEDGER_NAME).read_text().splitlines()[-1])
    assert row["decided"] == "no"


def test_under_balance_asks_nothing(stub, tmp_path):
    stub.balance = 90
    asked = []
    code, d = _door(tmp_path, lambda *a: asked.append(a) or allow()).generate(REQ)
    assert code == 402 and not asked and not stub.paid()


def test_allowed_run_downloads_group_readable_and_logs(stub, tmp_path):
    order = []
    def ask(tool, inp, *a):
        order.append(("card", len(stub.paid())))
        return allow()
    code, d = _door(tmp_path, ask).generate(REQ)
    assert code == 200 and d["ok"] and d["status"] == "SUCCESS"
    assert order == [("card", 0)]                       # the card came before any paid call
    sub = stub.paid()[0]
    assert sub[1] == "/v1/generations/v2" and sub[2] == f"Bearer {KEY}"
    assert sub[3]["bpm"] == 124 and sub[3]["output_format"] == "wav" and sub[3]["num_songs"] == 2
    out = pathlib.Path(d["dir"])
    assert out.parent.name == "music-gen" and out.name == "night-bed"
    assert [pathlib.Path(f).name for f in d["files"]] == ["night-bed_t1.wav", "night-bed_t2.wav"]
    for f in d["files"]:
        assert os.stat(f).st_mode & 0o040                # group-readable
    assert os.stat(out).st_mode & 0o050 == 0o050
    run = json.loads((out / "run.json").read_text())
    assert run["task_id"] == "task-0000-abcd" and run["spent_credits"] == 150 and KEY not in (out / "run.json").read_text()
    row = json.loads((tmp_path / "state" / cc_music.LEDGER_NAME).read_text().splitlines()[-1])
    assert row["decided"] == "allow" and row["spent"] == 150 and row["files"] == 2
    # a second run under the same name never overwrites
    code, d2 = _door(tmp_path, allow).generate(REQ)
    assert pathlib.Path(d2["dir"]).name == "night-bed_02"


def test_treblo_refusal_says_why_without_the_key(stub, tmp_path):
    code, d = _door(tmp_path, allow).generate({**REQ, "tags": ["nope"]})
    assert code == 502 and "422" in d["error"] and KEY not in json.dumps(d)


def test_failure_and_fetch(stub, tmp_path):
    stub.status = "FAILURE"
    code, d = _door(tmp_path, allow).generate(REQ)
    assert code == 502 and d["status"] == "FAILURE" and d["task_id"]
    stub.status = "SUCCESS"
    n = len(stub.paid())
    code, f = _door(tmp_path, lambda *a: pytest.fail("fetch must not ask")).fetch_task({"task_id": d["task_id"], "name": "night bed"})
    assert code == 200 and len(f["files"]) == 2 and len(stub.paid()) == n


# ---- the bridge ----

def _bridge(monkeypatch, tmp_path, gate=False):
    if gate:
        pytest.importorskip("permitd")
    monkeypatch.setenv("CC_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("CC_CWD", str(tmp_path / "brain"))
    monkeypatch.setenv("CC_BOX", "1")
    monkeypatch.setenv("CC_PERMIT_TTL", "5")
    monkeypatch.setenv("CC_HANDS_USER", "hands-test")
    monkeypatch.setenv("CC_HANDS_HOME", str(tmp_path / "hands"))
    monkeypatch.setenv("TREBLO_API_KEY", KEY)
    monkeypatch.delenv("CC_POSTURE", raising=False)
    monkeypatch.delenv("ONE_SECRET", raising=False)
    spec = importlib.util.spec_from_file_location("cc_bridge_music", ROOT / "scripts" / "cc" / "cc-bridge.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["cc_bridge_music"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_bridge_key_stays_with_the_bridge(monkeypatch, tmp_path):
    m = _bridge(monkeypatch, tmp_path)
    env = m._hands_env()
    assert "TREBLO_API_KEY" not in env and KEY not in json.dumps(env)


def test_bridge_card_never_remembered(monkeypatch, tmp_path):
    m = _bridge(monkeypatch, tmp_path)
    aid, summary, ok = m._box_key("music_generate", {"summary": "generate music, PAID about 150 Treblo credits"})
    assert aid == "music_generate" and ok is False and "PAID" in summary
    assert "music_generate" in m.BOX_ALWAYS_ASK


def test_bridge_nobody_watching_spends_nothing(monkeypatch, tmp_path, stub):
    m = _bridge(monkeypatch, tmp_path, gate=True)
    m.RUNS.clear()
    code, d = m._music("/music/generate", dict(REQ))
    assert code == 403 and "watching" in d["error"] and not stub.paid(), d


def test_bridge_card_then_run(monkeypatch, tmp_path, stub):
    m = _bridge(monkeypatch, tmp_path, gate=True)
    monkeypatch.setattr(cc_music, "download", _cdn)
    monkeypatch.setattr(cc_music, "POLL_EVERY", 0.01)
    cards, out = [], {}
    m.RUNS.clear(); run = m.Run(None, "make me a bed"); m.RUNS[run.id] = run
    run.attach(lambda kind, payload: cards.append(payload) if kind == "ask" else None)
    th = threading.Thread(target=lambda: out.setdefault("r", m._music("/music/generate", {**REQ, "prompt": "q" * 400, "run": run.id})))
    th.start()
    for _ in range(80):
        if cards:
            break
        time.sleep(0.05)
    assert cards and cards[0]["method"] == "music_generate" and cards[0]["remember_ok"] is False
    assert "PAID about 150 Treblo credits; balance 1000" in cards[0]["summary"] and cards[0]["full_length"] == 400
    assert not stub.paid()                                # nothing spent before the press
    pid = cards[0]["id"]
    assert m._run_permit(pid, m.GATE.get(pid))["ok"] is True
    m._box_settle(pid, "allow")
    th.join(10)
    code, d = out["r"]
    assert code == 200 and d["ok"] and len(d["files"]) == 2
    assert str(tmp_path / "hands" / "out") in d["dir"]
    assert stub.paid() and stub.paid()[0][2] == f"Bearer {KEY}"


class FakeGate:
    """permitd's shape as _box_ask_inner and _run_permit use it, for boxes without permitd."""

    def __init__(self):
        self.permits, self.n = {}, 0

    def call(self, tool, args, permit_id=None):
        import types
        if permit_id:
            pm = self.permits[permit_id]
            ok = pm.status == "approved"
            pm.status = "executed" if ok else pm.status
            return types.SimpleNamespace(ok=ok, reason="" if ok else "not_approved", result={}, error=None, permit=None)
        self.n += 1
        pid = f"p{self.n}"
        self.permits[pid] = types.SimpleNamespace(id=pid, args=dict(args), status="proposed")
        return types.SimpleNamespace(ok=False, reason="", error=None, result=None,
                                     permit={"id": pid, "ttl_seconds": 5, "created_at": "2026-12-03T00:00:00+00:00"})

    def get(self, pid):
        return self.permits.get(pid)

    def approve(self, pid):
        self.permits[pid].status = "approved"

    def deny(self, pid):
        self.permits[pid].status = "denied"


def _bridge_fake_gate(monkeypatch, tmp_path):
    m = _bridge(monkeypatch, tmp_path)
    monkeypatch.setattr(m, "GATE", FakeGate())
    monkeypatch.setattr(m, "BOX_ENABLED", True)
    monkeypatch.setattr(cc_music, "download", _cdn)
    monkeypatch.setattr(cc_music, "POLL_EVERY", 0.01)
    return m


def test_bridge_wiring_nobody_watching(monkeypatch, tmp_path, stub):
    m = _bridge_fake_gate(monkeypatch, tmp_path)
    m.RUNS.clear()
    code, d = m._music("/music/generate", dict(REQ))
    assert code == 403 and "watching" in d["error"] and not stub.paid(), d


def test_bridge_wiring_posture_auto_still_asks(monkeypatch, tmp_path, stub):
    """A paid run never runs on a posture, a standing allow or the same turn: the card waits for a press."""
    m = _bridge_fake_gate(monkeypatch, tmp_path)
    monkeypatch.setattr(m, "_posture_current", lambda: "judged")
    monkeypatch.setattr(m, "_auto_has", lambda args: True)
    cards, out = [], {}
    m.RUNS.clear(); run = m.Run(None, "a bed"); m.RUNS[run.id] = run
    run.attach(lambda kind, payload: cards.append(payload) if kind == "ask" else None)
    th = threading.Thread(target=lambda: out.setdefault("r", m._music("/music/generate", {**REQ, "run": run.id})))
    th.start()
    for _ in range(80):
        if cards:
            break
        time.sleep(0.05)
    assert cards and not cards[0].get("auto") and not stub.paid()
    m._box_settle(cards[0]["id"], "deny", "no")
    th.join(10)
    assert out["r"][0] == 403 and not stub.paid()


def test_bridge_wiring_card_then_run(monkeypatch, tmp_path, stub):
    m = _bridge_fake_gate(monkeypatch, tmp_path)
    cards, out = [], {}
    m.RUNS.clear(); run = m.Run(None, "a bed"); m.RUNS[run.id] = run
    run.attach(lambda kind, payload: cards.append(payload) if kind == "ask" else None)
    th = threading.Thread(target=lambda: out.setdefault("r", m._music("/music/generate", {**REQ, "prompt": "q" * 400, "run": run.id})))
    th.start()
    for _ in range(80):
        if cards:
            break
        time.sleep(0.05)
    assert cards and cards[0]["method"] == "music_generate" and cards[0]["remember_ok"] is False
    assert "PAID about 150 Treblo credits; balance 1000" in cards[0]["summary"] and cards[0]["full_length"] == 400
    assert not stub.paid()
    m._box_settle(cards[0]["id"], "allow")
    th.join(10)
    code, d = out["r"]
    assert code == 200 and d["ok"] and len(d["files"]) == 2, d
    assert str(tmp_path / "hands" / "out") in d["dir"]
    assert stub.paid()[0][2] == f"Bearer {KEY}"


def test_bridge_balance_route_free(monkeypatch, tmp_path, stub):
    m = _bridge_fake_gate(monkeypatch, tmp_path)
    code, d = m._music("/music/balance", {})
    assert code == 200 and d["balance"] == 1000 and not m.GATE.permits and not stub.paid()
