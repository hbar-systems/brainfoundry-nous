"""The switchboard (SEAT-SWITCH-1, 2026-12-21): scripts/cc/cc_seats.py and its use in cc-bridge.py.

hbar 2026-12-21: "it's not that easy to switch seats ... to an open model or even codex next to it ... if I type in
"/model" and provide you with one. I don't think it's so easy to switch to some specific."

Checks: the catalog (usable seats, faded seats with the one step and its address), the loose `/model` match (short
names, families, seat words, a full Claude id, nearest names for an unknown one, never silent), the per-thread hold
(a thread keeps its seat and model, another thread keeps its own, a turn naming a model wins, the hold reaches each
seat's command line), the routes' validation, and the gate: switching never loosens a seat (no --permission-mode a
posture does not give, the Codex seat stays read-only without its gate, a model name cannot smuggle a flag).
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "cc"))
import cc_codex  # noqa: E402
import cc_seats as S  # noqa: E402

CODEX_LIST = [("gpt-6.1-terra", "GPT-6.1 Terra"), ("gpt-6.1-sol", "GPT-6.1-Sol"), ("gpt-6-astra", "GPT-6-Astra"),
              ("gpt-6-sol", "GPT-6-Sol"), ("gpt-6-luna", "GPT-6-Luna"), ("gpt-5.6-luna", "GPT-5.6-Luna")]
HERE = ["llama3.2:3b", "llama3.2:1b", "qwen2.5:1.5b-instruct-q4_K_M"]


def cat_hbar(local_on: bool = False, codex_in: bool = True):
    """hbar's brain as measured 2026-12-21: Claude signed in on fable, Codex signed in and gated, no open model set,
    the stack's Ollama answering with three small models."""
    local = ({"configured": True, "reachable": True, "model": "llama3.2:3b", "host": "127.0.0.1", "mode": "read-only", "engine": "native"}
             if local_on else {"configured": False, "model": None})
    return S.catalog(claude_in=True, claude_default="fable", codex={"installed": True, "signedIn": codex_in, "mode": "gated"},
                     codex_list=CODEX_LIST, codex_default="", local=local, local_list=HERE if local_on else [],
                     ollama_here=[] if local_on else HERE)


# ------------------------------------------------------------------ the catalog ----
def test_catalog_lists_every_seat_and_fades_the_unusable_with_one_step():
    c = cat_hbar()
    seats = {s["seat"]: s for s in c["seats"]}
    assert list(seats) == ["claude", "codex", "local"]
    assert seats["claude"]["usable"] and [m["id"] for m in seats["claude"]["models"]] == ["fable", "opus", "sonnet", "haiku"]
    assert next(m for m in seats["claude"]["models"] if m["default"])["id"] == "fable"
    assert seats["codex"]["usable"] and seats["codex"]["mode"] == "gated" and len(seats["codex"]["models"]) == 6
    lo = seats["local"]
    assert lo["usable"] is False and lo["route"] == "/terminal"
    assert "set-env.sh CC_PRIVATE" in lo["step"] and "3 models" in lo["step"]
    assert [m["id"] for m in lo["models"]] == HERE and all(m["usable"] is False for m in lo["models"])


def test_codex_not_signed_in_or_missing_says_the_step_and_where():
    c = S.catalog(claude_in=True, claude_default="", codex={"installed": True, "signedIn": False}, codex_list=[], codex_default="",
                  local={}, local_list=[], ollama_here=[])
    cx = c["seats"][1]
    assert cx["usable"] is False and cx["why"] == "not signed in" and cx["route"] == "/claude/?arg=codex-login"
    c = S.catalog(claude_in=False, claude_default="", codex={"installed": False}, codex_list=[], codex_default="",
                  local={}, local_list=[], ollama_here=[])
    assert c["seats"][0]["usable"] is False and c["seats"][0]["route"] == "/talk"
    assert "install-codex.sh" in c["seats"][1]["step"] and c["seats"][1]["route"] == "/terminal"
    assert "CC_LOCAL_BASE_URL" in c["seats"][2]["step"]          # no Ollama here either: an endpoint of one's own


def test_codex_models_come_from_the_cli_cache_by_priority(tmp_path):
    f = tmp_path / "models_cache.json"
    f.write_text(json.dumps({"models": [{"slug": "b", "display_name": "B", "visibility": "list", "priority": 2},
                                        {"slug": "hidden", "visibility": "hide", "priority": 0},
                                        {"slug": "a", "display_name": "A", "visibility": "list", "priority": 1},
                                        {"slug": "--yolo", "visibility": "list", "priority": 3}]}))
    assert S.codex_models(f) == [("a", "A"), ("b", "B")]
    assert S.codex_models(tmp_path / "missing.json") == []


def test_endpoint_models_reads_openai_list_and_fails_soft():
    class R:
        def __init__(self, body): self.body = body
        def read(self): return self.body
        def __enter__(self): return self
        def __exit__(self, *a): return False
    seen = {}

    def opener(req, timeout):
        seen["auth"] = req.headers.get("Authorization")
        return R(json.dumps({"data": [{"id": "llama3.2:3b"}, {"id": "qwen"}]}).encode())
    assert S.endpoint_models("http://h:1/v1", "k", opener=opener) == ["llama3.2:3b", "qwen"]
    assert seen["auth"] == "Bearer k"

    def down(req, timeout):
        raise OSError("refused")
    assert S.endpoint_models("http://h:1/v1", opener=down) is None
    assert S.endpoint_models("") is None


# -------------------------------------------------------------- /model matching ----
@pytest.mark.parametrize("q,seat,model", [
    ("opus", "claude", "opus"), ("Sonnet", "claude", "sonnet"), ("fable", "claude", "fable"), ("claude opus", "claude", "opus"),
    ("codex", "codex", ""), ("gpt", "codex", ""), ("chatgpt", "codex", ""), ("claude", "claude", ""),
    ("gpt-6", "codex", "gpt-6-astra"),          # the family: gpt-6-*, not gpt-6.1-*
    ("gpt-6.1", "codex", "gpt-6.1-terra"), ("sol", "codex", "gpt-6.1-sol"), ("codex luna", "codex", "gpt-6-luna"),
    ("gpt 6 sol", "codex", "gpt-6-sol"), ("GPT-6.1-Sol", "codex", "gpt-6.1-sol"),
    ("claude-opus-5-5", "claude", "claude-opus-5-5"),   # a full Claude id the list does not carry passes through
])
def test_loose_match_picks(q, seat, model):
    p = S.match(q, cat_hbar())["pick"]
    assert p and p["seat"] == seat and p["model"] == model and p["usable"] is True, p


def test_open_model_words_reach_the_local_seat_and_say_why_when_off():
    for q in ("open", "local", "ollama", "open model", "private"):
        p = S.match(q, cat_hbar())["pick"]
        assert p["seat"] == "local" and p["usable"] is False and "set-env.sh" in p["step"] and p["route"] == "/terminal", q
    p = S.match("llama", cat_hbar())["pick"]
    assert p["seat"] == "local" and p["model"] == "llama3.2:3b" and p["usable"] is False
    p = S.match("llama 1b", cat_hbar(local_on=True))["pick"]
    assert p["seat"] == "local" and p["model"] == "llama3.2:1b" and p["usable"] is True
    p = S.match("open", cat_hbar(local_on=True))["pick"]
    assert p["seat"] == "local" and p["model"] == "" and p["usable"] is True


def test_unknown_name_answers_with_the_nearest_never_silently():
    d = S.match("gtp6", cat_hbar())
    assert d["pick"] is None and d["nearest"] and all(n.startswith("Codex · GPT-6") for n in d["nearest"])
    assert d["line"].startswith("No model called 'gtp6' here. Nearest: ")
    d = S.match("zzzzzz", cat_hbar())
    assert d["pick"] is None and d["nearest"]       # nothing near: the usable seats are named
    assert S.match("opsu", cat_hbar())["nearest"][0] == "Claude · Opus"


def test_default_is_the_current_seats_default_and_unsigned_codex_is_refused():
    assert S.match("default", cat_hbar(), "codex")["pick"] == {"seat": "codex", "model": "", "label": "Codex", "usable": True}
    assert S.match("", cat_hbar(), "claude")["pick"]["seat"] == "claude"
    p = S.match("gpt-6", cat_hbar(codex_in=False))["pick"]
    assert p["usable"] is False and p["why"] == "not signed in" and p["route"] == "/claude/?arg=codex-login"


def test_labels():
    c = cat_hbar()
    assert S.label("codex", "gpt-6.1-sol", c) == "Codex · GPT-6.1-Sol"
    assert S.label("claude", "opus", c) == "Claude · Opus"
    assert S.label("claude", "", c) == "Claude"
    assert S.label("local", "llama3.2:3b") == "Any model · llama3.2:3b"


# -------------------------------------------------------------- the per-thread hold ----
def test_model_pick_and_hold():
    e = {}
    S.hold(e, "codex", "gpt-6-sol")
    assert e == {"reasoner": "codex", "models": {"codex": "gpt-6-sol"}}
    S.hold(e, "claude", "opus")
    assert e["reasoner"] == "claude" and e["models"] == {"codex": "gpt-6-sol", "claude": "opus"}
    assert S.model_pick(None, e, "codex") == "gpt-6-sol"          # back on Codex, its model is still held
    assert S.model_pick(None, e, "local") == ""
    assert S.model_pick("haiku", e, "claude") == "haiku"          # a turn naming a model wins
    assert S.model_pick("", e, "claude") == ""                    # "" = the seat's default
    assert S.model_pick("--dangerously-skip-permissions x", e, "claude") == ""
    S.hold(e, "claude", "")
    assert e["models"] == {"codex": "gpt-6-sol"}
    S.hold(e, "codex", "")
    assert "models" not in e


def _load(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("CC_CWD", str(tmp_path / "brain"))
    monkeypatch.delenv("BRAIN_API_KEY", raising=False)
    monkeypatch.delenv("CC_HANDS_USER", raising=False)
    monkeypatch.delenv("CC_MODEL", raising=False)
    monkeypatch.setenv("CC_CODEX_BIN", str(tmp_path / "nowhere" / "codex"))
    (tmp_path / "brain").mkdir(exist_ok=True)
    spec = importlib.util.spec_from_file_location("cc_bridge", ROOT / "scripts" / "cc" / "cc-bridge.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["cc_bridge"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_a_thread_holds_its_seat_and_model_and_another_thread_keeps_its_own(monkeypatch, tmp_path):
    m = _load(monkeypatch, tmp_path)
    calls = []
    monkeypatch.setattr(m, "_run_turn", lambda msg, sid, **kw: (calls.append(("claude", kw.get("model"))) or ("c", "c-1", False)))
    monkeypatch.setattr(m, "_run_codex_turn", lambda msg, sid, **kw: (calls.append((kw.get("seat"), kw.get("model"))) or ("x", "x-1", False)))
    sid = iter(["b1", "b2"])
    monkeypatch.setattr(m, "_brain_api", lambda method, path, body=None: {"session_id": next(sid)} if path == "/sessions" else {})
    monkeypatch.setattr(m, "_recent", lambda msg, fresh: "")

    # a new thread on Codex, GPT-6-Sol: the model reaches the seat and is held on the thread
    status, payload = m._turn_inner("hello", thread=None, new=True, reasoner="codex", model="gpt-6-sol")
    assert status == 200 and calls[-1] == ("codex", "gpt-6-sol")
    assert payload["reasoner"] == "codex" and payload["seat_model"] == "gpt-6-sol" and payload["seat_label"] == "Codex · gpt-6-sol"
    th = next(x for x in m._threads_load() if x["brain"] == "b1")
    assert th["reasoner"] == "codex" and th["models"] == {"codex": "gpt-6-sol"}

    # the next turn names nothing: same seat, same model
    m._turn_inner("again", thread="b1", new=False)
    assert calls[-1] == ("codex", "gpt-6-sol")

    # a second thread on Claude Opus does not touch the first
    m._turn_inner("other", thread=None, new=True, reasoner="claude", model="opus")
    assert calls[-1] == ("claude", "opus")
    m._turn_inner("again", thread="b1", new=False)
    assert calls[-1] == ("codex", "gpt-6-sol")
    m._turn_inner("again 2", thread="b2", new=False)
    assert calls[-1] == ("claude", "opus")

    # switched from the composer without a turn (POST /cc/seats/hold): the next turn uses it
    assert m._seats_hold("b1", "claude", "haiku")["reasoner"] == "claude"
    m._turn_inner("now", thread="b1", new=False)
    assert calls[-1] == ("claude", "haiku")
    # back to Codex on its default: the held Codex model is cleared, Claude's kept
    m._seats_hold("b1", "codex", "")
    m._turn_inner("now 2", thread="b1", new=False)
    assert calls[-1] == ("codex", "")
    th = next(x for x in m._threads_load() if x["brain"] == "b1")
    assert th["models"] == {"claude": "haiku"}
    assert m._seats_hold("nope", "codex", "") is None


def test_held_model_reaches_the_command_lines(monkeypatch, tmp_path):
    m = _load(monkeypatch, tmp_path)
    monkeypatch.setenv("CC_MODEL", "fable")
    seen = {}

    def fake_stream(cmd, *a, **kw):
        seen["cmd"] = cmd
        raise RuntimeError("stop here")
    for name in ("_run_stream", "_stream_turn", "_run_reasoner_stream"):
        if hasattr(m, name):
            monkeypatch.setattr(m, name, fake_stream)
    monkeypatch.setattr(m.subprocess, "Popen", lambda cmd, *a, **kw: (seen.setdefault("cmd", cmd), (_ for _ in ()).throw(RuntimeError("stop")))[1])
    monkeypatch.setattr(m.subprocess, "run", lambda cmd, *a, **kw: (seen.setdefault("cmd", cmd), (_ for _ in ()).throw(RuntimeError("stop")))[1])
    prices = {"value": None}   # LASTDAY-MENDER: the CLI's price list, which turns an alias into its full id
    monkeypatch.setattr(m, "_claude_prices", lambda fresh=False: prices["value"])
    for model, want, listed in (("opus", "opus", None), ("", "fable", None),
                                ("opus", "claude-opus-5-6", {"claude-opus-5-5": 20, "claude-opus-5-6": 20, "claude-fable-5-2": 40}),
                                ("", "claude-fable-5-2", {"claude-opus-5-6": 20, "claude-fable-5-2": 40})):
        prices["value"] = listed
        seen.clear()
        try:
            m._run_turn("hi", None, model=model)
        except Exception:
            pass
        cmd = seen.get("cmd") or []
        assert cmd and cmd[cmd.index("--model") + 1] == want, cmd
        assert "--dangerously-skip-permissions" not in cmd
    # Codex: the thread's model goes to -m, the command stays read-only (no gate here)
    cmd = cc_codex.build_cmd("/x/codex", "/w", None, "gpt-6-sol")
    assert cmd[cmd.index("-m") + 1] == "gpt-6-sol"
    cc_codex.assert_restrictive(cmd)
    with pytest.raises(cc_codex.Unsafe):
        cc_codex.build_cmd("/x/codex", "/w", None, "--yolo")


def test_switching_never_loosens_the_posture(monkeypatch, tmp_path):
    """The model is the only thing a switch changes on the Claude seat: --permission-mode appears only as the posture
    gives it, whatever model the thread holds."""
    m = _load(monkeypatch, tmp_path)
    seen = []
    monkeypatch.setattr(m.subprocess, "Popen", lambda cmd, *a, **kw: (seen.append(cmd), (_ for _ in ()).throw(RuntimeError("stop")))[1])
    monkeypatch.setattr(m.subprocess, "run", lambda cmd, *a, **kw: (seen.append(cmd), (_ for _ in ()).throw(RuntimeError("stop")))[1])
    for model in ("opus", "haiku", ""):
        try:
            m._run_turn("hi", None, model=model)
        except Exception:
            pass
    assert seen
    for cmd in seen:
        assert "bypassPermissions" not in cmd and "--dangerously-skip-permissions" not in cmd
        if "--permission-mode" in cmd:
            assert m._posture_current() == "auto"


def test_chat_route_refuses_a_model_that_is_not_a_name():
    for bad in ("a b", "--x; rm", "x" * 90, "a'b"):
        assert not S.MODEL_OK.match(bad), bad
    for ok in ("opus", "gpt-6.1-sol", "llama3.2:3b", "claude-opus-5-5[1m]", "org/model-7b"):
        assert S.MODEL_OK.match(ok), ok
