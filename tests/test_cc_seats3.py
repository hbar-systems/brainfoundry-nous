"""tests/test_cc_seats3.py: every seat opens to the models its provider offers (SEATS-3, 2026-12-21).

hbar, verbatim, on the seat row "● Codex · GPT-6.1-Sol ▴ | Claude | Open.": "why does this have GPT six but Claude doesn't
have the model ... not just the seat that you're changing in terms of claude or codez but the actual model is there too
also thats offered by the closed source companies".

Checks: the Claude CLI's own price list becomes the four aliases (newest id each, a line from the price rank) and the
older ids; the Codex CLI's catalog keeps its "list" models with its own lines, retirements dated and faded once past,
API-key-only refusals; open models get a line from their size; a refusal in the CLIs' own words (measured) is found,
remembered by the bridge, faded in the list with the reason, cleared by a turn that answers, and never held on the
thread; the catalog route carries all of it; the gate is not touched by any of it.
"""
from __future__ import annotations

import importlib.util
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "cc"))
import cc_seats as S  # noqa: E402

# measured on the box 2026-12-21 (the Claude CLI's additionalModelCostsCache, output USD per million tokens)
PRICES = {"claude-fable-5": 50, "claude-fable-5-1": 50, "claude-fable-5-2": 40, "claude-haiku-4-5-20251001": 5,
          "claude-haiku-5-5": 0.5, "claude-opus-4-5-20251101": 25, "claude-opus-4-8": 25, "claude-opus-5-5": 20,
          "claude-sonnet-4-6": 15, "claude-sonnet-5-5": 10, "not-a-claude": 1, "claude-opus-5 --yolo": 1}
# `codex debug models`, trimmed (2026-12-21)
CODEX_ROWS = [
    {"slug": "gpt-reserve", "visibility": "hide", "priority": 1, "description": "Fast and affordable agentic coding model."},
    {"slug": "gpt-6.1-terra", "display_name": "GPT-6.1 Terra", "visibility": "list", "priority": 2, "supported_in_api": True,
     "description": "Efficient model that excels at visual understanding and computer use."},
    {"slug": "gpt-6.1-sol", "display_name": "GPT-6.1-Sol", "visibility": "list", "priority": 3, "supported_in_api": False,
     "description": "Previous generation model for coding and everyday work."},
    {"slug": "gpt-5.6-terra", "display_name": "GPT-5.6 Terra", "visibility": "list", "priority": 8,
     "description": "Legacy balanced model for agentic coding.",
     "upgrade": {"model": "gpt-6.1-terra", "retirement_at": "2026-12-23T20:00:00Z"}},
]


def test_claude_aliases_are_the_newest_of_each_family_with_a_line_from_the_price_rank():
    rows = S.claude_models(PRICES)
    main = [r for r in rows if not r.get("older")]
    assert [(r["id"], r["full"], r["version"]) for r in main] == [
        ("fable", "claude-fable-5-2", "5.2"), ("opus", "claude-opus-5-5", "5.5"),
        ("sonnet", "claude-sonnet-5-5", "5.5"), ("haiku", "claude-haiku-5-5", "5.5")]
    lines = {r["id"]: r["line"] for r in main}
    assert lines["fable"].startswith("strongest") and "80x Haiku" in lines["fable"]
    assert lines["opus"].startswith("strong, for hard work") and lines["sonnet"].startswith("balanced")
    assert lines["haiku"].startswith("fastest and cheapest")
    older = [r["id"] for r in rows if r.get("older")]
    assert "claude-opus-4-8" in older and "claude-fable-5" in older and "not-a-claude" not in older
    assert all(S.MODEL_OK.match(r["id"]) for r in rows)
    assert next(r for r in rows if r["id"] == "claude-opus-4-5-20251101")["label"] == "Opus 4.5"
    assert S.claude_models(None) is None and S.claude_models({}) is None


def test_catalog_with_the_live_claude_list_marks_the_default_and_keeps_the_aliases_first():
    c = S.catalog(claude_in=True, claude_default="fable", codex={}, codex_list=[], codex_default="", local={}, local_list=[],
                  ollama_here=[], claude_list=S.claude_models(PRICES))
    cl = c["seats"][0]["models"]
    assert [m["id"] for m in cl[:4]] == ["fable", "opus", "sonnet", "haiku"] and cl[0]["default"] and cl[0]["line"]
    assert all(m.get("older") for m in cl[4:])
    # without the live list: the four aliases still carry a line each
    c = S.catalog(claude_in=True, claude_default="", codex={}, codex_list=[], codex_default="", local={}, local_list=[], ollama_here=[])
    assert all(m["line"] for m in c["seats"][0]["models"])


def test_codex_rows_keep_the_clis_own_lines_and_date_retirements():
    before = time.mktime(time.strptime("2026-12-21", "%Y-%m-%d"))
    rows = S.codex_rows(CODEX_ROWS, method="chatgpt", now=before)
    assert [r["id"] for r in rows] == ["gpt-6.1-terra", "gpt-6.1-sol", "gpt-5.6-terra"]      # hidden ones stay hidden
    assert rows[0]["line"] == "Efficient model that excels at visual understanding and computer use"
    assert rows[2]["usable"] and "retires 2026-12-23, then gpt-6.1-terra" in rows[2]["line"]
    after = time.mktime(time.strptime("2026-12-24", "%Y-%m-%d"))
    gone = S.codex_rows(CODEX_ROWS, method="chatgpt", now=after)[2]
    assert gone["usable"] is False and gone["why"] == "retired on 2026-12-23; use gpt-6.1-terra"
    key = S.codex_rows(CODEX_ROWS, method="api-key", now=before)
    assert key[1]["usable"] is False and "ChatGPT sign-in" in key[1]["why"] and key[0]["usable"]
    c = S.catalog(claude_in=True, claude_default="", codex={"installed": True, "signedIn": True}, codex_list=rows,
                  codex_default="gpt-6.1-terra", local={}, local_list=[], ollama_here=[])
    cx = c["seats"][1]["models"]
    assert cx[0]["default"] and not cx[1]["default"] and cx[0]["line"]


def test_codex_rows_from_text_or_file(tmp_path):
    assert S.codex_rows_from(json.dumps({"models": CODEX_ROWS})) == CODEX_ROWS
    f = tmp_path / "models_cache.json"
    f.write_text(json.dumps({"models": CODEX_ROWS}))
    assert S.codex_rows_from(f) == CODEX_ROWS
    assert S.codex_rows_from("not json") == [] and S.codex_rows_from(tmp_path / "none.json") == []


def test_open_lines_from_the_size_in_the_name():
    assert S.open_line("llama3.2:3b", True) == "3B: small and fast, for short simple answers; runs on this box's processor"
    assert S.open_line("qwen2.5:1.5b-instruct-q4_K_M").startswith("1.5B: small")
    assert S.open_line("qwen/qwen3-30b-a3b-instruct-2507").startswith("30B: large")
    assert S.open_line("mistral-nemo") == "an open model"
    c = S.catalog(claude_in=True, claude_default="", codex={}, codex_list=[], codex_default="", local={}, local_list=[],
                  ollama_here=["llama3.2:1b"])
    assert c["seats"][2]["models"][0]["line"].startswith("1B: small")


def test_refusals_in_the_clis_own_words():
    claude = ("There's an issue with the selected model (claude-opus-4-1). It may not exist or you may not have access to it. "
              "Run --model to pick a different model.")
    codex = ('ERROR: {"type":"error","status":400,"error":{"type":"invalid_request_error","message":"The \'gpt-6-astra\' model '
             'is not supported when using Codex with a ChatGPT account.","code":"model_not_found"}}')
    assert "cannot use it" in S.refusal(claude, "claude", "claude-opus-4-1")
    assert S.refusal(claude, "claude", "opus") is None          # the error names another model than the turn ran
    assert S.refusal(claude, "codex") is None
    assert "ChatGPT account" in S.refusal(codex, "codex", "gpt-6-astra")
    assert S.refusal("an ordinary answer about models", "claude") is None


def test_fade_marks_refused_models_with_the_reason_and_match_says_it():
    c = S.catalog(claude_in=True, claude_default="fable", codex={"installed": True, "signedIn": True},
                  codex_list=[("gpt-6-astra", "GPT-6-Astra"), ("gpt-6-sol", "GPT-6-Sol")], codex_default="", local={},
                  local_list=[], ollama_here=[], claude_list=S.claude_models(PRICES))
    S.fade(c, {"codex:gpt-6-astra": {"why": "this ChatGPT account cannot use it in Codex"},
               "claude:claude-opus-5-5": {"why": "no access"}})
    cx = {m["id"]: m for m in c["seats"][1]["models"]}
    assert cx["gpt-6-astra"]["usable"] is False and cx["gpt-6-astra"]["why"].startswith("this ChatGPT account")
    assert cx["gpt-6-sol"]["usable"]
    op = next(m for m in c["seats"][0]["models"] if m["id"] == "opus")      # refused by its full id: the alias fades too
    assert op["usable"] is False and op["why"] == "no access"
    p = S.match("astra", c)["pick"]
    assert p["usable"] is False and p["why"] == "this ChatGPT account cannot use it in Codex"
    assert S.match("sol", c)["pick"]["usable"]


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


def test_the_bridge_remembers_a_refusal_and_clears_it_when_the_model_answers(monkeypatch, tmp_path):
    m = _load(monkeypatch, tmp_path)
    monkeypatch.setattr(m, "REFUSED_FILE", tmp_path / "refusals.json")
    said = "There's an issue with the selected model (opus). It may not exist or you may not have access to it."
    assert m._refused_note("claude", "opus", said, True)
    assert "claude:opus" in json.loads((tmp_path / "refusals.json").read_text())
    assert m._refused_note("claude", "opus", "fine", False) is None
    assert "claude:opus" not in json.loads((tmp_path / "refusals.json").read_text())
    assert m._refused_note("claude", "opus", "network down", True) is None       # another error is not a refusal


def test_the_catalog_reads_both_clis_lists_and_the_codex_default(monkeypatch, tmp_path):
    m = _load(monkeypatch, tmp_path)
    monkeypatch.setattr(m, "REFUSED_FILE", tmp_path / "refusals.json")
    monkeypatch.setattr(m, "_claude_prices", lambda fresh=False: PRICES)
    monkeypatch.setattr(m, "_codex_catalog_rows", lambda fresh=False: CODEX_ROWS)
    monkeypatch.setattr(m, "_codex_status", lambda fresh=False: {"installed": True, "signedIn": True, "method": "chatgpt", "mode": "gated"})
    monkeypatch.setattr(m, "_auth_status", lambda fresh=False: {"loggedIn": True})
    monkeypatch.setattr(m.cc_seats, "endpoint_models", lambda *a, **k: None)
    (tmp_path / "refusals.json").write_text(json.dumps({"codex:gpt-6.1-sol": {"why": "this ChatGPT account cannot use it in Codex"}}))
    cat = m._seats_catalog(fresh=True)
    cl, cx = cat["seats"][0], cat["seats"][1]
    assert [x["id"] for x in cl["models"][:4]] == ["fable", "opus", "sonnet", "haiku"]
    assert cx["default_model"] == "gpt-6.1-terra" and cx["models"][0]["default"]      # the CLI's first listed model
    assert next(x for x in cx["models"] if x["id"] == "gpt-6.1-sol")["usable"] is False


def test_codex_default_reads_the_hands_config_first(monkeypatch, tmp_path):
    m = _load(monkeypatch, tmp_path)
    monkeypatch.setattr(m, "HANDS_HOME", tmp_path)
    (tmp_path / ".codex").mkdir()
    (tmp_path / ".codex" / "config.toml").write_text('model = "gpt-6-sol"\n[profiles.x]\nmodel = "nope"\n')
    assert m._codex_cli_default([{"id": "gpt-6.1-terra", "usable": True}]) == "gpt-6-sol"
    (tmp_path / ".codex" / "config.toml").write_text('[x]\nmodel = "nope"\n')
    assert m._codex_cli_default([{"id": "a", "usable": False}, {"id": "b", "usable": True}]) == "b"


def test_a_refused_model_is_not_held_and_the_thread_goes_back_to_the_default(monkeypatch, tmp_path):
    m = _load(monkeypatch, tmp_path)
    monkeypatch.setattr(m, "REFUSED_FILE", tmp_path / "refusals.json")
    calls = []
    said = "There's an issue with the selected model (claude-opus-4-1). It may not exist or you may not have access to it."
    monkeypatch.setattr(m, "_run_turn", lambda msg, sid, **kw: (calls.append(kw.get("model")) or
                                                                 ((said, "c-1", True) if kw.get("model") else ("fine", "c-1", False))))
    monkeypatch.setattr(m, "_brain_api", lambda method, path, body=None: {"session_id": "b1"} if path == "/sessions" else {})
    monkeypatch.setattr(m, "_recent", lambda msg, fresh: "")
    status, d = m._turn_inner("hi", thread=None, new=True, reasoner="claude", model="claude-opus-4-1")
    assert calls[-1] == "claude-opus-4-1" and d["seat_model"] == ""
    # MODELS-1: the CLI's words never reach the person; one plain line, and the page opens the seat's list
    assert d["reply"] == "That model is not available on this seat." and d.get("model_refused") is True
    assert "--model" not in d["reply"] and "issue with the selected model" not in d["reply"]
    assert "claude:claude-opus-4-1" in json.loads((tmp_path / "refusals.json").read_text())
    th = next(x for x in m._threads_load() if x["brain"] == "b1")
    assert not (th.get("models") or {}).get("claude")
    m._turn_inner("again", thread="b1", new=False)
    assert calls[-1] == ""                                  # the next turn runs the seat's default


# LASTDAY-MENDER 2026-12-23: the picker said "Opus 5.6" while every opus turn ran claude-opus-5-5 (CLI 2.1.325 resolves
# the alias "opus" to 5-5; the full id claude-opus-5-6 runs). The alias now goes out as the full id the picker names.
PRICES_56 = dict(PRICES, **{"claude-opus-5-6": 20, "claude-sonnet-5-6": 10})


def test_an_alias_goes_out_as_the_full_id_the_picker_names():
    rows = S.claude_models(PRICES_56)
    assert next(r for r in rows if r["id"] == "opus")["full"] == "claude-opus-5-6"
    assert S.claude_run_id("opus", rows) == "claude-opus-5-6"
    assert S.claude_run_id("Sonnet", rows) == "claude-sonnet-5-6"
    assert S.claude_run_id("fable", rows) == "claude-fable-5-2"
    assert S.claude_run_id("claude-opus-5-5", rows) == "claude-opus-5-5"     # a full id is sent as it is
    assert S.claude_run_id("opus[1m]", rows) == "opus[1m]"                   # not a bare alias: left to the CLI
    assert S.claude_run_id("", rows) == ""
    assert S.claude_run_id("opus", None) == "opus"                           # no price list: the CLI's alias
    assert S.claude_run_id("opus", rows, {"claude:claude-opus-5-6": {"why": "x"}}) == "opus"   # refused: the alias


def test_the_bridge_sends_the_full_id_and_falls_back_to_the_alias_after_a_refusal(monkeypatch, tmp_path):
    m = _load(monkeypatch, tmp_path)
    monkeypatch.setattr(m, "REFUSED_FILE", tmp_path / "refusals.json")
    monkeypatch.setattr(m, "_claude_prices", lambda fresh=False: PRICES_56)
    assert m._claude_cli_model("opus") == "claude-opus-5-6"
    assert m._claude_cli_model("") == ""
    said = "There's an issue with the selected model (claude-opus-5-6). It may not exist or you may not have access to it."
    assert m._refused_note("claude", "opus", said, True)
    d = json.loads((tmp_path / "refusals.json").read_text())
    assert "claude:opus" in d and "claude:claude-opus-5-6" in d
    assert m._claude_cli_model("opus") == "opus"                             # the next turn runs the CLI's own alias
    assert m._refused_note("claude", "opus", "fine", False) is None
    assert m._claude_cli_model("opus") == "opus"                             # the full id stays remembered as refused
    monkeypatch.setattr(m, "_claude_prices", lambda fresh=False: None)
    (tmp_path / "refusals.json").write_text("{}")
    assert m._claude_cli_model("opus") == "opus"
