"""Answer from the phone with one press (TG-CHOICES-1, 2026-12-22).

hbar 2026-12-22: "add more interactivity via telegram, example choosing choices you offer; say if an autonomous
process pauses for a time, i can respond on the go."

Runs on TG-FIX-1's stand-in Bot API (tests/test_tg_fake_server.py): the bridge's real poll loop, with only the CLI
faked. Paths: choices in an answer as buttons (and tree, steer, pane, proposal lines); a press "reply" goes on in the
same thread; a press "agent" starts a thread of its own; an old press and a foreign chat's press are refused; a job
that ends needs-you reaches the phone and its press is the page's ruling; a card that waits two minutes; an answer
that waits two minutes; each ask once, inside /notify's budget; security gates only link.
"""
from __future__ import annotations

import json
import pathlib
import sys
import time

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_tg_fake_server import OWNER, _answer_text, lane  # noqa: F401  (the fixture; it also puts scripts/cc on the path)

import cc_phone as P  # noqa: E402

HOST = "console.stand-in.example"
REPLY = ("Two ways to go.\n\n"
         "<tree>{\"title\": \"This thread, 12-22\", \"nodes\": [{\"id\": \"1\", \"label\": \"Mix the hook\", \"state\": \"yours\", "
         "\"ask\": \"mix the hook now\"}, {\"id\": \"2\", \"label\": \"Render\", \"state\": \"done\", \"children\": "
         "[{\"id\": \"2a\", \"label\": \"Upload stems\", \"state\": \"yours\", \"ask\": \"upload the stems\"}]}]}</tree>\n"
         "<steer>{\"system\": \"hbar.music\", \"say\": \"three loops from the september track\"}</steer>\n"
         "<pane>/files</pane>\n"
         "<choices>[{\"label\": \"Cut the intro\", \"send\": \"cut the intro to 8 bars\", \"mode\": \"reply\", \"p\": 65}, "
         "{\"label\": \"Try a new arrangement\", \"send\": \"draft a new arrangement\", \"mode\": \"agent\", \"p\": 30}]</choices>")


@pytest.fixture
def phone(lane, monkeypatch):  # noqa: F811
    m, api, cli, unset, tmp = lane
    monkeypatch.setenv("CC_CONSOLE_HOST", HOST)
    m.NOTIFY_SENT.clear()
    m.PHONE_KEYS.items.clear()
    m.TG_CARDS_TOLD.clear()

    def fake_cli(msg, sid, **kw):
        cli.append((msg, kw.get("model") or ""))
        if "choices please" in msg:
            return REPLY, "c-1", False
        return f"answer to: {msg.splitlines()[0][:60]}", "c-1", False
    monkeypatch.setattr(m, "_run_turn", fake_cli)
    return m, api, cli, tmp


def _buttons(msg):
    return [b for r in (msg.get("reply_markup") or {}).get("inline_keyboard") or [] for b in r]


def _press(api, data, chat=OWNER):
    api._push({"callback_query": {"id": f"cb{api.next_id}", "data": data, "message": {"message_id": 55, "chat": {"id": chat}}}})


def _answered(api, n=0):
    return api.wait(lambda: api.sent("answerCallbackQuery")[n:] and api.sent("answerCallbackQuery")[-1], "the press answered")


# ---------------------------------------------------------------- choices in an answer

def test_an_answer_with_choices_comes_as_text_then_buttons(phone):
    m, api, cli, _t = phone
    api.say("choices please")
    body = api.wait_text("Two ways to go.")
    for tag in ("<choices>", "<tree>", "<steer>", "<pane>", "{\"label\""):
        assert tag not in body["text"]
    assert f"https://{HOST}/files" in body["text"]                          # the pane: a full console link
    texts = [b["text"] for b in _buttons(body)]
    assert texts == ["Cut the intro · 65%", "Try a new arrangement · 30% ↗"]
    assert all(b["callback_data"].startswith("pc:") and len(b["callback_data"].encode()) <= 64 for b in _buttons(body))
    tree = api.wait_text("This thread, 12-22: 3 branches")
    assert [b["text"] for b in _buttons(tree)] == ["Mix the hook", "Upload stems"]     # the "yours" branches only
    steer = api.wait_text("Tell hbar.music: three loops")
    assert [b["text"] for b in _buttons(steer)] == ["Send", "Skip"]


def test_press_reply_goes_on_in_the_same_thread(phone):
    m, api, cli, _t = phone
    api.say("choices please")
    body = api.wait_text("Two ways to go.")
    th = m.TG.state()["thread"]
    reply, agent = _buttons(body)
    _press(api, reply["callback_data"])
    api.wait_text("You chose: Cut the intro")
    assert _answer_text(api).startswith("answer to: cut the intro to 8 bars")
    assert cli[-1][0].startswith("cut the intro to 8 bars")
    assert m.TG.state()["thread"] == th                                      # the same conversation
    assert api.sent("editMessageReplyMarkup")[-1]["reply_markup"] == {"inline_keyboard": []}
    n = len(api.sent("answerCallbackQuery"))
    _press(api, agent["callback_data"])                                      # the same message's other button
    assert "old" in _answered(api, n)["text"]
    assert len([c for c in cli if c[0].startswith("draft")]) == 0


def test_press_agent_starts_a_thread_of_its_own(phone, monkeypatch):
    m, api, cli, _t = phone
    api.say("choices please")
    body = api.wait_text("Two ways to go.")
    th = m.TG.state()["thread"]
    calls = []
    real = m._turn
    monkeypatch.setattr(m, "_turn", lambda text, **kw: (calls.append(kw), real(text, **kw))[1])
    _press(api, _buttons(body)[1]["callback_data"])
    api.wait_text("Started a thread of its own: Try a new arrangement")
    ans = _answer_text(api)
    assert ans.startswith("answer to: draft a new arrangement")
    assert calls[-1]["new"] is True and calls[-1]["thread"] is None and calls[-1]["parent"] == th
    assert m.TG.state()["thread"] == th                                      # the phone's conversation stayed
    assert f"https://{HOST}/talk?thread=" in ans                              # where the new thread lives


def test_tree_branch_press_sends_its_ask(phone):
    m, api, cli, _t = phone
    api.say("choices please")
    tree = api.wait_text("This thread, 12-22")
    _press(api, _buttons(tree)[1]["callback_data"])
    api.wait_text("You chose: Upload stems")
    assert _answer_text(api).startswith("answer to: upload the stems")


def test_steer_send_runs_the_page_door_and_skip_sends_nothing(phone, monkeypatch):
    m, api, cli, _t = phone
    monkeypatch.setattr(m, "_systems_id", lambda raw: raw if raw == "hbar.music" else None)
    monkeypatch.setattr(m, "_systems_thread", lambda sid: ("b-music", False))
    steered = []
    monkeypatch.setattr(m, "_steer", lambda tid, body, start=None: (steered.append((tid, body)), (202, {"ok": True, "system": "hbar.music"}))[1])
    api.say("choices please")
    steer = api.wait_text("Tell hbar.music")
    th = m.TG.state()["thread"]
    send, skip = _buttons(steer)
    _press(api, send["callback_data"])
    api.wait_text("Sent to hbar.music.")
    assert steered == [("b-music", {"message": "three loops from the september track", "from": th})]
    api.say("choices please")
    steer2 = api.wait(lambda: [p for p in api.sent() if p["text"].startswith("Tell hbar.music")][1:] and
                      [p for p in api.sent() if p["text"].startswith("Tell hbar.music")][-1], "the second steer")
    _press(api, _buttons(steer2)[1]["callback_data"])
    api.wait_text("Skipped: nothing was sent to hbar.music.")
    assert len(steered) == 1


def test_a_proposal_comes_as_send_and_skip_on_the_cards_path(phone, monkeypatch):
    m, api, cli, _t = phone
    monkeypatch.setattr(m, "_turn", lambda text, **kw: (200, {"reply": "I propose a label.", "thread": "b7",
                                                              "proposal": {"id": "p-9", "summary": "label the new photos"}}))
    api.say("label them")
    msg = api.wait_text("Proposed: label the new photos")
    assert [(b["text"], b["callback_data"]) for b in _buttons(msg)] == [("Send", "allow:p-9"), ("Skip", "deny:p-9")]


# ---------------------------------------------------------------- refusals

def test_an_old_press_is_refused(phone):
    m, api, cli, _t = phone
    _press(api, "pc:00deadbeef")
    assert _answered(api)["text"] == "That choice is old; nothing was sent."
    assert not cli


def test_a_foreign_chat_press_is_refused(phone):
    m, api, cli, _t = phone
    k = m.PHONE_KEYS.put("g1", {"do": "reply", "send": "rm everything", "label": "x", "thread": None, "chat": OWNER})
    _press(api, "pc:" + k, chat=777)
    assert _answered(api)["text"] == "This brain is private."
    assert not cli and m.PHONE_KEYS.peek(k)                                  # nothing spent, nothing ran
    k2 = m.PHONE_KEYS.put("g2", {"do": "reply", "send": "hello", "label": "x", "thread": None, "chat": 31337})
    _press(api, "pc:" + k2)                                                  # sent to a chat that owned the bot before
    assert "not sent to this chat" in _answered(api, 1)["text"]
    assert not cli


def test_security_cards_in_a_phone_turn_only_link(phone, monkeypatch):
    m, api, cli, _t = phone
    monkeypatch.setattr(m, "_turn", lambda text, **kw: (200, {"reply": "Ready.", "thread": "b7",
                                                              "proposal": {"id": "p-8", "summary": "rm old renders"}}))
    api.say("clean up")
    msg = api.wait_text("waiting for your yes in the console: rm old renders")
    assert "a delete" in msg["text"] and not msg.get("reply_markup")


# ---------------------------------------------------------------- paused work reaches the phone

def _job(**kw):
    return {"id": "J1795900000001", "title": "render the trailer", "ended": time.time() - 30, "rc": 0, "thread": "b-film",
            "thread_title": "film", "status": "needs-you", "line": "pick the cut", "options": ["Cut A", "Cut B"], **kw}


def test_a_job_that_needs_him_reaches_the_phone_once_and_the_press_rules(phone, monkeypatch):
    m, api, cli, _t = phone
    monkeypatch.setattr(m, "_job_asks", lambda: [_job()])
    ruled = []
    monkeypatch.setattr(m, "_action_job", lambda req: (ruled.append(req), (200, {"ok": True, "sent_to": "b-film"}))[1])
    assert m._phone_tick() == ["job:J1795900000001"]
    msg = api.wait_text("Job render the trailer needs you: pick the cut")
    assert f"https://{HOST}/talk?thread=b-film" in msg["text"]
    assert [b["text"] for b in _buttons(msg)] == ["Cut A", "Cut B", "Mark done"]
    assert m._phone_tick() == [] and m._phone_tick() == []                   # never the same ask twice
    _press(api, _buttons(msg)[0]["callback_data"])
    api.wait_text("Ruled on render the trailer: Cut A.")
    assert ruled == [{"id": "J1795900000001", "act": "rule", "choice": "Cut A"}]
    assert len(m.NOTIFY_SENT) == 1                                           # counted in the alert budget


def test_the_ruling_is_the_pages_own(phone, monkeypatch):
    """The press goes through _action_job, the function behind POST /actions/job: the job's thread gets the ruling."""
    m, api, cli, _t = phone
    monkeypatch.setattr(m, "_job_asks", lambda: [_job(thread="b-film")])
    monkeypatch.setattr(m.JOBS, "get", lambda jid, n=0: {"id": jid, "title": "render the trailer", "thread": "b-film"})
    monkeypatch.setattr(m.cc_extras.Jobs, "known", staticmethod(lambda t: bool(t)))
    pushed = []
    monkeypatch.setattr(m, "_queue_push", lambda th, msg, src: (pushed.append((th, msg, src)), (202, {}))[1])
    monkeypatch.setattr(m, "_drain_async", lambda th: None)
    m._phone_tick()
    msg = api.wait_text("needs you")
    _press(api, _buttons(msg)[1]["callback_data"])
    api.wait_text("Ruled on render the trailer: Cut B.")
    assert pushed == [("b-film", "Ruling on job J1795900000001 (render the trailer): Cut B", "ruling")]
    assert m._rulings()["J1795900000001"]["choice"] == "Cut B"


def test_a_job_already_ruled_on_the_page(phone, monkeypatch):
    m, api, cli, _t = phone
    monkeypatch.setattr(m, "_job_asks", lambda: [_job()])
    m._phone_tick()
    msg = api.wait_text("needs you")
    m.STATE_DIR.mkdir(parents=True, exist_ok=True)
    m.RULINGS_FILE.write_text(json.dumps({"J1795900000001": {"act": "rule", "choice": "Cut B"}}))
    _press(api, _buttons(msg)[0]["callback_data"])
    assert _answered(api)["text"] == "Already ruled on the page."


def test_old_jobs_and_the_budget(phone, monkeypatch):
    m, api, cli, _t = phone
    monkeypatch.setattr(m, "_job_asks", lambda: [_job(ended=time.time() - 3 * 3600)])
    assert m._phone_tick() == []                                             # ended hours ago: the page has it
    monkeypatch.setattr(m, "_job_asks", lambda: [_job()])
    m.NOTIFY_SENT[:] = [time.time()] * 11                                    # the hour's alerts are spent
    assert m._phone_tick() == [] and not m.PHONE_ASKED.has("job:J1795900000001")
    m.NOTIFY_SENT.clear()
    assert m._phone_tick() == ["job:J1795900000001"]                         # it goes once there is room
    assert P.Asked(m.PHONE_ASKED.path).has("job:J1795900000001")             # kept on disk, across a restart


class _PM:
    def __init__(self, pid, summary, created):
        self.id, self.args = pid, {"summary": summary, "platform": "box"}
        self._d = {"id": pid, "ttl_seconds": 900, "created_at": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(created))}

    def public(self):
        return dict(self._d)


def test_a_card_that_waits_two_minutes_reaches_the_phone(phone, monkeypatch):
    m, api, cli, _t = phone
    now = time.time()
    cards = [_PM("p-1", "run the tests", now - 130), _PM("p-2", "sudo apt install ffmpeg", now - 130), _PM("p-3", "ls", now - 30)]
    monkeypatch.setattr(m, "GATE", type("G", (), {"pending": staticmethod(lambda: cards)})())
    for c in cards:
        m.ASKS[c.id] = {"event": None, "decision": None, "message": None, "run": None}
    try:
        sent = m._phone_tick(now)
    finally:
        for c in cards:
            m.ASKS.pop(c.id, None)
    assert sent == ["card:p-1", "card:p-2"]                                  # p-3 waited 30 s only
    ok = api.wait_text("A card waits: run the tests")
    assert [b["callback_data"] for b in _buttons(ok)] == ["allow:p-1", "deny:p-1"]   # the card's own Allow / Refuse
    sudo = api.wait_text("sudo apt install ffmpeg")
    assert not sudo.get("reply_markup") and "It is sudo: that yes stays on the page." in sudo["text"]
    assert m._phone_tick(now + 20) == []


def test_a_card_already_on_the_phone_is_not_pinged_again(phone, monkeypatch):
    m, api, cli, _t = phone
    now = time.time()
    monkeypatch.setattr(m, "GATE", type("G", (), {"pending": staticmethod(lambda: [_PM("p-5", "run x", now - 200)])})())
    m.ASKS["p-5"] = {"run": None}
    m.TG_CARDS_TOLD.add("p-5")
    try:
        assert m._phone_tick(now) == []
    finally:
        m.ASKS.pop("p-5", None)


def test_an_answer_that_waits_on_him_reaches_the_phone_and_the_press_answers_there(phone, monkeypatch):
    m, api, cli, _t = phone
    m._threads_save([{"brain": "b-plan", "title": "music plan", "session_id": "s-plan"}])
    r = m.Run("b-plan", "what next", title="music plan")
    r.emit("done", {"reply": "Two ways. Which one?\n<choices>[{\"label\": \"Loops first\", \"send\": \"make the loops first\", "
                             "\"mode\": \"reply\", \"p\": 70}, {\"label\": \"Vocals first\", \"send\": \"record vocals\", \"p\": 30}]</choices>",
                    "thread": "b-plan"})
    m.RUNS[r.id] = r
    try:
        assert m._phone_tick(r.ended + 60) == []                             # not yet two minutes
        assert m._phone_tick(r.ended + 130) == [f"answer:{r.id}"]
        msg = api.wait_text("music plan waits on your answer: Two ways. Which one?")
        assert [b["text"] for b in _buttons(msg)] == ["Loops first · 70%", "Vocals first · 30%"]
        assert m._phone_tick(r.ended + 400) == []
        before = m.TG.state().get("thread")
        _press(api, _buttons(msg)[0]["callback_data"])
        api.wait_text("You chose: Loops first")
        assert _answer_text(api).startswith("answer to: make the loops first")
        assert m.TG.state().get("thread") == before                          # the phone's own conversation untouched
        assert any(x.get("brain") == "b-plan" for x in m._threads_load())
    finally:
        m.RUNS.pop(r.id, None)


def test_an_answer_he_already_moved_on_from_is_not_pinged(phone, monkeypatch):
    m, api, cli, _t = phone
    r = m.Run("b-x", "q", title="t")
    r.emit("done", {"reply": "x <choices>[{\"label\": \"a\", \"send\": \"a\"}]</choices>", "thread": "b-x"})
    m.RUNS[r.id] = r
    try:
        monkeypatch.setattr(m.TIDE, "last_touch", lambda: r.ended + 5)     # he pressed something on the page since
        assert m._phone_tick(r.ended + 200) == []
        r2 = m.Run("b-x", "next", title="t")                                 # or wrote again in that thread
        r2.started = r.started + 1
        m.RUNS[r2.id] = r2
        monkeypatch.setattr(m.TIDE, "last_touch", lambda: 0.0)
        assert m._phone_tick(r.ended + 200) == []
        m.RUNS.pop(r2.id, None)
        r.source = "telegram"                                                # a phone answer already came with buttons
        assert m._phone_tick(r.ended + 200) == []
    finally:
        m.RUNS.pop(r.id, None)


def test_the_asks_can_be_turned_off(phone, monkeypatch):
    m, api, cli, _t = phone
    monkeypatch.setattr(m, "PHONE_ON", False)
    monkeypatch.setattr(m, "_job_asks", lambda: [_job()])
    assert m._phone_tick() == []


# ---------------------------------------------------------------- pure parts

def test_split_reads_blocks_as_the_page_does():
    out = P.split(REPLY)
    assert out["text"] == "Two ways to go."
    assert out["choices"] == [{"label": "Cut the intro", "send": "cut the intro to 8 bars", "mode": "reply", "p": 65},
                              {"label": "Try a new arrangement", "send": "draft a new arrangement", "mode": "agent", "p": 30}]
    assert out["tree"]["counts"] == {"yours": 2, "done": 1} and out["panes"] == ["/files"]
    assert out["steers"] == [{"system": "hbar.music", "say": "three loops from the september track"}]
    assert P.split("x <choices>not json</choices>")["choices"] == [] and P.split("x <choices>not json</choices>")["text"] == "x"
    assert P.split("half <choices>[{\"label\"")["text"] == "half"            # a block cut off is never shown raw
    assert P.split("<proposal>{\"a\": 1}</proposal> ok")["proposal"] is True
    many = "<choices>" + json.dumps([{"label": str(i), "p": 0.4} for i in range(9)]) + "</choices>"
    assert len(P.split(many)["choices"]) == 4 and P.split(many)["choices"][0]["p"] == 40


def test_button_text_fits():
    t = P.button_text({"label": "x" * 200, "p": 55, "mode": "agent"})
    assert len(t) <= P.BUTTON_TEXT and t.endswith(" · 55% ↗")


@pytest.mark.parametrize("text,gate", [("sudo systemctl restart caddy", "sudo"), ("git push origin main", "a push"),
                                       ("bash scripts/push-helper/push.sh . main abc", "a push"), ("rm -rf out/x", "a delete"),
                                       ("delete the old thread", "a delete"), ("post the trailer to Instagram", "public copy"),
                                       ("deploy hbar.music", "public copy"), ("press Update at /update", "Update"),
                                       ("run the tests", None), ("label the new photos", None), ("ls out/", None)])
def test_security_gates(text, gate):
    assert P.security_gate(text) == gate


def test_keys_spend_their_whole_message_once():
    k = P.Keys()
    g = k.group()
    a, b = k.put(g, {"do": "reply"}), k.put(g, {"do": "agent"})
    assert k.peek(a) and k.spend(a)["do"] == "reply"
    assert k.spend(a) is None and k.peek(b) is None
    old = P.Keys(clock=lambda: 0)
    c = old.put("g", {"do": "reply"})
    old.clock = lambda: P.KEY_TTL + 1
    assert old.peek(c) is None
