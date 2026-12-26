"""The companion thread, "our Dot" (FIRST-RUN-2 item 6, 2026-12-22). docs/DOT.md.

Pure parts (scripts/cc/cc_dot.py): a finding needs its fix and a known source; three a day at most; silence when
nothing is real; the same key is not said twice in 30 days; rename; the thread and phone texts; the dead-link
producer against a local stand-in web server (never the internet). Bridge parts: the routes on a served bridge
(operator token, the /notify caller rule for findings), the daily pass writing one assistant message into a pinned
thread and one Telegram line with Task presses, a task and a proposal from one finding.

Run from repo root:
    pytest tests/test_dot.py -v
"""
from __future__ import annotations

import importlib.util
import json
import os
import pathlib
import stat
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "cc"))
import cc_dot as D  # noqa: E402

DAY = "2026-12-22"


def F(n=1, **kw):
    base = {"source": "nightly", "key": f"k{n}", "title": f"Fault {n}", "fault": f"Something {n} is wrong.", "fix": f"fixed line {n}"}
    base.update(kw)
    return base


# ---------------------------------------------------------------- pure

def test_a_finding_without_its_fix_or_with_an_unknown_source_is_refused():
    assert isinstance(D.clean_finding(F(fix="")), str)
    assert isinstance(D.clean_finding(F(fix="   \n ")), str)
    assert isinstance(D.clean_finding(F(source="gossip")), str)
    assert isinstance(D.clean_finding(F(title="")), str)
    assert isinstance(D.clean_finding("not an object"), str)
    ok = D.clean_finding(F(fix="line one\r\nline two", title="  a\n title  "))
    assert ok["fix"] == "line one\nline two" and ok["title"] == "a title"      # the fix keeps its lines


def test_three_a_day_at_most_then_the_rest_waits_for_tomorrow(tmp_path):
    s = D.DotStore(tmp_path / "dot.json")
    for i in range(5):
        assert s.add(D.clean_finding(F(i)), now=1000 + i)[0] == 200
    due = s.due(DAY)
    assert [f["key"] for f in due] == ["k0", "k1", "k2"]
    s.mark_said([f["id"] for f in due], DAY, now=2000)
    assert s.due(DAY) == []                                       # today is full
    assert [f["key"] for f in s.due("2026-12-23")] == ["k3", "k4"]
    assert stat.S_IMODE((tmp_path / "dot.json").stat().st_mode) == 0o600


def test_silence_when_nothing_is_real(tmp_path):
    s = D.DotStore(tmp_path / "dot.json")
    assert s.due(DAY) == [] and D.message([], "en") == "" and D.phone_text([], "en", "x") == ""


def test_the_same_key_is_not_said_twice_in_30_days(tmp_path):
    s = D.DotStore(tmp_path / "dot.json")
    t0 = 1_000_000
    assert s.add(D.clean_finding(F(1)), now=t0)[0] == 200
    assert s.add(D.clean_finding(F(1)), now=t0 + 5)[0] == 409           # already waiting
    s.mark_said([s.due(DAY)[0]["id"]], DAY, now=t0 + 10)
    assert s.add(D.clean_finding(F(1)), now=t0 + 29 * 86400)[0] == 409  # said 29 days ago
    assert s.add(D.clean_finding(F(1)), now=t0 + 31 * 86400)[0] == 200  # a month later it may come again


def test_rename_and_the_brain_name_once(tmp_path):
    s = D.DotStore(tmp_path / "dot.json")
    s.set_name_once("Anne's brain")
    assert s.name() == "Anne's brain"
    s.set_name_once("Other")                      # never replaces a name
    assert s.name() == "Anne's brain"
    assert s.rename("  Kit  ") == "Kit" and s.name() == "Kit"
    assert s.rename("<>**`#") is None and s.name() == "Kit"
    assert s.rename("x" * 80) == "x" * D.NAME_MAX


def test_message_and_phone_text_carry_each_fix_en_and_ru():
    fs = [dict(D.clean_finding(F(1, where="paper/x.tex")), id="a"), dict(D.clean_finding(F(2, fix="a ``` b")), id="b")]
    m = D.message(fs, "en")
    assert m.startswith("2 things in your work need a fix.")
    assert "```text\nfixed line 1\n```" in m and "a ''' b" in m        # a fence in a fix cannot break the block
    assert "Where: paper/x.tex" in m and "from the nightly pass" in m
    p = D.phone_text(fs, "en", "https://c.example/talk?thread=t1")
    assert "1. Fault 1: Something 1 is wrong." in p and "fixed line 1" in p and p.endswith("https://c.example/talk?thread=t1")
    r = D.message(fs[:1], "ru")
    assert r.startswith("В вашей работе одно место") and "Исправление, готовое к вставке" in r
    assert len(D.task_text(dict(fs[0], fix="y" * 900), "Dot")) <= 500


def test_private_addresses_are_never_fetched():
    for u in ("http://localhost:8000/x", "http://127.0.0.1/x", "http://10.0.0.5/a", "http://192.168.1.2/", "http://100.97.177.63:3000/",
              "http://box.local/x", "http://intranet/x", "https://pc.tail1234.ts.net/x"):
        assert D.private_host(u), u
    assert not D.private_host("https://github.com/hbar-systems/x")


class _Stub(BaseHTTPRequestHandler):
    """A stand-in web: /gone 404, /old 410, /fine 200, /nohead 405 on HEAD then 200, /slow never answers in time."""
    def _do(self, head):
        p = self.path
        if p.startswith("/slow"):
            time.sleep(2)
        code = {"/gone": 404, "/old": 410, "/fine": 200}.get(p.split("?")[0], 200)
        if p.startswith("/nohead"):
            code = 405 if head else 200
        self.send_response(code); self.send_header("Content-Length", "0"); self.end_headers()

    def do_HEAD(self):
        self._do(True)

    def do_GET(self):
        self._do(False)

    def log_message(self, *a):
        pass


@pytest.fixture
def web():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Stub)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


def test_http_status_against_a_local_stand_in(web):
    assert D.http_status(web + "/gone") == 404
    assert D.http_status(web + "/old") == 410
    assert D.http_status(web + "/fine") == 200
    assert D.http_status(web + "/nohead") == 200                  # HEAD refused: GET asked
    assert D.http_status(web + "/slow", timeout=0.3) is None      # no answer is no finding


def test_dead_links_in_their_own_documents_become_findings_with_a_paste_ready_line(web):
    chunks = [
        {"document_name": "paper/regularization.tex", "content": "Code and data: https://github.com/someone/private-repo.\nOther https://example.org/fine"},
        {"document_name": "notes/talk.md", "content": "Slides at https://example.org/old, and http://localhost:3000/dev"},
        {"document_name": "notes/talk.md", "content": "again https://github.com/someone/private-repo"},
    ]
    route = {"https://github.com/someone/private-repo": "/gone", "https://example.org/fine": "/fine", "https://example.org/old": "/old"}
    asked = []

    def check(u):
        asked.append(u)
        return D.http_status(web + route[u])
    out = D.link_findings(chunks, check, DAY)
    assert "http://localhost:3000/dev" not in asked                # private: never fetched
    assert asked.count("https://github.com/someone/private-repo") == 1
    assert [f["key"] for f in out] == ["link:https://github.com/someone/private-repo", "link:https://example.org/old"]
    gh = out[0]
    assert gh["source"] == "documents" and gh["where"] == "paper/regularization.tex"
    assert "answers 404" in gh["fault"]
    assert gh["fix"].startswith("Code and data: https://github.com/someone/private-repo (private repository on 2026-12-22;")
    assert all(D.clean_finding(f) and not isinstance(D.clean_finding(f), str) for f in out)
    assert D.link_findings(chunks, lambda u: None, DAY) == []          # nothing answered: nothing said
    assert len(D.link_findings([{"document_name": "d", "content": " ".join(f"https://e{i}.org/x" for i in range(50))}],
                               lambda u: 404, DAY, cap=5)) == 5


# ---------------------------------------------------------------- bridge

OPER = "oper-test-token"


class FakeTG:
    def __init__(self):
        self.sent = []

    def owner(self):
        return 42

    def call(self, method, **p):
        self.sent.append((method, p))
        return {"ok": True, "result": {"message_id": 1}}


def _bridge(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("CC_CWD", str(tmp_path / "brain"))
    monkeypatch.setenv("CC_ASK_TOKEN", "ask-test-token")
    monkeypatch.setenv("CC_OPERATOR_TOKEN", OPER)
    monkeypatch.setenv("BRAIN_API_KEY", "test-key")
    monkeypatch.setenv("CC_CONSOLE_HOST", "console.example")
    monkeypatch.setenv("CC_DOT_LINKS", "0")
    for k in ("CC_TELEGRAM_TOKEN", "CC_TELEGRAM_OWNER", "BRAIN_NAME", "BRAIN_ID"):
        monkeypatch.delenv(k, raising=False)
    (tmp_path / "brain").mkdir(exist_ok=True)
    spec = importlib.util.spec_from_file_location("cc_bridge_dot", ROOT / "scripts" / "cc" / "cc-bridge.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules["cc_bridge_dot"] = m
    spec.loader.exec_module(m)
    calls = []

    def api(method, path, body=None):
        calls.append((method, path, body))
        if path == "/identity":
            return {"display_name": "Ivy"}
        if path == "/sessions":
            return {"session_id": "dot-sess-1"}
        if path.startswith("/sessions/"):
            return {"ok": True}
        if path == "/tasks":
            return {"ok": True, "task": {"id": "t1", "text": body["text"]}}
        return {}
    monkeypatch.setattr(m, "_brain_api", api)
    tg = FakeTG()
    monkeypatch.setattr(m, "TG", tg)
    m.NOTIFY_SENT.clear()
    return m, calls, tg


def _serve(handler):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def _req(port, method, path, body=None, headers=None):
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(f"http://127.0.0.1:{port}/cc{path}", data=data, method=method,
                               headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(r, timeout=10) as resp:
            return resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def test_routes_the_daily_pass_the_phone_and_the_two_presses(monkeypatch, tmp_path):
    m, calls, tg = _bridge(monkeypatch, tmp_path)
    srv = _serve(m.Handler)
    port = srv.server_port
    op = {"X-CC-Operator": OPER, "X-Forwarded-For": "203.0.113.9"}
    ask = {"X-CC-Ask": "ask-test-token", "X-Forwarded-For": "203.0.113.9"}
    stranger = {"X-Forwarded-For": "203.0.113.9"}
    try:
        # the doors
        assert _req(port, "GET", "/dot", headers=stranger)[0] == 403
        assert _req(port, "POST", "/dot/finding", F(1), headers=stranger)[0] == 403
        assert _req(port, "POST", "/dot/name", {"name": "x"}, headers=ask)[0] == 403    # the ask token adds findings only
        code, v = _req(port, "GET", "/dot", headers=op)
        assert code == 200 and v["name"] == "Ivy" and v["today"] == [] and v["thread"] is None
        # findings in: refused without a fix, kept with one, a duplicate refused
        assert _req(port, "POST", "/dot/finding", F(1, fix=""), headers=ask)[0] == 400
        assert _req(port, "POST", "/dot/finding", F(1, source="rumour"), headers=ask)[0] == 400
        for i in range(1, 5):
            assert _req(port, "POST", "/dot/finding", F(i), headers=ask)[0] == 200
        assert _req(port, "POST", "/dot/finding", F(1), headers=op)[0] == 409
        # before nine nothing goes; the forced pass says three, in one message, into a pinned thread
        early = time.mktime(time.strptime("2026-12-22 07:00", "%Y-%m-%d %H:%M"))
        assert m._dot_pass(now=early) == []
        code, out = _req(port, "POST", "/dot/run", {}, headers=op)
        assert code == 200 and out["said"] == 3
        msgs = [b for (meth, p, b) in calls if p == "/sessions/dot-sess-1/messages"]
        assert len(msgs) == 1 and msgs[0]["role"] == "assistant" and msgs[0]["content"].startswith("3 things in your work need a fix.")
        th = next(x for x in m._threads_load() if x["brain"] == "dot-sess-1")
        assert th["pinned"] and th["dot"] and th["title"] == "Ivy"
        # Telegram: one line with the fixes, the thread link and one Task press per finding
        tgm = [p for (meth, p) in tg.sent if meth == "sendMessage"]
        assert len(tgm) == 1 and "fixed line 1" in tgm[0]["text"] and "https://console.example/talk?thread=dot-sess-1" in tgm[0]["text"]
        keys = [b["text"] for r in tgm[0]["reply_markup"]["inline_keyboard"] for b in r]
        assert keys == ["Task: Fault 1", "Task: Fault 2", "Task: Fault 3"]
        # the day is full: a second pass is silent (no message, no ping)
        assert _req(port, "POST", "/dot/run", {}, headers=op)[1]["said"] == 0
        assert len([p for (meth, p) in tg.sent if meth == "sendMessage"]) == 1
        # the pin
        v = _req(port, "GET", "/dot", headers=op)[1]
        assert [f["title"] for f in v["today"]] == ["Fault 1", "Fault 2", "Fault 3"] and v["waiting"] == 1 and v["thread"] == "dot-sess-1"
        # a task, a proposal
        fid = v["today"][0]["id"]
        code, out = _req(port, "POST", "/dot/act", {"id": fid, "as": "task"}, headers=op)
        assert code == 200 and out["task"]["text"].startswith("Fault 1: fixed line 1 (from Ivy)")
        started = []
        monkeypatch.setattr(m, "_turn", lambda text, **kw: started.append((text, kw)) or (200, {}))
        code, out = _req(port, "POST", "/dot/act", {"id": v["today"][1]["id"], "as": "proposal"}, headers=op)
        assert code == 202 and out["thread"] == "dot-sess-1"
        for _ in range(50):
            if started:
                break
            time.sleep(0.05)
        assert started and started[0][1]["thread"] == "dot-sess-1" and started[0][1]["source"] == "dot"
        assert "proposal I can allow" in started[0][0] and "fixed line 2" in started[0][0]
        assert _req(port, "POST", "/dot/act", {"id": "nope", "as": "task"}, headers=op)[0] == 404
        assert _req(port, "POST", "/dot/act", {"id": fid, "as": "delete"}, headers=op)[0] == 400
        states = {f["title"]: f["state"] for f in _req(port, "GET", "/dot", headers=op)[1]["today"]}
        assert states == {"Fault 1": "task", "Fault 2": "proposal", "Fault 3": "said"}
        # rename: the store and the thread's title
        assert _req(port, "POST", "/dot/name", {"name": "Kit"}, headers=op) == (200, {"ok": True, "name": "Kit"})
        assert next(x for x in m._threads_load() if x["brain"] == "dot-sess-1")["title"] == "Kit"
        assert _req(port, "POST", "/dot/name", {"name": "  "}, headers=op)[0] == 400
        assert stat.S_IMODE((tmp_path / ".cc-bridge" / "dot.json").stat().st_mode) == 0o600
    finally:
        srv.shutdown()


def test_the_link_check_runs_once_a_day_inside_the_pass(monkeypatch, tmp_path, web):
    m, calls, tg = _bridge(monkeypatch, tmp_path)
    monkeypatch.setattr(m, "DOT_LINKS_ON", True)
    real = m._brain_api

    def api(method, path, body=None):
        if path == "/documents/search":
            return {"results": [{"document_name": "paper.tex", "content": "Code: https://github.com/a/b and https://example.org/fine"}]}
        return real(method, path, body)
    monkeypatch.setattr(m, "_brain_api", api)
    asked = []
    monkeypatch.setattr(m, "DOT_CHECK", lambda u: asked.append(u) or D.http_status(web + ("/gone" if "github" in u else "/fine")))
    said = m._dot_pass(force=True)
    assert [f["key"] for f in said] == ["link:https://github.com/a/b"]
    assert sorted(set(asked)) == ["https://example.org/fine", "https://github.com/a/b"]
    n = len(asked)
    assert m._dot_pass(force=True) == [] and len(asked) == n     # once a day; nothing new: silence


def test_off_switch_and_the_main_loop_line(monkeypatch, tmp_path):
    m, calls, tg = _bridge(monkeypatch, tmp_path)
    import inspect
    assert "_dot_loop" in inspect.getsource(m.main)
    monkeypatch.setattr(m, "DOT_ON", False)
    m.DOT.add(D.clean_finding(F(1)))
    assert m._dot_pass(force=True) == [] and not tg.sent
