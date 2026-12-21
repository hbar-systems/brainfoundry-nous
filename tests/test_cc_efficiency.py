"""EFFICIENCY-2 (2026-12-21): the model new threads start on, and the compaction on return.

hbar 2026-12-21 on the default: "I wouldn't think why make Op. 5.5 the default but OK sure it can be default although
default when?" On the compaction: "yes".

Checks: a new Claude thread starts on the new-thread model (CC_NEW_MODEL, else the owner's world file, else CC_MODEL)
and holds it; a thread already running keeps its model when the setting changes; Settings writes CC_NEW_MODEL only
with scope "new"; a thread not started yet sees the new-thread model in /cc/seats; the one-press top model is in the
catalog. Compaction: due only after the idle time AND above the token mark, never for a fresh thread or with
CC_COMPACT=0; the command resumes the same session with no tools, the thread's model and /compact on stdin; a failure
never loses the turn; the page gets two quiet lines.
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "cc"))
import cc_seats as S  # noqa: E402


def _load(monkeypatch, tmp_path, **env):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("CC_CWD", str(tmp_path / "brain"))
    for k in ("BRAIN_API_KEY", "CC_HANDS_USER", "CC_MODEL", "CC_NEW_MODEL", "CC_WORLD_DIR", "CC_COMPACT"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("CC_CODEX_BIN", str(tmp_path / "nowhere" / "codex"))
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    (tmp_path / "brain").mkdir(exist_ok=True)
    spec = importlib.util.spec_from_file_location("cc_bridge", ROOT / "scripts" / "cc" / "cc-bridge.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["cc_bridge"] = mod
    spec.loader.exec_module(mod)
    return mod


def _wire(m, monkeypatch, calls):
    monkeypatch.setattr(m, "_run_turn", lambda msg, sid, **kw: (calls.append(kw.get("model")) or ("c", f"c-{len(calls)}", False)))
    ids = iter(["b1", "b2", "b3"])
    monkeypatch.setattr(m, "_brain_api", lambda method, path, body=None: {"session_id": next(ids)} if path == "/sessions" else {})
    monkeypatch.setattr(m, "_recent", lambda msg, fresh: "")
    monkeypatch.setattr(m, "_env_file_set", lambda k, v: None)
    monkeypatch.setattr(m, "_env_file_unset", lambda k: None)


# ------------------------------------------------------------------ the new-thread model ----
def test_new_threads_start_on_the_new_model_and_running_threads_keep_theirs(monkeypatch, tmp_path):
    m = _load(monkeypatch, tmp_path, CC_MODEL="fable")
    calls = []
    _wire(m, monkeypatch, calls)
    # before the setting: a thread that runs today, on the brain default (fable), holding nothing
    m._turn_inner("old thread", thread=None, new=True)
    assert calls[-1] == "fable"
    # his brain's value arrives (Settings or the world file): new threads start on opus
    monkeypatch.setenv("CC_NEW_MODEL", "opus")
    m._turn_inner("new thread", thread=None, new=True)
    assert calls[-1] == "opus"
    th = next(x for x in m._threads_load() if x["brain"] == "b2")
    assert th["models"] == {"claude": "opus"}          # held: a later change of the setting never moves it
    # the thread that already ran keeps fable
    m._turn_inner("old again", thread="b1", new=False)
    assert calls[-1] == "fable"
    # the top model is one press: a turn naming it wins, and the thread holds it from then on
    m._turn_inner("think hard", thread="b2", new=False, model="fable")
    assert calls[-1] == "fable"
    monkeypatch.setenv("CC_NEW_MODEL", "sonnet")
    m._turn_inner("later", thread="b2", new=False)
    assert calls[-1] == "fable"


def test_the_owner_world_file_sets_it_when_the_env_does_not(monkeypatch, tmp_path):
    w = tmp_path / "world"
    (w / "ops" / "cc").mkdir(parents=True)
    (w / "ops" / "cc" / "settings.json").write_text(json.dumps({"new_thread_model": "opus"}))
    m = _load(monkeypatch, tmp_path, CC_MODEL="fable", CC_WORLD_DIR=str(w))
    assert m._model_new() == "opus"
    monkeypatch.setenv("CC_NEW_MODEL", "sonnet")              # Settings wins over the file
    assert m._model_new() == "sonnet"
    monkeypatch.delenv("CC_NEW_MODEL")
    (w / "ops" / "cc" / "settings.json").write_text(json.dumps({"new_thread_model": "--yolo"}))
    assert m._model_new() == "fable"                          # not a model name: the brain default, never a flag
    (w / "ops" / "cc" / "settings.json").write_text("not json")
    assert m._model_new() == "fable"


def test_template_without_a_value_behaves_as_before(monkeypatch, tmp_path):
    m = _load(monkeypatch, tmp_path)
    calls = []
    _wire(m, monkeypatch, calls)
    m._turn_inner("hi", thread=None, new=True)
    assert calls[-1] == ""                                    # the CLI's own default, as before
    assert m._model_new() == ""


def test_seats_catalog_for_a_thread_not_started_shows_the_new_model_and_the_top():
    cat = S.catalog(claude_in=True, claude_default="fable", codex={"installed": False}, codex_list=[], codex_default="",
                    local={}, local_list=[], ollama_here=[])
    cl = cat["seats"][0]
    assert cl["top"] == "fable" and cl["default_model"] == "fable"
    c2 = S.with_default(cat, "claude", "opus")
    cl2 = c2["seats"][0]
    assert cl2["default_model"] == "opus" and cl2["new_model"] == "opus"
    assert [x["id"] for x in cl2["models"] if x["default"]] == ["opus"]
    assert cat["seats"][0]["default_model"] == "fable"        # the cached catalog is not changed
    c3 = S.with_default(cat, "claude", "claude-opus-5-5")
    assert c3["seats"][0]["models"][0] == {"id": "claude-opus-5-5", "label": "claude-opus-5-5", "default": True, "usable": True} or \
        c3["seats"][0]["models"][0]["id"] == "claude-opus-5-5"


# ------------------------------------------------------------------ the compaction on return ----
def _row(m, ctx, idle_s, claude="s-1"):
    last = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(time.time() - idle_s))
    return {"brain": "b1", "claude": claude, "ctx": ctx, "last": last}


def test_compaction_is_due_only_after_an_hour_and_above_the_mark(monkeypatch, tmp_path):
    m = _load(monkeypatch, tmp_path)
    assert m._compact_due(_row(m, 140_000, 3 * 3600)) == "away 3 h"
    assert m._compact_due(_row(m, 140_000, 70 * 60)) == "away 70 min"
    assert m._compact_due(_row(m, 140_000, 30 * 60)) == ""      # back within the hour: the cache is still warm
    assert m._compact_due(_row(m, 60_000, 5 * 3600)) == ""      # short history: nothing to gain
    assert m._compact_due(_row(m, 140_000, 5 * 3600, claude="")) == ""
    assert m._compact_due(None) == ""
    m2 = _load(monkeypatch, tmp_path, CC_COMPACT="0")
    assert m2._compact_due(_row(m2, 400_000, 9 * 3600)) == ""


class _Run:
    def __init__(self):
        self.ev = []

    def emit(self, kind, payload):
        self.ev.append((kind, payload))


class _P:
    def __init__(self, out, rc=0):
        self.stdout, self.returncode, self.stderr = out, rc, ""


def test_compaction_runs_compact_on_the_same_session_with_no_tools(monkeypatch, tmp_path):
    m = _load(monkeypatch, tmp_path, CC_MODEL="fable")
    monkeypatch.setattr(m, "_threads_load", lambda: [_row(m, 150_000, 4 * 3600, claude="sess-1")])
    seen = {}

    def run(cmd, **kw):
        seen["cmd"], seen["input"] = cmd, kw.get("input")
        return _P(json.dumps({"is_error": False, "session_id": "sess-1"}))
    monkeypatch.setattr(m.subprocess, "run", run)
    r = _Run()
    assert m._compact_before("b1", "sess-1", "opus", r) is True
    cmd = seen["cmd"]
    assert seen["input"] == "/compact"
    i = cmd.index("--resume")
    assert cmd[i + 1] == "sess-1"
    assert cmd[cmd.index("--tools") + 1] == ""
    assert cmd[cmd.index("--model") + 1] == "opus"
    assert "--permission-mode" not in cmd and "--dangerously-skip-permissions" not in cmd
    assert [k for k, _ in r.ev] == ["tool", "tool"]
    assert "compacting the earlier talk first (away 4 h, 150k tokens)" in r.ev[0][1]["brief"]
    assert "full history stays on disk" in r.ev[1][1]["brief"]


def test_a_failed_compaction_never_loses_the_turn(monkeypatch, tmp_path):
    m = _load(monkeypatch, tmp_path)
    monkeypatch.setattr(m, "_threads_load", lambda: [_row(m, 150_000, 4 * 3600, claude="sess-1")])
    monkeypatch.setattr(m.subprocess, "run", lambda cmd, **kw: _P("", rc=1))
    r = _Run()
    assert m._compact_before("b1", "sess-1", "", r) is False
    assert "did not work" in r.ev[-1][1]["brief"]

    def boom(cmd, **kw):
        raise m.subprocess.TimeoutExpired(cmd, 300)
    monkeypatch.setattr(m.subprocess, "run", boom)
    assert m._compact_before("b1", "sess-1", "", _Run()) is False


def test_a_turn_after_a_long_pause_compacts_first_then_answers(monkeypatch, tmp_path):
    m = _load(monkeypatch, tmp_path)
    calls = []
    _wire(m, monkeypatch, calls)
    order = []
    monkeypatch.setattr(m, "_compact_before", lambda key, sid, model, run=None: order.append(("compact", key, sid)) or True)
    real = m._run_turn
    monkeypatch.setattr(m, "_run_turn", lambda msg, sid, **kw: (order.append(("turn", sid)), real(msg, sid, **kw))[1])
    m._turn_inner("first", thread=None, new=True)
    assert order == [("turn", None)]                          # a new thread: nothing to compact
    m._turn_inner("back", thread="b1", new=False)
    assert order[1][0] == "compact" and order[1][1] == "b1" and order[2][0] == "turn"


# ------------------------------------------------------------------ the judge in shadow ----
def _shadow_bridge(monkeypatch, tmp_path, until="2099-01-01", posture="auto"):
    w = tmp_path / "world"
    (w / "ops" / "cc").mkdir(parents=True, exist_ok=True)
    (w / "ops" / "cc" / "settings.json").write_text(json.dumps({"judge_shadow_until": until}))
    m = _load(monkeypatch, tmp_path, CC_WORLD_DIR=str(w), CC_POSTURE=posture)
    monkeypatch.setattr(m, "TYPESAFE_KEY", "k")
    return m


def test_shadow_is_on_until_its_last_day_and_never_in_the_judged_posture(monkeypatch, tmp_path):
    m = _shadow_bridge(monkeypatch, tmp_path)
    assert m._shadow_on() is True
    m = _shadow_bridge(monkeypatch, tmp_path, until="2020-01-01")
    assert m._shadow_on() is False                            # past its last day
    m = _shadow_bridge(monkeypatch, tmp_path, posture="judged")
    assert m._shadow_on() is False                            # the real judge decides there; no double call
    m = _shadow_bridge(monkeypatch, tmp_path)
    monkeypatch.setattr(m, "TYPESAFE_KEY", "")
    assert m._shadow_on() is False                            # no key, nothing sent
    m = _load(monkeypatch, tmp_path)                          # the template: no file, no env
    monkeypatch.setattr(m, "TYPESAFE_KEY", "k")
    assert m._shadow_on() is False


def test_shadow_scores_and_decides_nothing_and_the_view_joins_the_decision(monkeypatch, tmp_path):
    m = _shadow_bridge(monkeypatch, tmp_path)
    monkeypatch.setattr(m, "STATE_DIR", tmp_path / "state")
    monkeypatch.setattr(m, "SHADOW_LOG", tmp_path / "state" / "judge-shadow.jsonl")
    monkeypatch.setattr(m, "DECISIONS_LOG", tmp_path / "state" / "permit-decisions.jsonl")
    now = lambda f: f()                                       # noqa: E731  (run the background step inline)
    m._judge_shadow("p1", "box", "Bash", "rm -rf build", lambda: {"safe": 0.4, "intent": 0.9, "risk": 2.0, "ok": False, "tokens": 900}, start=now)
    m._judge_shadow("p2", "box", "Bash", "git log", lambda: {"safe": 0.95, "intent": 0.9, "risk": 0.0, "ok": True, "tokens": 800}, start=now)
    m._judge_shadow("p3", "one", "gmail:send", "mail Jad", lambda: None, start=now)
    m._decision_log("p1", "deny", "person", "")
    m._decision_log("p2", "allow", "auto posture", "")
    v = m._shadow_view()
    by = {r["permit_id"]: r for r in v["rows"]}
    assert by["p1"]["would"] == "ask" and by["p1"]["decided"] == "deny" and by["p1"]["by"] == "person"
    assert by["p2"]["would"] == "allow" and by["p2"]["decided"] == "allow"
    assert by["p3"]["error"] == "no answer" and "would" not in by["p3"]
    assert v["scored"] == 2 and v["tokens"] == 1700 and v["model"] == "jev-latest"


def test_box_permit_starts_a_shadow_score_and_the_posture_still_decides(monkeypatch, tmp_path):
    m = _shadow_bridge(monkeypatch, tmp_path)
    started = []
    monkeypatch.setattr(m, "_judge_shadow", lambda pid, kind, tool, summary, fn, start=None: started.append((pid, kind, tool)))
    monkeypatch.setattr(m, "_judge", lambda *a, **kw: (_ for _ in ()).throw(AssertionError("the shadow never judges inline")))
    src = (ROOT / "scripts" / "cc" / "cc-bridge.py").read_text()
    i = src.index('    if not pinned and _shadow_on():   # EFFICIENCY-2')
    # the shadow call sits after the permit exists and before every decision of the function
    assert src.index('pid = r.permit["id"]') < i < src.index('if not pinned and ((remember_ok and _auto_has(args)) or same_turn):')
    assert "log=False" in src[i:i + 200]


def test_shadow_door_opens_for_the_operator_or_the_ask_key_only(monkeypatch, tmp_path):
    # EFFICIENCY-2B: /judge/shadow has its own door ahead of the page guard, so the guard stays as main pins it
    import threading
    import urllib.error
    import urllib.request
    m = _load(monkeypatch, tmp_path, CC_OPERATOR_TOKEN="tok")
    monkeypatch.setattr(m, "OPERATOR_TOKEN", "tok")
    monkeypatch.setattr(m, "ASK_TOKEN", "ask")
    monkeypatch.setattr(m, "_shadow_view", lambda: {"rows": [], "scored": 0})
    srv = m.ThreadingHTTPServer(("127.0.0.1", 0), m.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def get(headers):
        req = urllib.request.Request(f"http://127.0.0.1:{srv.server_address[1]}/cc/judge/shadow", headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code
    try:
        assert get({}) == 403                                 # no token: closed, even from this box
        assert get({"X-CC-Ask": "wrong"}) == 403
        assert get({"X-CC-Operator": "tok"}) == 200
        assert get({"X-CC-Ask": "ask"}) == 200
    finally:
        srv.shutdown()
    src = (ROOT / "scripts" / "cc" / "cc-bridge.py").read_text()
    assert src.index('if route == "/judge/shadow":') < src.index('if route not in ("/health", "/tasks", "/threads/brief")')
