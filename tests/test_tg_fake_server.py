"""Telegram end to end against a stand-in Bot API (TG-FIX-1, 2026-12-22).

hbar 2026-12-22: Telegram "is not fixed". From 12-21 23:04Z every phone message came back as the Claude CLI's
"There's an issue with the selected model (alone) ... Run --model to pick a different model" (transcript f1992f12):
a brain-wide model of "alone" set from the phone by the old /model handler. Two of those messages were his attempt
to switch, "—model fable 5-2" and "—model fable": the phone had turned "--" into a dash, so they went to the reasoner
as plain text on the broken model.

These tests start a local HTTP server that speaks the Bot API's shape (getUpdates long poll, sendMessage,
sendChatAction, answerCallbackQuery, editMessageReplyMarkup, getFile, the file door, sendAudio multipart) and run the
bridge's real poll loop (_tg_loop -> Telegram.poll over HTTP -> _tg_handle -> _tg_turn -> _turn) against it. Only
the CLI is a stand-in (_run_turn), so a model can be refused the way the real one refuses it. Nothing reaches
api.telegram.org: every instance is pointed at 127.0.0.1.

Paths: text in -> answer out; a refused model ("alone") -> cleared and the same message answered; the dash forms of
/model; "fable 5-2" as he writes it; photo in; voice in; file in; cc-job send of an mp3 (bytes arrive intact as a
track); the model buttons; Allow and Refuse on a card; the alert line and its hourly cap.
"""
from __future__ import annotations

import email.parser
import email.policy
import importlib.util
import json
import os
import pathlib
import queue
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "cc"))
import cc_extras as X  # noqa: E402
import cc_open as O  # noqa: E402
import cc_seats as S  # noqa: E402

OWNER = 4242
TOKEN = "123456789:" + "A" * 35
RAW = ("There's an issue with the selected model (alone). It may not exist or you may not have access to it. "
       "Run --model to pick a different model.")
PRICES = {"claude-fable-5-2": 40, "claude-opus-5-5": 20, "claude-sonnet-5-5": 10, "claude-haiku-5-5": 0.5}


class FakeBotAPI:
    """A Bot API on 127.0.0.1: updates are queued by the test, every call the bridge makes is recorded."""

    def __init__(self):
        self.updates: queue.Queue = queue.Queue()
        self.calls: list = []
        self.files: dict = {}          # file_id -> (path, bytes)
        self.uploads: list = []        # (method, fields, field name, filename, bytes)
        self.next_id = 1
        self.lock = threading.Lock()
        api = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _json(self, obj, code=200):
                b = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def do_GET(self):
                pre = f"/file/bot{TOKEN}/"
                if not self.path.startswith(pre):
                    return self._json({"ok": False}, 404)
                hit = next((d for (p, d) in api.files.values() if p == self.path[len(pre):]), None)
                if hit is None:
                    return self._json({"ok": False}, 404)
                self.send_response(200)
                self.send_header("Content-Length", str(len(hit)))
                self.end_headers()
                self.wfile.write(hit)

            def do_POST(self):
                pre = f"/bot{TOKEN}/"
                if not self.path.startswith(pre):
                    return self._json({"ok": False, "error_code": 401, "description": "Unauthorized"}, 401)
                method = self.path[len(pre):]
                n = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(n)
                ctype = self.headers.get("Content-Type", "")
                if ctype.startswith("multipart/form-data"):
                    msg = email.parser.BytesParser(policy=email.policy.HTTP).parsebytes(
                        b"Content-Type: " + ctype.encode() + b"\r\n\r\n" + raw)
                    fields, up = {}, None
                    for part in msg.iter_parts():
                        k, fn = part.get_param("name", header="content-disposition"), part.get_filename()
                        if fn:
                            up = (k, fn, part.get_payload(decode=True))
                        else:
                            fields[k] = part.get_payload(decode=True).decode()
                    api.uploads.append((method, fields, *(up or (None, None, b""))))
                    api.calls.append((method, fields))
                    return self._json({"ok": True, "result": {"message_id": 99}})
                params = json.loads(raw or b"{}")
                if method == "getUpdates":
                    out = []
                    try:
                        out.append(api.updates.get(timeout=0.3))
                        while True:
                            out.append(api.updates.get_nowait())
                    except queue.Empty:
                        pass
                    off = int(params.get("offset") or 0)
                    return self._json({"ok": True, "result": [u for u in out if u["update_id"] >= off]})
                api.calls.append((method, params))
                if method == "getFile":
                    p, _d = api.files[params["file_id"]]
                    return self._json({"ok": True, "result": {"file_id": params["file_id"], "file_path": p}})
                if method == "getMe":
                    return self._json({"ok": True, "result": {"username": "stand_in_bot"}})
                return self._json({"ok": True, "result": {"message_id": 99}})

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    # -- what the phone does --
    def _push(self, body: dict) -> None:
        with self.lock:
            uid = self.next_id
            self.next_id += 1
        self.updates.put({"update_id": uid, **body})

    def say(self, text, chat=OWNER):
        self._push({"message": {"message_id": self.next_id, "chat": {"id": chat}, "text": text}})

    def send_photo(self, data: bytes, caption=""):
        self.files["ph1"] = ("photos/file_7.jpg", data)
        self._push({"message": {"message_id": self.next_id, "chat": {"id": OWNER}, "caption": caption,
                                "photo": [{"file_id": "ph0", "width": 90, "height": 90}, {"file_id": "ph1", "width": 1280, "height": 1280}]}})

    def send_voice(self, data: bytes):
        self.files["vo1"] = ("voice/file_8.oga", data)
        self._push({"message": {"message_id": self.next_id, "chat": {"id": OWNER},
                                "voice": {"file_id": "vo1", "mime_type": "audio/ogg", "duration": 3}}})

    def send_document(self, data: bytes, name: str):
        self.files["do1"] = ("documents/file_9.pdf", data)
        self._push({"message": {"message_id": self.next_id, "chat": {"id": OWNER},
                                "document": {"file_id": "do1", "file_name": name, "mime_type": "application/pdf"}}})

    def press(self, data: str):
        self._push({"callback_query": {"id": f"cb{self.next_id}", "data": data,
                                       "message": {"message_id": 55, "chat": {"id": OWNER}}}})

    # -- what the bridge sent --
    def sent(self, method="sendMessage"):
        return [p for m, p in list(self.calls) if m == method]

    def wait(self, pred, what, timeout=10.0):
        end = time.time() + timeout
        while time.time() < end:
            got = pred()
            if got:
                return got
            time.sleep(0.05)
        raise AssertionError(f"timed out waiting for {what}; calls: {[(m, (p.get('text') or '')[:80]) for m, p in self.calls]}")

    def wait_text(self, needle, start=0):
        return self.wait(lambda: next((p for p in self.sent()[start:] if needle in (p.get("text") or "")), None), repr(needle))


def _load(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("CC_CWD", str(tmp_path / "brain"))
    for k in ("BRAIN_API_KEY", "CC_HANDS_USER", "CC_MODEL", "CC_NEW_MODEL", "CC_TELEGRAM_TOKEN", "CC_TELEGRAM_OWNER",
              "CC_LOCAL_BASE_URL", "CC_LOCAL_MODEL", "CC_LOCAL_ENGINE", "CC_LOCAL_API_KEY", "CC_PRIVATE", "CC_WORLD_DIR",
              "CC_IN_DIR", "CC_STT_URL", "ELEVENLABS_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("CC_CODEX_BIN", str(tmp_path / "nowhere" / "codex"))
    (tmp_path / "brain").mkdir(exist_ok=True)
    spec = importlib.util.spec_from_file_location("cc_bridge", ROOT / "scripts" / "cc" / "cc-bridge.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["cc_bridge"] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def lane(monkeypatch, tmp_path):
    """The bridge with its real Telegram poll loop on a stand-in Bot API; the CLI is the only other stand-in."""
    m = _load(monkeypatch, tmp_path)
    api = FakeBotAPI()
    cat = S.catalog(claude_in=True, claude_default="opus", codex={"installed": True, "signedIn": True, "mode": "gated"},
                    codex_list=[("gpt-6.1-sol", "GPT-6.1-Sol")], codex_default="gpt-6.1-sol",
                    local={"configured": False, "model": None}, local_list=[], ollama_here=[],
                    claude_list=S.claude_models(PRICES))
    monkeypatch.setattr(m, "_seats_catalog", lambda fresh=False: cat)
    monkeypatch.setattr(m, "_default_seat", lambda: "claude")
    monkeypatch.setattr(m, "REFUSED_FILE", tmp_path / "refusals.json")
    unset = []
    monkeypatch.setattr(m, "_env_file_unset", lambda k: unset.append(k))
    monkeypatch.setattr(m, "_env_file_set", lambda k, v: None)
    monkeypatch.setattr(m, "_spend", lambda *a, **k: None)
    monkeypatch.setattr(m, "_recent", lambda msg, fresh: "")
    sids = iter(f"b{i}" for i in range(1, 1000))
    monkeypatch.setattr(m, "_brain_api", lambda method, path, body=None: {"session_id": next(sids)} if path == "/sessions" else {})
    cli = []   # (message, model the CLI was given)

    def fake_cli(msg, sid, **kw):
        model = kw.get("model") or os.environ.get("CC_MODEL", "")
        cli.append((msg, model))
        if model == "alone":
            return RAW, "c-1", True
        return f"answer to: {msg.splitlines()[0][:60]}", "c-1", False
    monkeypatch.setattr(m, "_run_turn", fake_cli)
    tg = X.Telegram(TOKEN, tmp_path / "telegram.json")
    tg.API = api.url                              # only this instance; the class default stays api.telegram.org
    tg.pin(OWNER)
    m.TG = tg
    t = threading.Thread(target=m._tg_loop, daemon=True)
    t.start()
    yield m, api, cli, unset, tmp_path
    m.TG = None                                   # the loop idles (sleep 5) and dies with the test process
    api.srv.shutdown()


def _answer_text(api, start=0):
    return api.wait(lambda: next((p["text"] for p in api.sent()[start:] if p["text"].startswith("answer to:")), None), "an answer")


def test_text_in_answer_out(lane):
    m, api, cli, _u, _t = lane
    api.say("hello brain")
    assert _answer_text(api) == "answer to: hello brain" or _answer_text(api).startswith("answer to:")
    assert api.sent("sendChatAction")[0]["action"] == "typing"
    assert all(p["chat_id"] == OWNER for p in api.sent())
    assert m.TG.state().get("thread")                       # the conversation is kept for the next message
    assert m.TG.state().get("offset", 0) >= 2               # the update is handled once


def test_a_stranger_learns_nothing(lane):
    m, api, cli, _u, _t = lane
    api.say("hi", chat=777)
    api.wait_text("This brain is private.")
    assert not cli


def test_brain_wide_alone_is_cleared_and_the_same_message_is_answered(lane, monkeypatch):
    """The live failure of 12-21 23:04Z to 12-22 01:50Z: CC_MODEL=alone. Now one message gets its answer."""
    m, api, cli, unset, _t = lane
    monkeypatch.setenv("CC_MODEL", "alone")
    m._threads_save([{"brain": "b0", "title": "phone", "session_id": "s0"}])
    m._save_state({"brain_session_id": "b0", "session_id": "s0"})
    m.TG.save(thread="b0")
    api.say("please show me the lyrics")
    ans = _answer_text(api)
    assert ans.startswith("answer to: please show me the lyrics")
    assert [x[1] for x in cli] == ["alone", ""]               # refused once, then the default answered
    assert "CC_MODEL" in unset and "CC_MODEL" not in os.environ
    note = api.wait_text("was not available")
    assert note["reply_markup"]["inline_keyboard"]             # the models, as buttons
    assert all("--model" not in p["text"] and "issue with the selected" not in p["text"] for p in api.sent())
    # the next message goes straight through
    n = len(api.sent())
    api.say("and again")
    assert _answer_text(api, n).startswith("answer to: and again")
    assert [x[1] for x in cli][-1] == ""


def test_a_second_refusal_leaves_the_buttons_and_no_cli_words(lane, monkeypatch):
    m, api, cli, _u, _t = lane
    monkeypatch.setattr(m, "_run_turn", lambda msg, sid, **kw: (cli.append((msg, "x")) or (RAW, "c-1", True)))
    api.say("hello")
    msg = api.wait_text(O.NOT_AVAILABLE)
    assert msg["reply_markup"]["inline_keyboard"] and len(cli) == 2
    assert all("--model" not in p["text"] and "issue with the selected" not in p["text"] for p in api.sent())


@pytest.mark.parametrize("typed", ["—model fable 5-2", "--model fable 5.2", "–model Fable 5", "/model fable 5-2"])
def test_the_ways_he_types_a_model_switch(lane, typed):
    m, api, cli, _u, _t = lane
    api.say(typed)
    api.wait_text("Now Claude · Fable")
    assert not cli                                          # a switch, not a message to the reasoner
    assert m.TG.state()["pick"] == {"seat": "claude", "model": "fable"}
    api.say("hello")
    _answer_text(api)
    assert cli[-1][1] == "fable"


def test_dash_model_alone_lists_the_buttons(lane):
    m, api, cli, _u, _t = lane
    api.say("—model")
    msg = api.wait(lambda: next((p for p in api.sent() if p.get("reply_markup")), None), "the model list")
    flat = [b["text"] for r in msg["reply_markup"]["inline_keyboard"] for b in r]
    assert any("Fable" in t for t in flat) and any("GPT-6.1-Sol" in t for t in flat) and not cli
    b = next(b for r in msg["reply_markup"]["inline_keyboard"] for b in r if "GPT-6.1-Sol" in b["text"])
    api.press(b["callback_data"])
    api.wait_text("Now Codex")
    assert api.sent("editMessageReplyMarkup")               # the old buttons are taken away
    assert m.TG.state()["pick"]["seat"] == "codex"


def test_photo_in_lands_in_in_and_reaches_the_turn(lane):
    m, api, cli, _u, _t = lane
    img = b"\xff\xd8\xff\xe0" + b"jpegbytes" * 100
    api.send_photo(img, caption="what is this")
    _answer_text(api)
    msg = cli[-1][0]
    assert "what is this" in msg and "Attached on the box:" in msg
    saved = pathlib.Path(msg.split("Attached on the box:")[1].split()[0])
    assert saved.read_bytes() == img and str(saved).startswith(str(m.IN_DIR))
    assert api.sent("getFile")[-1]["file_id"] == "ph1"      # the largest size, not the thumbnail


def test_file_in(lane):
    m, api, cli, _u, _t = lane
    api.send_document(b"%PDF-1.7 hello", "lease.pdf")
    _answer_text(api)
    assert "Look at the attached file." in cli[-1][0] and "lease" in cli[-1][0]


def test_voice_in_is_heard_and_answered(lane, monkeypatch):
    m, api, cli, _u, _t = lane
    monkeypatch.setattr(m, "_voice_backend", lambda kind="tts": "stand-in")
    monkeypatch.setattr(m, "_transcribe", lambda data, name, mime: "play the new track")
    api.send_voice(b"OggS" + b"\x00" * 200)
    api.wait_text("heard: play the new track")
    _answer_text(api)
    assert "Voice note on the box:" in cli[-1][0]


def test_voice_without_a_backend_says_so(lane, monkeypatch):
    m, api, cli, _u, _t = lane
    monkeypatch.setattr(m, "_voice_backend", lambda kind="tts": None)
    api.send_voice(b"OggS")
    api.wait_text("voice notes need")
    assert not cli


def test_send_an_mp3_arrives_as_a_playable_track(lane):
    m, api, cli, _u, _t = lane
    mp3 = b"ID3\x04\x00\x00\x00\x00\x00\x00" + bytes(range(256)) * 400 + b"\xff\xfb\x90\x64"
    p = m.OUT_DIR / "2026-12-22" / "tg-fix-1" / "Control_v8.mp3"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(mp3)
    code, out = m._send_file(str(p), caption="Control v8")
    assert code == 200 and out["as"] == "audio"
    method, fields, field, fname, data = api.uploads[-1]
    assert method == "sendAudio" and field == "audio" and fname == "Control_v8.mp3"
    assert data == mp3                                       # every byte, so it plays
    assert fields["chat_id"] == str(OWNER) and fields["caption"] == "Control v8"


def test_send_refuses_secrets_and_outside_paths(lane, tmp_path):
    m, api, cli, _u, _t = lane
    p = m.OUT_DIR / "x" / ".env"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("K=v")
    assert m._send_file(str(p))[0] == 403
    assert m._send_file("/etc/passwd")[0] == 404
    assert not api.uploads


@pytest.mark.parametrize("action,word", [("allow", "allowed"), ("deny", "refused")])
def test_allow_and_refuse_on_a_card(lane, monkeypatch, action, word):
    m, api, cli, _u, _t = lane
    seen = []
    monkeypatch.setattr(m, "_decide_permit", lambda pid, a: (seen.append((pid, a)),
                                                             {"ok": True, "status": "denied" if a == "deny" else "approved"})[1])
    mk = X.Telegram.card_markup("p-123")
    b = next(b for r in mk["inline_keyboard"] for b in r if b["callback_data"].startswith(action))
    api.press(b["callback_data"])
    api.wait(lambda: api.sent("answerCallbackQuery"), "the press answered")
    assert seen == [("p-123", action)]
    assert api.sent("answerCallbackQuery")[-1]["text"] == word
    assert api.sent("editMessageReplyMarkup")[-1]["reply_markup"] == {"inline_keyboard": []}


def test_a_card_raised_in_a_phone_turn_comes_with_buttons(lane, monkeypatch):
    m, api, cli, _u, _t = lane
    monkeypatch.setattr(m, "_turn", lambda text, **kw: (200, {"reply": "I propose a step.", "thread": "b7",
                                                              "proposal": {"id": "p-9", "summary": "label the new photos"}}))
    api.say("clean up")   # a delete ("rm old renders") only links since TG-CHOICES-1: tests/test_tg_choices.py
    msg = api.wait_text("Proposed: label the new photos")
    datas = [b["callback_data"] for r in msg["reply_markup"]["inline_keyboard"] for b in r]
    assert any(d.startswith("allow:") for d in datas) and any(d.startswith("deny:") for d in datas)


def test_alerts_go_out_and_the_eleventh_is_refused_not_swallowed(lane):
    m, api, cli, _u, _t = lane
    m.NOTIFY_SENT.clear()
    codes = [m._notify(f"disk at {90 + i}%")[0] for i in range(12)]
    assert codes[:10] == [200] * 10 and codes[10] == 429 and codes[11] == 429
    texts = [p["text"] for p in api.sent()]
    assert texts[0] == "disk at 90%" and "More alerts this hour than 10" in texts[10] and len(texts) == 11


def test_the_poll_loop_reports_a_revoked_token(monkeypatch, tmp_path):
    m = _load(monkeypatch, tmp_path)
    api = FakeBotAPI()
    tg = X.Telegram("987654321:" + "B" * 35, tmp_path / "telegram.json")   # a token the stand-in does not know
    tg.API = api.url
    m.TG = tg
    def stop(_s):
        raise SystemExit
    # this module's own clock only: the loops of earlier tests share the real time module
    monkeypatch.setattr(m, "time", type("T", (), {"sleep": staticmethod(stop), "time": staticmethod(time.time)}))
    with pytest.raises(SystemExit):
        m._tg_loop()
    assert m.TG_INFO["error"].startswith("401")
    m.TG = None
    api.srv.shutdown()


def test_the_class_default_is_still_the_real_bot_api():
    assert X.Telegram.API == "https://api.telegram.org"
    assert not hasattr(X, "environ") or "CC_TELEGRAM_API" not in open(ROOT / "scripts" / "cc" / "cc_extras.py").read()


# ---------------------------------------------------------------- pure parts

def test_family_and_version_as_he_writes_them():
    cat = S.catalog(claude_in=True, claude_default="opus", codex={"installed": False}, codex_list=[], codex_default="",
                    local={"configured": False, "model": None}, local_list=[], ollama_here=[],
                    claude_list=S.claude_models({**PRICES, "claude-opus-4-1": 20}))
    got = {q: (S.match(q, cat, "claude").get("pick") or {}).get("model")
           for q in ("fable 5-2", "fable 5.2", "Fable 5", "claude fable 5.2", "opus 4.1", "opus 4-1", "claude-opus-4-1",
                     "opus", "sonnet 9", "alone")}
    assert got == {"fable 5-2": "fable", "fable 5.2": "fable", "Fable 5": "fable", "claude fable 5.2": "fable",
                   "opus 4.1": "claude-opus-4-1", "opus 4-1": "claude-opus-4-1", "claude-opus-4-1": "claude-opus-4-1",
                   "opus": "opus", "sonnet 9": None, "alone": None}   # an unknown version is never passed through blind


def test_dash_commands_only_at_the_start_and_only_command_words(monkeypatch, tmp_path):
    m = _load(monkeypatch, tmp_path)
    f = m._tg_dash_command
    assert f("—model fable 5-2") == "/model fable 5-2" and f("--model") == "/model" and f("– new") == "/new"
    assert f("—Model@stand_in_bot opus") == "/model@stand_in_bot opus" and f("—stop") == "/stop"
    for keep in ("—modeling is hard", "the —model flag", "-model x", "— it was fine", "--force push", "model fable"):
        assert f(keep) == keep


def test_photo_without_file_size_takes_the_largest():
    ev = X.Telegram.parse_update({"update_id": 1, "message": {"message_id": 3, "chat": {"id": 1}, "photo": [
        {"file_id": "s", "width": 90, "height": 90}, {"file_id": "l", "width": 1280, "height": 960}]}})
    assert ev["file_id"] == "l"
