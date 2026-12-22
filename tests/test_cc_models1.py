"""Pick a model, anywhere (MODELS-1, 2026-12-22): scripts/cc/cc_open.py and its use in cc-bridge.py.

hbar 2026-12-21: "I want to see open source available for ease of switching to various models ... a pop-up that says
would you like to spin up a server with quick small card with the conditions and if persons presses, 'da' ; oh, it says
issue with the selected model alone it may not exist.. also there shouldn't be more text presented in the telegram like
-- model to pick a different model ... I should be able to see what are the options what I should type."

Checks:
  1 Telegram /model alone: the catalog as inline buttons (signed-in seats, then open models), the current one marked,
    one press switches, no sentence telling him to type anything.
  2 Telegram /model <words>: the page's match; a miss answers with the nearest as buttons and never sets a blind string.
  3 The CLI's "issue with the selected model" error: one plain line on the page payload, Telegram (plus buttons) and a
    job's visible line; the broken choice is cleared (the thread's model, or CC_MODEL itself) so the next message works.
  4 Open models: only Apache 2.0 / MIT from the box's file; a served one switches; one not running shows the card (GPU,
    price per hour from the file, idle stop, cap, where the data stays) with "Da, start it" and "No"; nothing starts
    without Da; Da runs gpu.sh up <profile> (a fake here: no pod, no money); the sitting comes up, points the Local seat
    at it, holds the thread, and stops itself after the idle minutes (gpu.sh down, env back, cost line).
"""
from __future__ import annotations

import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import time

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "cc"))
import cc_extras as X  # noqa: E402
import cc_open as O  # noqa: E402
import cc_seats as S  # noqa: E402

CODEX_LIST = [("gpt-6.1-terra", "GPT-6.1 Terra"), ("gpt-6.1-sol", "GPT-6.1-Sol"), ("gpt-6-luna", "GPT-6-Luna")]
RAW = ("There's an issue with the selected model (claude-opus-4-1). It may not exist or you may not have access to it. "
       "Run --model to pick a different model.")
CONF = {
    "idle_minutes": 15,
    "models": [
        {"id": "gpt-oss-120b", "label": "gpt-oss 120B", "licence": "Apache-2.0", "line": "large, code and tools",
         "profile": "seat", "gpu": "1x H100 80GB", "usd_per_hour": 4.39, "price_from": "RunPod secure, measured 2026-11-29",
         "start_minutes": 15, "cap_minutes": 240},
        {"id": "qwen3-coder-30b", "label": "Qwen3 Coder 30B", "licence": "apache 2.0", "profile": "seat",
         "pull": "Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8", "served": "qwen3-coder-30b", "gpu": "1x H100 80GB",
         "usd_per_hour": 4.39, "cap_minutes": 120},
        {"id": "llama-4-scout", "label": "Llama 4 Scout", "licence": "llama4", "profile": "seat", "gpu": "H100"},
        {"id": "phi-mini", "label": "Phi mini", "licence": "MIT", "profile": "lab", "gpu": "1x L4 24GB", "usd_per_hour": 0.69},
        {"id": "bad name; rm", "licence": "MIT", "profile": "seat"},
        {"id": "noprofile", "licence": "MIT"},
    ],
}


def cat(local_models=(), local_on=False):
    local = ({"configured": True, "reachable": True, "model": local_models[0] if local_models else None, "host": "127.0.0.1",
              "mode": "read-only", "engine": "codex"} if local_on else {"configured": False, "model": None})
    return S.catalog(claude_in=True, claude_default="fable", codex={"installed": True, "signedIn": True, "mode": "gated"},
                     codex_list=CODEX_LIST, codex_default="gpt-6.1-terra", local=local, local_list=list(local_models),
                     ollama_here=[])


# ---------------------------------------------------------------- pure: the box's file, the card, the buttons

def test_only_apache_and_mit_models_are_listed_with_the_box_prices(tmp_path):
    f = tmp_path / "open-models.json"
    f.write_text(json.dumps(CONF))
    c = O.load(f)
    assert [m["id"] for m in c["models"]] == ["gpt-oss-120b", "qwen3-coder-30b", "phi-mini"]
    assert {m["licence"] for m in c["models"]} == {"Apache 2.0", "MIT"}
    dropped = dict(c["dropped"])
    assert "llama-4-scout" in dropped and "not Apache 2.0 or MIT" in dropped["llama-4-scout"]
    assert "noprofile" in dropped and "bad name; rm" in dropped
    assert c["idle_minutes"] == 15 and c["models"][0]["usd_per_hour"] == 4.39
    # no file, unreadable file: no models, never an error
    assert O.load(None)["models"] == [] and O.load(tmp_path / "missing.json")["models"] == []
    (tmp_path / "bad.json").write_text("{nope")
    assert O.load(tmp_path / "bad.json")["models"] == []


def test_the_template_carries_no_prices_and_reads_the_box_file(tmp_path, monkeypatch):
    ex = json.loads((ROOT / "docs" / "open-models.example.json").read_text())
    assert all(m.get("usd_per_hour") is None for m in ex["models"]), "prices belong to the box, not the template"
    w = tmp_path / "world"
    (w / "ops" / "cc").mkdir(parents=True)
    (w / "ops" / "cc" / "open-models.json").write_text("{}")
    assert O.config_path({"CC_WORLD_DIR": str(w)}, tmp_path / "st") == w / "ops" / "cc" / "open-models.json"
    assert O.config_path({"CC_OPEN_MODELS": "/x/y.json", "CC_WORLD_DIR": str(w)}, tmp_path) == pathlib.Path("/x/y.json")
    assert O.config_path({}, tmp_path / "none") is None


def test_the_card_names_the_conditions(tmp_path):
    f = tmp_path / "o.json"
    f.write_text(json.dumps(CONF))
    c = O.load(f)
    k = O.card(c["models"][0], c, True)
    assert k["title"] == "Start gpt-oss 120B on a GPU?"
    assert "1x H100 80GB" in k["starts"] and "about 15 min" in k["starts"]
    assert k["price"].startswith("about USD 4.39 per hour") and "measured" in k["price"]
    assert "15 idle minutes" in k["stops"] and "240 min" in k["stops"]
    assert "stay on this box" in k["data"]
    assert (k["yes"], k["no"]) == ("Da, start it", "No") and k["can_start"] is True
    no = O.card(c["models"][0], c, False, "this box has no GPU account yet")
    t = O.card_text(no)
    assert "Cannot start here: this box has no GPU account yet" in t and "Price: about USD 4.39" in t


def test_choices_group_the_seats_then_open_models_and_mark_the_current_one():
    rows = O.listing({"models": [{"id": "gpt-oss-120b", "label": "gpt-oss 120B", "licence": "Apache 2.0", "line": "", "gpu": "H100",
                                  "usd_per_hour": 4.39, "start_minutes": 15, "cap_minutes": 240}]}, set(), None)
    items = O.choices(cat(), rows, "claude", "opus")
    texts = [i["text"] for i in items]
    assert texts[0].startswith("Claude") and any(t.startswith("Codex") for t in texts)
    assert texts[-1] == "Open · gpt-oss 120B · GPU" and items[-1]["kind"] == "open"
    assert [i["text"] for i in items if i["on"]] == ["● Claude · Opus"]
    seats = [i["seat"] for i in items]
    assert seats.index("codex") > max(i for i, s in enumerate(seats) if s == "claude")
    kb = O.keyboard(items, lambda it: ("o:" if it["kind"] == "open" else "m:") + "a1b2c3d4e5")
    flat = [b for r in kb["inline_keyboard"] for b in r]
    assert len(flat) == len(items) and all(len(b["callback_data"].encode()) <= 64 for b in flat)
    assert all(len(r) <= O.PER_ROW for r in kb["inline_keyboard"])
    # a served open model is an ordinary model press
    rows2 = O.listing({"models": [{"id": "gpt-oss-120b", "label": "gpt-oss 120B", "licence": "Apache 2.0", "line": "", "gpu": "H100",
                                   "usd_per_hour": 4.39, "start_minutes": 15, "cap_minutes": 240}]}, {"gpt-oss-120b"}, None)
    items2 = O.choices(cat(["gpt-oss-120b"], True), rows2, "local", "gpt-oss-120b")
    assert not any(i["kind"] == "open" for i in items2)
    assert any(i["on"] and i["seat"] == "local" for i in items2)


def test_the_raw_cli_error_becomes_one_plain_line():
    for raw in (RAW, "The 'gpt-9' model is not supported when using Codex with a ChatGPT account.",
                "error: model_not_found for 'x'"):
        assert O.is_raw_model_error(raw) and O.plain(raw) == O.NOT_AVAILABLE
    assert O.plain("all fine") == "all fine"
    assert "--model" not in O.NOT_AVAILABLE and X.MODEL_NOT_AVAILABLE == O.NOT_AVAILABLE


def test_a_jobs_visible_line_never_shows_the_cli_error():
    now = 1_791_300_000.0
    jobs = [{"id": "J7", "title": "claude -p job", "started": now - 90, "ended": now - 10, "rc": 1, "log": "/home/hands/out/jobs/J7.log",
             "tail": "# J7\n" + RAW + "\n"}]
    b = X.board_tiles([], [], jobs, [], [], set(), now, result_fn=lambda th, st: "", roots=("/home/hands/out",))
    t = next(x for x in b["tiles"] if x.get("run") == "J7")
    assert t["last"] == O.NOT_AVAILABLE


def test_parse_up_reads_gpu_sh_own_lines():
    vl = "gpu: seat: up. gpt-oss-120b answers at http://100.97.177.63:11502 until 03:10 (box time)\n" \
         "gpu: seat: CC_LOCAL_BASE_URL=http://100.97.177.63:11502/v1 CC_LOCAL_MODEL=gpt-oss-120b, key in /h/.local/state/gpu/seat.key\n"
    assert O.parse_up(vl) == {"base": "http://100.97.177.63:11502/v1", "served": "gpt-oss-120b", "engine": "vllm"}
    ol = "gpu: lab: up. phi:mini answers at http://127.0.0.1:11501 until 03:10 (box time)\n"
    assert O.parse_up(ol) == {"base": "http://127.0.0.1:11501/v1", "served": "", "engine": "ollama"}
    assert O.parse_up("gpu: seat: renting a GPU") is None
    assert O.parse_up("gpu: seat: the pod runs but x does not answer through the tunnel yet\n"
                      "gpu: seat: CC_LOCAL_BASE_URL=http://h:1/v1 CC_LOCAL_MODEL=x, key in k") is None
    assert O.bridge_env_for({"base": "http://h:1/v1", "served": "s", "engine": "vllm"})["CC_LOCAL_ENGINE"] == "codex"


def test_gpu_sh_takes_served_in_a_dry_run(tmp_path):
    (tmp_path / ".ssh").mkdir()
    (tmp_path / ".ssh" / "id_ed25519.pub").write_text("ssh-ed25519 AAAA test\n")
    env = {"HOME": str(tmp_path), "PATH": os.environ["PATH"], "GPU_STATE_DIR": str(tmp_path / "st"), "GPU_CONFIG": str(tmp_path / "none"),
           "GPU_API": "rest"}
    m = {"profile": "seat", "cap_minutes": 120, "pull": "Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8", "served": "qwen3-coder-30b"}
    cmd = O.up_cmd(ROOT / "scripts" / "gpu" / "gpu.sh", m) + ["--dry-run"]
    assert cmd[2:] == ["up", "seat", "--minutes", "120", "--model", "Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8", "--served", "qwen3-coder-30b", "--dry-run"]
    r = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    assert "unknown option" not in r.stderr and "(dry run)" in r.stderr


# ---------------------------------------------------------------- the bridge

def _load(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("CC_CWD", str(tmp_path / "brain"))
    for k in ("BRAIN_API_KEY", "CC_HANDS_USER", "CC_MODEL", "CC_NEW_MODEL", "CC_TELEGRAM_TOKEN", "CC_LOCAL_BASE_URL",
              "CC_LOCAL_MODEL", "CC_LOCAL_ENGINE", "CC_LOCAL_API_KEY", "CC_PRIVATE", "CC_WORLD_DIR"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("CC_CODEX_BIN", str(tmp_path / "nowhere" / "codex"))
    (tmp_path / "brain").mkdir(exist_ok=True)
    spec = importlib.util.spec_from_file_location("cc_bridge", ROOT / "scripts" / "cc" / "cc-bridge.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["cc_bridge"] = mod
    spec.loader.exec_module(mod)
    return mod


class FakeTG:
    def __init__(self, m, tmp_path):
        self.calls = []
        self.tg = X.Telegram("tok", tmp_path / "tg.json", api=self.api)
        self.tg.pin(42)
        m.TG = self.tg

    def api(self, method, _t, **p):
        self.calls.append((method, p))
        return {"ok": True, "result": {}}

    def sent(self):
        return [p for meth, p in self.calls if meth == "sendMessage"]

    def press(self, m, data):
        m._tg_handle({"callback_query": {"id": "cb1", "data": data, "message": {"message_id": 7, "chat": {"id": 42}}}})

    def say(self, m, text):
        m._tg_handle({"message": {"message_id": 5, "chat": {"id": 42}, "text": text}})


def _bridge(monkeypatch, tmp_path, served=()):
    m = _load(monkeypatch, tmp_path)
    c = cat(list(served), bool(served))
    monkeypatch.setattr(m, "_seats_catalog", lambda fresh=False: c)
    monkeypatch.setattr(m, "_default_seat", lambda: "claude")
    f = tmp_path / "open-models.json"
    f.write_text(json.dumps(CONF))
    monkeypatch.setenv("CC_OPEN_MODELS", str(f))
    monkeypatch.setattr(m, "_spend", lambda *a, **k: SPENT.append((a, k)))
    SPENT.clear()
    return m


SPENT: list = []


def test_telegram_model_alone_answers_with_buttons_and_no_flag_text(monkeypatch, tmp_path):
    m = _bridge(monkeypatch, tmp_path)
    tg = FakeTG(m, tmp_path)
    before = os.environ.get("CC_MODEL")
    tg.say(m, "/model")
    msg = tg.sent()[-1]
    assert "--" not in msg["text"] and "send /model" not in msg["text"] and "type" not in msg["text"].lower()
    rows = msg["reply_markup"]["inline_keyboard"]
    flat = [b["text"] for r in rows for b in r]
    assert flat[0].startswith("● Claude") or any(t.startswith("● Claude · Fable") for t in flat)
    assert any(t.startswith("Codex · GPT-6.1-Sol") for t in flat) and "Open · gpt-oss 120B · GPU" in flat
    assert "Open · Llama 4 Scout · GPU" not in flat                      # not Apache or MIT: never listed
    # one press switches (no thread yet: held for the first message)
    b = next(b for r in rows for b in r if b["text"] == "Codex · GPT-6.1-Sol")
    tg.press(m, b["callback_data"])
    assert tg.tg.state()["pick"] == {"seat": "codex", "model": "gpt-6.1-sol"}
    assert tg.sent()[-1]["text"] == "Now Codex · GPT-6.1-Sol, for this conversation."
    assert os.environ.get("CC_MODEL") == before                           # never a brain-wide blind string
    # the held pick rides with the first message, then is spent
    seen = {}
    monkeypatch.setattr(m, "_turn", lambda text, **kw: (seen.update(kw), (200, {"reply": "hi", "thread": "b1"}))[1])
    m._tg_turn(42, "hello")
    assert seen["reasoner"] == "codex" and seen["model"] == "gpt-6.1-sol" and tg.tg.state().get("pick") is None


def test_telegram_model_with_a_thread_holds_it_on_the_thread(monkeypatch, tmp_path):
    m = _bridge(monkeypatch, tmp_path)
    tg = FakeTG(m, tmp_path)
    m._threads_save([{"brain": "b1", "title": "t"}])
    tg.tg.save(thread="b1")
    tg.say(m, "/model opus")
    assert tg.sent()[-1]["text"] == "Now Claude · Opus, for this conversation."
    th = next(x for x in m._threads_load() if x["brain"] == "b1")
    assert th["reasoner"] == "claude" and th["models"] == {"claude": "opus"}
    assert "CC_MODEL" not in os.environ


def test_telegram_wrong_name_answers_nearest_as_buttons_never_blind(monkeypatch, tmp_path):
    m = _bridge(monkeypatch, tmp_path)
    tg = FakeTG(m, tmp_path)
    tg.say(m, "/model gtp-6.1-sool")
    msg = tg.sent()[-1]
    assert msg["text"].startswith("No model called") and "--" not in msg["text"]
    flat = [b["text"] for r in msg["reply_markup"]["inline_keyboard"] for b in r]
    assert flat and any("GPT-6.1" in t for t in flat)
    assert "CC_MODEL" not in os.environ and not tg.tg.state().get("pick")
    tg.say(m, "/model open")                     # the seat word: the open models as buttons, no card yet
    msg = tg.sent()[-1]
    assert msg["text"].startswith("Open models") and [b["text"] for r in msg["reply_markup"]["inline_keyboard"] for b in r] == \
        ["Open · gpt-oss 120B · GPU", "Open · Qwen3 Coder 30B · GPU", "Open · Phi mini · GPU"]
    tg.say(m, "/model zzzzqqq")
    msg = tg.sent()[-1]
    assert msg["reply_markup"]["inline_keyboard"], "a miss with nothing near still shows what can be pressed"


def test_open_model_card_nothing_starts_without_da(monkeypatch, tmp_path):
    m = _bridge(monkeypatch, tmp_path)
    tg = FakeTG(m, tmp_path)
    assert "no GPU sitting script" in m._open_card("gpt-oss-120b")["why"]   # a brain without scripts/gpu/gpu.sh
    calls = _fake_gpu(monkeypatch, tmp_path)
    (tmp_path / ".config" / "runpod" / "api-key").unlink()                 # the script, but no GPU account
    tg.say(m, "/model gpt oss 120")
    msg = tg.sent()[-1]
    assert msg["text"].startswith("Start gpt-oss 120B on a GPU?")
    assert "1x H100 80GB" in msg["text"] and "USD 4.39 per hour" in msg["text"] and "15 idle minutes" in msg["text"]
    assert "Your data:" in msg["text"]
    btns = msg["reply_markup"]["inline_keyboard"][0]
    # no RunPod key on this test box: the card says so and offers only No
    assert [b["text"] for b in btns] == ["No"] and "no GPU account" in msg["text"]
    tg.press(m, btns[0]["callback_data"])
    assert tg.sent()[-1]["text"] == "Nothing started." and not calls.exists()
    # the route refuses without yes=True, even with the account in place
    (tmp_path / ".config" / "runpod" / "api-key").write_text("not-a-real-key\n")
    assert m._open_card("gpt-oss-120b")["can_start"] is True
    assert m._open_start("gpt-oss-120b", False)[0] == 400
    assert m._open_start("gpt-oss-120b", "yes")[0] == 400
    assert not calls.exists() and not m.OPEN_FILE.exists()


FAKE_GPU = """#!/usr/bin/env bash
# a stand-in for scripts/gpu/gpu.sh: rents nothing
echo "$@" >> "$FAKE_GPU_LOG"
case "$1" in
  up) echo "gpu: $2: renting a GPU ($4 min)" >&2
      echo "gpu: $2: up. gpt-oss-120b answers at http://127.0.0.1:11502 until 03:10 (box time)" >&2
      echo "gpu: $2: CC_LOCAL_BASE_URL=http://127.0.0.1:11502/v1 CC_LOCAL_MODEL=gpt-oss-120b, key in $HOME/.local/state/gpu/$2.key" >&2 ;;
  down) echo "gpu: $2: pod FAKE terminated after 1 min, about USD 0.07" >&2 ;;
esac
"""


def _fake_gpu(monkeypatch, tmp_path):
    g = tmp_path / "brain" / "scripts" / "gpu"
    (g / "profiles").mkdir(parents=True)
    (g / "profiles" / "seat.env").write_text("PORT=11502\nENGINE=vllm\n")
    (g / "gpu.sh").write_text(FAKE_GPU)
    (g / "gpu.sh").chmod(0o755)
    (tmp_path / ".config" / "runpod").mkdir(parents=True)
    (tmp_path / ".config" / "runpod" / "api-key").write_text("not-a-real-key\n")
    (tmp_path / ".local" / "state" / "gpu").mkdir(parents=True)
    (tmp_path / ".local" / "state" / "gpu" / "seat.key").write_text("per-sitting-key-123\n")
    monkeypatch.setenv("FAKE_GPU_LOG", str(tmp_path / "gpu-calls.log"))
    return tmp_path / "gpu-calls.log"


def test_da_starts_the_sitting_points_the_seat_and_stops_when_idle(monkeypatch, tmp_path):
    m = _bridge(monkeypatch, tmp_path)
    calls = _fake_gpu(monkeypatch, tmp_path)
    tg = FakeTG(m, tmp_path)
    monkeypatch.setattr(m, "_open_watch_start", lambda: None)            # the test ticks by hand
    m._threads_save([{"brain": "b1", "title": "t"}])
    tg.tg.save(thread="b1")
    card = m._open_card("gpt-oss-120b")
    assert card["can_start"] is True
    tg.say(m, "/model gpt-oss")
    btns = tg.sent()[-1]["reply_markup"]["inline_keyboard"][0]
    assert [b["text"] for b in btns] == ["Da, start it", "No"]
    tg.press(m, btns[0]["callback_data"])
    assert tg.sent()[-1]["text"].startswith("Starting gpt-oss 120B on 1x H100 80GB; ready in about 15 min.")
    sit = json.loads(m.OPEN_FILE.read_text())
    assert sit["state"] == "starting" and sit["thread"] == "b1" and sit["tg_chat"] == 42
    m.OPEN["proc"].wait(timeout=20)
    assert calls.read_text().split() == ["up", "seat", "--minutes", "240"]
    # a second Da while one runs starts nothing
    assert m._open_start("qwen3-coder-30b", True)[0] == 409
    t0 = time.time()
    assert m._open_tick(t0) == "up"
    assert os.environ["CC_LOCAL_BASE_URL"] == "http://127.0.0.1:11502/v1" and os.environ["CC_LOCAL_MODEL"] == "gpt-oss-120b"
    assert os.environ["CC_LOCAL_ENGINE"] == "codex" and os.environ["CC_LOCAL_API_KEY"] == "per-sitting-key-123"
    assert "per-sitting-key-123" not in m.OPEN_FILE.read_text() and "per-sitting-key-123" not in m.OPEN_LOG.read_text()
    th = next(x for x in m._threads_load() if x["brain"] == "b1")
    assert th["reasoner"] == "local" and th["models"] == {"local": "gpt-oss-120b"}
    assert tg.sent()[-1]["text"] == "gpt-oss 120B is answering. This conversation now uses it."
    # used: not idle yet
    m._open_touch()
    assert m._open_tick(time.time() + 60) == "up"
    # 15 idle minutes: gpu.sh down, the Local seat back to nothing, one cost line
    assert m._open_tick(time.time() + 16 * 60) == "stopped"
    assert calls.read_text().splitlines()[-1] == "down seat"
    for k in ("CC_LOCAL_BASE_URL", "CC_LOCAL_MODEL", "CC_LOCAL_ENGINE", "CC_LOCAL_API_KEY"):
        assert k not in os.environ, k
    assert json.loads(m.OPEN_FILE.read_text())["state"] == "stopped"
    assert SPENT and SPENT[-1][0][1] == "GPU" and SPENT[-1][1]["estimate"] is True
    assert "stopped (15 idle minutes" in tg.sent()[-1]["text"]


def test_a_refused_default_is_cleared_and_the_person_sees_one_line_and_buttons(monkeypatch, tmp_path):
    m = _bridge(monkeypatch, tmp_path)
    monkeypatch.setattr(m, "REFUSED_FILE", tmp_path / "refusals.json")
    monkeypatch.setenv("CC_MODEL", "claude-opus-4-1")
    (tmp_path / "env").write_text("CC_MODEL=claude-opus-4-1\n")
    unset = []
    monkeypatch.setattr(m, "_env_file_unset", lambda k: unset.append(k))
    calls = []
    monkeypatch.setattr(m, "_run_turn", lambda msg, sid, **kw: (calls.append(kw.get("model")) or
                                                                 ((RAW, "c-1", True) if kw.get("model") or os.environ.get("CC_MODEL") else ("fine", "c-1", False))))
    sid = iter(["b1", "b2"])
    monkeypatch.setattr(m, "_brain_api", lambda method, path, body=None: {"session_id": next(sid)} if path == "/sessions" else {})
    monkeypatch.setattr(m, "_recent", lambda msg, fresh: "")
    m._threads_save([{"brain": "b0", "title": "old", "session_id": "s0"}])
    st = {"brain_session_id": "b0", "session_id": "s0"}
    m._save_state(st)
    status, d = m._turn_inner("hi", thread="b0", new=False, reasoner="claude")
    assert d["reply"] == O.NOT_AVAILABLE and d["model_refused"] is True
    assert "CC_MODEL" in unset and "CC_MODEL" not in os.environ          # the broken default is gone
    status, d = m._turn_inner("again", thread="b0", new=False, reasoner="claude")
    assert d["reply"] == "fine" and not d.get("model_refused")           # the next message works
    # Telegram: the plain line and the buttons
    tg = FakeTG(m, tmp_path)
    monkeypatch.setattr(m, "_turn", lambda text, **kw: (200, {"reply": O.NOT_AVAILABLE, "model_refused": True, "thread": "b0", "error": True}))
    m._tg_turn(42, "hello")
    msg = tg.sent()[-1]
    assert msg["text"].startswith(O.NOT_AVAILABLE) and msg["reply_markup"]["inline_keyboard"]
    assert all("--model" not in p["text"] and "issue with the selected" not in p["text"] for p in tg.sent())


def test_codex_refusal_is_plain_too(monkeypatch, tmp_path):
    m = _bridge(monkeypatch, tmp_path)
    monkeypatch.setattr(m, "REFUSED_FILE", tmp_path / "refusals.json")
    monkeypatch.setattr(m, "_run_codex_turn", lambda msg, sid, **kw: ("The 'gpt-9' model is not supported when using Codex with a ChatGPT account.", "x-1", True))
    monkeypatch.setattr(m, "_brain_api", lambda method, path, body=None: {"session_id": "b9"} if path == "/sessions" else {})
    monkeypatch.setattr(m, "_recent", lambda msg, fresh: "")
    status, d = m._turn_inner("hi", thread=None, new=True, reasoner="codex", model="gpt-9")
    assert d["reply"] == O.NOT_AVAILABLE and d["seat_model"] == "" and d["model_refused"]
    th = next(x for x in m._threads_load() if x["brain"] == "b9")
    assert not (th.get("models") or {}).get("codex")
