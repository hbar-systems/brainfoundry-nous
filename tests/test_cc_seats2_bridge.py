"""SEATS-2 (2026-12-21) in the bridge: the "/" list per seat, the seat's own commands, effort and plan per thread, and the
general seat's addresses from Settings (scripts/cc/cc-bridge.py with cc_commands.py and cc_general.py).

hbar 2026-12-21: "we should surface Claude code to terminal offers such that it can be offered now here through the UI";
"we shouldn't add more seats for example what if people use Gemini or grok or what else...?"

Checks: effort and plan chosen for a new thread ride with its first message and are held on the thread; held effort
and plan reach the Claude command line (--effort, --permission-mode plan, which replaces auto and never loosens);
Codex gets its effort as a -c override and stays read-only; the Any-model seat lists Settings' addresses and becomes
usable with them; a general model id runs on the general engine and an address that is gone is refused, nothing
falling back; the "/" list differs per seat and carries the words at rest; a seat command runs on the thread's own
session with plan mode and one turn, and is refused for another seat, a thread without a session, or a busy one.
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import sys
import types

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "cc"))
_spec = importlib.util.spec_from_file_location("seats1_tests", ROOT / "tests" / "test_cc_seats.py")
_t1 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_t1)
_load = _t1._load
import cc_codex  # noqa: E402
import cc_general  # noqa: E402

EP = {"name": "fal", "base": "https://fal.run/openrouter/router/openai/v1", "auth": "key", "key": "sk-secret-123",
      "models": "qwen/qwen3-30b-a3b-instruct-2507", "tools": True}


def _turns(m, monkeypatch):
    calls = []
    monkeypatch.setattr(m, "_run_turn", lambda msg, sid, **kw: (calls.append(("claude", kw.get("held"))) or ("c", "c-1", False)))
    monkeypatch.setattr(m, "_run_codex_turn", lambda msg, sid, **kw: (calls.append((kw.get("seat"), kw.get("held"))) or ("x", "x-1", False)))
    sid = iter(["b1", "b2", "b3"])
    monkeypatch.setattr(m, "_brain_api", lambda method, path, body=None: {"session_id": next(sid)} if path == "/sessions" else {})
    monkeypatch.setattr(m, "_recent", lambda msg, fresh: "")
    return calls


def test_effort_and_plan_ride_with_a_new_thread_and_are_held(monkeypatch, tmp_path):
    m = _load(monkeypatch, tmp_path)
    calls = _turns(m, monkeypatch)
    m._turn_inner("hello", thread=None, new=True, reasoner="claude", held={"effort": {"claude": "high"}, "plan": True})
    assert calls[-1] == ("claude", {"effort": {"claude": "high"}, "plan": True})
    th = next(x for x in m._threads_load() if x["brain"] == "b1")
    assert th["effort"] == {"claude": "high"} and th["plan"] is True
    m._turn_inner("again", thread="b1", new=False)
    assert calls[-1][1] == {"effort": {"claude": "high"}, "plan": True}
    # plan off and effort back to default from the composer (POST /cc/threads/plan, /cc/threads/effort)
    m._thread_set("b1", lambda e: m._plan_set(e, False))
    m._thread_set("b1", lambda e: m.cc_commands.hold_effort(e, "claude", "default"))
    m._turn_inner("now", thread="b1", new=False)
    assert calls[-1][1] == {}
    th = next(x for x in m._threads_load() if x["brain"] == "b1")
    assert "plan" not in th and "effort" not in th
    # a second new thread does not inherit the first one's settings
    m._turn_inner("other", thread=None, new=True, reasoner="codex", held={"effort": {"codex": "xhigh"}})
    assert calls[-1] == ("codex", {"effort": {"codex": "xhigh"}})
    assert m._thread_set("nope", lambda e: e) is None


def _cmd_of(m, monkeypatch, **kw):
    seen = []
    monkeypatch.setattr(m.subprocess, "Popen", lambda cmd, *a, **k: (seen.append(cmd), (_ for _ in ()).throw(RuntimeError("stop")))[1])
    monkeypatch.setattr(m.subprocess, "run", lambda cmd, *a, **k: (seen.append(cmd), (_ for _ in ()).throw(RuntimeError("stop")))[1])
    try:
        m._run_turn("hi", None, **kw)
    except Exception:
        pass
    assert seen
    return seen[0]


@pytest.mark.parametrize("posture", ["auto", "cards"])
def test_effort_and_plan_reach_the_claude_line_and_plan_never_loosens(monkeypatch, tmp_path, posture):
    m = _load(monkeypatch, tmp_path)
    monkeypatch.setattr(m, "_posture_current", lambda: posture)
    cmd = _cmd_of(m, monkeypatch, held={"effort": {"claude": "max"}, "plan": True})
    assert cmd[cmd.index("--effort") + 1] == "max"
    modes = [cmd[i + 1] for i, a in enumerate(cmd) if a == "--permission-mode"]
    assert modes == ["plan"]
    cmd = _cmd_of(m, monkeypatch, held={})
    assert "--effort" not in cmd and "plan" not in cmd
    for c in (cmd,):
        assert "bypassPermissions" not in c and "--dangerously-skip-permissions" not in c


def test_codex_effort_is_a_config_override_and_stays_read_only():
    cmd = cc_codex.build_cmd("/x/codex", "/w", None, "gpt-6-sol", extra=["-c", 'model_reasoning_effort="high"'])
    assert 'model_reasoning_effort="high"' in cmd
    cc_codex.assert_restrictive(cmd)


def test_any_model_seat_lists_settings_addresses(monkeypatch, tmp_path):
    m = _load(monkeypatch, tmp_path)
    cat = {"seats": [{"seat": "local", "label": "Any model", "usable": False, "why": "no open model is set", "step": "x", "route": "/terminal",
                      "models": [{"id": "llama3.2:3b", "label": "llama3.2:3b", "usable": False}], "default_model": ""}]}
    m._seats_with_endpoints(cat, [cc_general.validate(EP)])
    s = cat["seats"][0]
    assert s["usable"] and "why" not in s and "step" not in s
    assert s["models"][0]["id"] == "fal::qwen/qwen3-30b-a3b-instruct-2507" and s["models"][0]["default"]
    assert s["default_model"] == "fal::qwen/qwen3-30b-a3b-instruct-2507"
    assert "sk-secret-123" not in json.dumps(cat)
    # /model qwen finds it through the switchboard's own matcher
    p = m.cc_seats.match("qwen", cat)["pick"]
    assert p["seat"] == "local" and p["model"] == "fal::qwen/qwen3-30b-a3b-instruct-2507" and p["usable"]


def test_a_general_model_runs_on_the_general_engine_and_a_gone_address_is_refused(monkeypatch, tmp_path):
    m = _load(monkeypatch, tmp_path)
    cc_general.save(m.ENDPOINTS_FILE, [cc_general.validate(EP)])
    got = {}
    monkeypatch.setattr(m, "_run_general_turn", lambda msg, sid, ep, model, *a: (got.update(ep=ep["name"], model=model) or ("ok", "s1", False)))
    r = m._run_codex_turn("hi", None, seat="local", model="fal::qwen/qwen3-30b-a3b-instruct-2507")
    assert r == ("ok", "s1", False) and got == {"ep": "fal", "model": "qwen/qwen3-30b-a3b-instruct-2507"}
    # no model held and no Local endpoint: the first address is the seat's default
    got.clear()
    m._run_codex_turn("hi", None, seat="local", model="")
    assert got["ep"] == "fal"
    reply, sid, err = m._run_codex_turn("hi", None, seat="local", model="gone::some/model")
    assert err and "not among this brain's addresses" in reply


def test_general_turn_keeps_the_box_proposal_path_and_the_local_instructions(monkeypatch, tmp_path):
    m = _load(monkeypatch, tmp_path)
    seen = {}

    def fake(ep, model, system, prompt, history, root, run, on_event=None, **k):
        seen.update(system=system, model=model)
        return {"reply": "done", "error": None, "steps": 0, "in": 3, "out": 2, "cost": 0.0001, "talk_only": False, "secs": 0.1,
                "messages": [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "done"}]}
    monkeypatch.setattr(m.cc_general, "run_turn", fake)
    monkeypatch.setattr(m, "_compose", lambda msg, recent, first: ("<message>\nhi\n</message>", 0))
    ev = []
    reply, sid, err = m._run_general_turn("hi", None, cc_general.validate(EP), "qwen/x", lambda k, p: ev.append(k), None, "", "")
    assert (reply, err) == ("done", False) and seen["system"] == m.LOCAL_SYSTEM and len(sid) == 32
    assert m.META["cost"] == 0.0001 and m.META["model"] == "fal · qwen/x" and ev[0] == "start"


def test_the_list_differs_per_seat_and_carries_the_words_at_rest(monkeypatch, tmp_path):
    m = _load(monkeypatch, tmp_path)
    monkeypatch.setattr(m, "_skills", lambda: [{"name": "verify", "description": "Fact-check anything. More."}])
    _turns(m, monkeypatch)
    m._turn_inner("hello", thread=None, new=True, reasoner="claude", held={"effort": {"claude": "high"}})
    m._thread_set("b1", lambda e: e.update({"ctx": 120_000, "window": 1_000_000}))
    d = m._commands_for("b1")
    c = [x["c"] for x in d["items"]]
    assert d["seat"] == "claude" and "/context" in c and "/verify" in c
    assert d["rest"] == ["12% context", "effort high"]
    loc = [x["c"] for x in m._commands_for("b1", "local")["items"]]
    assert "/posture" not in loc and "/context" not in loc and "/verify" not in loc
    cx = [x["c"] for x in m._commands_for("b1", "codex")["items"]]
    assert "/effort" in cx and "/compact" not in cx


def test_seat_command_runs_on_the_threads_session_with_plan_and_one_turn(monkeypatch, tmp_path):
    m = _load(monkeypatch, tmp_path)
    _turns(m, monkeypatch)
    m._turn_inner("hello", thread=None, new=True, reasoner="claude")
    m._thread_set("b1", lambda e: e.update({"claude": "c-1", "ctx": 90_000}))
    seen = {}

    def fake_run(cmd, *a, input=None, **kw):
        seen.update(cmd=cmd, input=input)
        return types.SimpleNamespace(stdout=json.dumps({"result": "", "session_id": "c-1", "is_error": False}), returncode=0, stderr="")
    monkeypatch.setattr(m.subprocess, "run", fake_run)
    st, d = m._seat_command("b1", "/compact keep the plan")
    assert st == 200 and d["ok"] and "Compacted" in d["text"]
    cmd = seen["cmd"]
    assert seen["input"] == "/compact keep the plan"
    assert cmd[cmd.index("--resume") + 1] == "c-1" and cmd[cmd.index("--max-turns") + 1] == "1"
    assert [cmd[i + 1] for i, a in enumerate(cmd) if a == "--permission-mode"] == ["plan"]
    assert "--dangerously-skip-permissions" not in cmd and "--append-system-prompt" not in cmd
    th = next(x for x in m._threads_load() if x["brain"] == "b1")
    assert "ctx" not in th                     # measured again on the next turn
    # refusals
    assert m._seat_command("b1", "/memory")[0] == 400
    assert m._seat_command("b1", "/compact $(id)")[0] == 400
    assert m._seat_command("nope", "/context")[0] == 404
    m._thread_set("b1", lambda e: e.pop("claude", None))
    assert m._seat_command("b1", "/context")[0] == 409
    m._thread_set("b1", lambda e: e.update({"claude": "c-1", "reasoner": "codex"}))
    assert m._seat_command("b1", "/context")[0] == 400
    m._thread_set("b1", lambda e: e.update({"reasoner": "claude"}))
    monkeypatch.setattr(m, "_run_for_thread", lambda k: object())
    assert m._seat_command("b1", "/context")[0] == 409
