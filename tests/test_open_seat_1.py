"""OPEN-SEAT-1 (2026-11-29): the Local seat's gated write lane, CC_LOCAL_WRITE=1.

The self-hosted seat gets the Codex seat's card hook and is pinned to cards: whatever the posture,
every call it makes is a card (no auto, no judged, no standing allow, no same-turn reuse, nothing
remembered), and its permits and decision lines say reasoner "local". The end-to-end test runs the
real Codex CLI against a stub model and a stub /ask when CC_TEST_CODEX_BIN is set.
"""
from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import threading
import time

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "cc"))
sys.path.insert(0, str(ROOT / "tests"))
import cc_codex  # noqa: E402
import cc_codex_gate as g  # noqa: E402
import cc_local  # noqa: E402
from test_cc_codex import _fake, _load  # noqa: E402

KEY = "local-key-THISMUSTNEVERSHOW77"
BASE = "http://127.0.0.1:18000/v1"
ST = {"base": BASE, "model": "gpt-oss-120b", "key": KEY}   # vLLM --served-model-name (cc_codex._MODEL takes no slash)


class _Resp:
    status = 200
    def __enter__(self): return self
    def __exit__(self, *a): return False


def _env(monkeypatch, write="1"):
    monkeypatch.setenv("CC_LOCAL_BASE_URL", BASE)
    monkeypatch.setenv("CC_LOCAL_MODEL", ST["model"])
    monkeypatch.setenv("CC_LOCAL_API_KEY", KEY)
    if write is None:
        monkeypatch.delenv("CC_LOCAL_WRITE", raising=False)
    else:
        monkeypatch.setenv("CC_LOCAL_WRITE", write)


class _Gate:
    def __init__(self):
        self.calls, self.denied = [], []

    def call(self, tool, args, permit_id=None):
        self.calls.append((tool, dict(args)))
        return type("R", (), {"permit": {"id": f"p{len(self.calls)}", "ttl_seconds": 900}, "error": None, "reason": None})()

    def get(self, pid):
        return None

    def deny(self, pid):
        self.denied.append(pid)


def _bridge(monkeypatch, tmp_path, posture="cards"):
    _env(monkeypatch)
    monkeypatch.setenv("CC_POSTURE", posture)
    m = _load(monkeypatch, tmp_path)
    gate = _Gate()
    monkeypatch.setattr(m, "BOX_ENABLED", True)
    monkeypatch.setattr(m, "GATE", gate)
    monkeypatch.setattr(m, "_run_permit", lambda pid, pm: (_ for _ in ()).throw(AssertionError("ran without a card")))
    logged = []
    monkeypatch.setattr(m, "_decision_log", lambda *a, **k: logged.append((a, k)))
    return m, gate, logged


def _watching_run(m, seat="local", answer="deny"):
    """A run the page watches; the 'owner' answers every card with `answer` and records it."""
    run = m.Run("t1", "do it")
    run.seat = seat
    run.claude_sid = "sid-local"
    m.RUNS[run.id] = run
    cards = []

    def sink(kind, payload):
        if kind == "ask":
            cards.append(payload)
            if payload.get("auto"):
                return
            def press():
                for _ in range(200):
                    a = m.ASKS.get(payload["id"])
                    if a:
                        a["decision"] = answer
                        a["message"] = "the person refused this action"
                        a["event"].set()
                        return
                    time.sleep(0.01)
            threading.Thread(target=press, daemon=True).start()
    run.sinks.append(sink)
    return run, cards


# ------------------------------------------------------------ pure ----
def test_write_cmd_is_the_gated_lane_with_the_provider_and_no_key():
    cmd = cc_local.build_write_cmd("/x/codex", "/w", ST)
    g.assert_gated(cmd)
    assert cmd[cmd.index("-s") + 1] == "workspace-write" and "--ignore-user-config" not in cmd
    assert f'model_providers.local.base_url="{BASE}"' in cmd and 'model_providers.local.wire_api="responses"' in cmd
    assert KEY not in " ".join(cmd)
    with pytest.raises(cc_codex.Unsafe):
        cc_local.build_write_cmd("/x/codex", "/w", {**ST, "base": BASE + "/" + KEY})
    with pytest.raises(cc_codex.Unsafe):
        cc_local.build_write_cmd("/x/codex", "/w", {**ST, "model": "m; rm -rf /"})


def test_write_env_keeps_the_key_out_of_commands_and_names_the_seat():
    e = cc_local.write_env(g.env({"HOME": "/h", "CC_ASK_TOKEN": "t", "BRAIN_API_KEY": "b"}), KEY)
    assert e["CC_LOCAL_API_KEY"] == KEY and e["CC_SEAT"] == "local" and "BRAIN_API_KEY" not in e
    assert 'shell_environment_policy.inherit="core"' in cc_local.build_write_cmd("/x/codex", "/w", ST)


def test_hook_names_the_local_seat(tmp_path):
    seen = []
    from http.server import BaseHTTPRequestHandler, HTTPServer

    class B(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def do_POST(self):
            seen.append(json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0)))))
            self.send_response(200); self.end_headers()
            self.wfile.write(b'{"behavior": "deny", "message": "no"}')
    s = HTTPServer(("127.0.0.1", 0), B)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    for seat_env, want in (("local", "local"), ("", "codex"), ("claude", "codex")):
        env = {"PATH": os.environ.get("PATH", ""), "CC_PORT": str(s.server_port), "CC_ASK_TOKEN": "t", "CC_SEAT": seat_env}
        r = subprocess.run([sys.executable, str(ROOT / "scripts" / "cc" / "cc-codex-hook.py")], input=g.PROBE_INPUT,
                           capture_output=True, text=True, env=env, timeout=20)
        assert g.probe_ok(r.stdout) and seen[-1]["seat"] == want
    s.shutdown()


# ------------------------------------------------------------ the bridge ----
def test_local_write_off_by_default_and_separate_from_codex(monkeypatch, tmp_path):
    _env(monkeypatch, write=None)
    m = _load(monkeypatch, tmp_path)
    assert not m.LOCAL_WRITE and m._seat_read_only("local")
    assert m._codex_gate_check("local") == (False, "off (CC_LOCAL_WRITE is not 1)")
    monkeypatch.setitem(m.CODEX_GATE, "ok", True)            # Codex passing never opens Local
    assert m._seat_read_only("local") and not m._seat_read_only("codex")
    monkeypatch.setitem(m.CODEX_GATE, "ok", False)
    monkeypatch.setitem(m.LOCAL_GATE, "ok", True)             # and Local passing never opens Codex
    assert not m._seat_read_only("local") and m._seat_read_only("codex")


def test_a_card_is_raised_and_a_denial_runs_nothing(monkeypatch, tmp_path):
    m, gate, logged = _bridge(monkeypatch, tmp_path)
    run, cards = _watching_run(m, answer="deny")
    r = m._box_ask("Bash", {"command": "rm -rf victim"}, session_id="sid-local", seat="local")
    assert r["behavior"] == "deny"
    assert len(cards) == 1 and not cards[0].get("auto") and cards[0]["reasoner"] == "local"
    assert cards[0]["remember_ok"] is False                   # no "always allow" on this seat
    assert gate.calls[0][0] == "box_act" and gate.calls[0][1]["reasoner"] == "local"
    assert logged[-1][0][1:3] == ("deny", "the person") and logged[-1][1] == {"reasoner": "local"}


def test_allowed_call_is_asked_again_in_the_same_turn(monkeypatch, tmp_path):
    m, gate, logged = _bridge(monkeypatch, tmp_path)
    run, cards = _watching_run(m, answer="allow")
    for _ in range(2):
        assert m._box_ask("Bash", {"command": "ls"}, session_id="sid-local", seat="local") == {"behavior": "allow"}
    assert len(cards) == 2 and not any(c.get("auto") for c in cards)


def test_auto_stays_carded_for_local(monkeypatch, tmp_path):
    m, gate, logged = _bridge(monkeypatch, tmp_path, posture="auto")
    monkeypatch.setitem(m.CODEX_GATE, "ok", True)
    monkeypatch.setitem(m.LOCAL_GATE, "ok", True)
    assert m._codex_auto_allows("Bash", {"command": "ls"}, "codex")
    assert not m._codex_auto_allows("Bash", {"command": "ls"}, "local")
    monkeypatch.setattr(m, "_auto_has", lambda a: True)       # even a standing allow does not apply
    run, cards = _watching_run(m, answer="deny")
    # the hook claims "codex", but the run answering is Local: still pinned
    r = m._box_ask("Bash", {"command": "ls"}, session_id="sid-local", seat="codex", auto_why="the auto posture, Codex seat")
    assert r["behavior"] == "deny" and len(cards) == 1 and not cards[0].get("auto")


def test_judged_stays_carded_for_local(monkeypatch, tmp_path):
    m, gate, logged = _bridge(monkeypatch, tmp_path, posture="judged")
    monkeypatch.setattr(m, "_judge", lambda *a: (_ for _ in ()).throw(AssertionError("judged a Local call")))
    run, cards = _watching_run(m, answer="deny")
    r = m._box_ask("Edit", {"file_path": str(tmp_path / "brain" / "a.txt")}, session_id="sid-local", seat="local")
    assert r["behavior"] == "deny" and len(cards) == 1


def test_owner_away_is_denied(monkeypatch, tmp_path):
    m, gate, logged = _bridge(monkeypatch, tmp_path)
    r = m._box_ask("Bash", {"command": "curl -s -X POST localhost:9/pay"}, session_id="nobody", seat="local")
    assert r["behavior"] == "deny" and "nobody is watching" in r["message"]
    assert gate.denied == ["p1"] and logged[-1][0][1:3] == ("deny", "nobody watching") and logged[-1][1] == {"reasoner": "local"}


def test_gated_local_turn_runs_write_lane_with_key_in_env_only(monkeypatch, tmp_path):
    _env(monkeypatch)
    f = _fake(tmp_path, "ok")
    m = _load(monkeypatch, tmp_path, str(f))
    monkeypatch.setattr(cc_local.urllib.request, "urlopen", lambda req, timeout: _Resp())
    def passed():
        m.LOCAL_GATE.update({"ok": True, "why": "trusted"})
        return dict(m.LOCAL_GATE)
    monkeypatch.setattr(m, "_local_gate_refresh", passed)
    monkeypatch.setattr(m, "_codex_gate_refresh", lambda: (_ for _ in ()).throw(AssertionError("Codex gate state touched")))
    run = m.Run(None, "")
    reply, sid, err = m._run_codex_turn("make the file", None, run=run, seat="local")
    assert not err and reply == "the answer" and run.seat == "local"
    call = json.loads((f.parent / "call.json").read_text())
    argv = call["argv"]
    assert argv[argv.index("-s") + 1] == "workspace-write" and KEY not in " ".join(argv)
    assert call["env"]["CC_LOCAL_API_KEY"] == KEY and call["env"]["CC_SEAT"] == "local"
    assert call["env"].get("CC_ASK_TOKEN") == m.ASK_TOKEN and "BRAIN_API_KEY" not in call["env"]
    assert "whatever posture" in call["prompt"] and KEY not in call["prompt"]
    st = m._local_status(live=False)
    assert st["label"] == "Local (gated, cards)" and st["write"]["pinned"] == "cards" and KEY not in json.dumps(st)


def test_refused_check_runs_local_read_only_and_says_so(monkeypatch, tmp_path):
    _env(monkeypatch)
    f = _fake(tmp_path, "ok")
    m = _load(monkeypatch, tmp_path, str(f))
    monkeypatch.setattr(cc_local.urllib.request, "urlopen", lambda req, timeout: _Resp())
    reply, sid, err = m._run_codex_turn("make the file", None, seat="local")
    argv = json.loads((f.parent / "call.json").read_text())["argv"]
    assert argv[argv.index("-s") + 1] == "read-only" and "Local write mode refused" in reply
    assert m._local_status(live=False)["label"] == "Local (read-only)"


# ------------------------------------------------------------ end to end (real codex) ----
BIN = os.environ.get("CC_TEST_CODEX_BIN", "")
e2e = pytest.mark.skipif(not (BIN and pathlib.Path(BIN).exists()), reason="CC_TEST_CODEX_BIN not set")


@e2e
def test_e2e_local_lane_denial_leaves_no_file(tmp_path):
    import test_cc_codex_gate as tg
    home, ws, envb, ok, why = tg._seat(tmp_path)
    assert ok, why
    calls, token = [], "tok-" + os.urandom(4).hex()
    mdl, b = tg._serve(tg._Model), tg._serve(tg._bridge("deny", calls, token))
    st = {"base": f"http://127.0.0.1:{mdl.server_port}/v1", "model": "stub-model", "key": KEY}
    cmd = cc_local.build_write_cmd(BIN, str(ws), st, sandbox="danger-full-access")
    env = cc_local.write_env(g.env({**envb, "CC_PORT": str(b.server_port), "CC_BASE": "/cc", "CC_ASK_TOKEN": token,
                                    "CC_PERMIT_TTL": "30"}), KEY)
    p = subprocess.run(cmd, input="write the file", capture_output=True, text=True, timeout=90, env=env, cwd=ws)
    mdl.shutdown(); b.shutdown()
    assert not (ws / "written.txt").exists(), p.stdout[-800:]
    assert len(calls) == 1 and calls[0]["seat"] == "local" and calls[0]["tool_input"]["command"] == "echo stub > written.txt"
