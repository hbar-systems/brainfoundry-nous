"""The general seat (SEATS-2, 2026-12-21): scripts/cc/cc_general.py.

hbar 2026-12-21: "we shouldn't add more seats for example what if people use Gemini or grok or what else...?"

Checks: Settings' validation (address, auth, key kept when blank, models), the key never reaches the page or a command
line and the file is 0600, model ids "<endpoint>::<model>", the turn over a fake Chat Completions address (tool call
round trip with ids, the read tools confined, a talk-only endpoint sends no tools and says so, an endpoint refusing
tools falls back to talk only once and says it, errors as plain sentences, the provider's cost kept), headers per auth.
"""
from __future__ import annotations

import io
import json
import pathlib
import stat
import sys
import urllib.error

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "cc"))
import cc_general as G  # noqa: E402

KEY = "sk-test-0123456789abcdef"


def ep(**k):
    base = {"name": "fal", "base": "https://fal.run/openrouter/router/openai/v1", "auth": "key", "key": KEY,
            "models": "qwen/qwen3-30b-a3b-instruct-2507, mistralai/mistral-small-3.2-24b-instruct", "tools": True}
    base.update(k)
    return G.validate(base)


# ---- Settings ----

def test_validate_cleans_and_splits():
    e = ep()
    assert e["name"] == "fal" and e["auth"] == "key" and e["tools"] is True
    assert e["models"] == ["qwen/qwen3-30b-a3b-instruct-2507", "mistralai/mistral-small-3.2-24b-instruct"]
    assert G.validate({**e, "base": e["base"] + "/chat/completions/"})["base"] == e["base"]


@pytest.mark.parametrize("bad", [
    {"name": "Has Space"}, {"name": ""}, {"auth": "basic"}, {"base": "ftp://x"}, {"base": "https://u:p@x.io/v1"},
    {"base": "http://api.example.com/v1"}, {"models": ""}, {"models": "a::b"}, {"models": "--yolo"},
    {"key": "two words"}, {"key": ""},
])
def test_validate_refuses(bad):
    with pytest.raises(G.Bad):
        G.validate({"name": "x", "base": "https://api.example.com/v1", "auth": "bearer", "key": KEY, "models": "m1", **bad})


def test_http_only_for_this_box_and_tailnet_and_none_needs_no_key():
    assert G.validate({"name": "pod", "base": "http://100.64.1.2:8000/v1", "auth": "none", "models": "qwen3-8b"})["key"] == ""
    assert G.validate({"name": "here", "base": "http://127.0.0.1:11435/v1", "auth": "none", "models": "llama3.2:3b"})


def test_blank_key_keeps_the_old_one_and_upsert_replaces(tmp_path):
    eps = G.upsert([], {"name": "fal", "base": "https://fal.run/openrouter/router/openai/v1", "auth": "key", "key": KEY, "models": "a/b"})
    eps = G.upsert(eps, {"name": "fal", "base": "https://fal.run/openrouter/router/openai/v1", "auth": "key", "key": "", "models": "a/b c/d"})
    assert len(eps) == 1 and eps[0]["key"] == KEY and eps[0]["models"] == ["a/b", "c/d"]
    assert G.remove(eps, "FAL") == []


def test_file_is_0600_and_the_page_never_sees_the_key(tmp_path):
    p = tmp_path / "state" / G.FILE
    G.save(p, [ep()])
    assert stat.S_IMODE(p.stat().st_mode) == 0o600
    back = G.load(p)
    assert back[0]["key"] == KEY
    pub = json.dumps(G.public(back))
    assert KEY not in pub and '"key_set": true' in pub
    assert KEY not in json.dumps(G.chips(back))


def test_ids_and_chips():
    e = ep(tools=False)
    assert G.model_id("fal", "qwen/x") == "fal::qwen/x"
    assert G.split_id("fal::qwen/x") == ("fal", "qwen/x")
    assert G.split_id("llama3.2:3b") is None and G.split_id("Bad Name::x") is None
    assert G.find([e], "fal::qwen/qwen3-30b-a3b-instruct-2507")[1] == "qwen/qwen3-30b-a3b-instruct-2507"
    assert G.find([e], "other::x") is None
    ch = G.chips([e])
    assert ch[0]["id"] == "fal::qwen/qwen3-30b-a3b-instruct-2507" and ch[0]["talk_only"] and "talk only" in ch[0]["label"]


def test_headers_per_auth():
    assert G.headers(ep())["Authorization"] == "Key " + KEY
    assert G.headers(ep(auth="bearer"))["Authorization"] == "Bearer " + KEY
    assert "Authorization" not in G.headers(G.validate({"name": "p", "base": "http://127.0.0.1:1/v1", "auth": "none", "models": "m"}))


# ---- the turn ----

class Fake:
    """A Chat Completions address: answers from a script of replies, records every request body and header."""
    def __init__(self, replies):
        self.replies = list(replies)
        self.bodies, self.heads = [], []

    def __call__(self, req, timeout=None):
        self.bodies.append(json.loads(req.data.decode()))
        self.heads.append(dict(req.header_items()))
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return _Resp(r)


class _Resp(io.BytesIO):
    def __init__(self, d):
        super().__init__(json.dumps(d).encode())

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def msg(content=None, calls=None, pt=10, ct=5, cost=None):
    u = {"prompt_tokens": pt, "completion_tokens": ct}
    if cost is not None:
        u["cost"] = cost
    m = {"role": "assistant", "content": content}
    if calls:
        m["tool_calls"] = [{"id": f"c{i}", "type": "function", "function": {"name": n, "arguments": json.dumps(a)}} for i, (n, a) in enumerate(calls)]
    return {"choices": [{"message": m}], "usage": u}


PROMPT = "<persona>be kind</persona>\n<message>\nwhat is in notes/a.md?\n</message>"


def test_tool_round_trip(tmp_path):
    (tmp_path / "notes").mkdir()
    (tmp_path / "notes" / "a.md").write_text("garden: tomatoes")
    f = Fake([msg(calls=[("read_file", {"path": "notes/a.md"})], cost=0.00002), msg("It says tomatoes.", cost=0.00001)])
    ran = []

    def run(argv):
        ran.append(argv)
        return (tmp_path / "notes" / "a.md").read_text(), 0
    d = G.run_turn(ep(), "qwen/qwen3-30b-a3b-instruct-2507", "You are the brain.", PROMPT, [], tmp_path, run, opener=f)
    assert d["error"] is None and d["reply"] == "It says tomatoes." and d["steps"] == 1
    assert d["in"] == 20 and d["out"] == 10 and abs(d["cost"] - 0.00003) < 1e-9 and d["talk_only"] is False
    assert ran[0][:3] == ["head", "-c", str(G.cc_private.READ_CAP)]
    b0, b1 = f.bodies
    assert b0["tools"] == G.cc_private.TOOLS and b0["max_tokens"] == G.MAX_OUT
    assert b0["messages"][0]["role"] == "system" and "be kind" in b0["messages"][0]["content"]
    assert b0["messages"][-1] == {"role": "user", "content": "what is in notes/a.md?"}
    tool = b1["messages"][-1]
    assert tool["role"] == "tool" and tool["tool_call_id"] == "c0" and "tomatoes" in tool["content"]
    assert b1["messages"][-2]["tool_calls"][0]["id"] == "c0"
    assert f.heads[0]["Authorization"] == "Key " + KEY
    assert d["messages"] == [{"role": "user", "content": "what is in notes/a.md?"}, {"role": "assistant", "content": "It says tomatoes."}]


def test_a_path_outside_or_a_secret_is_refused_without_running(tmp_path):
    f = Fake([msg(calls=[("read_file", {"path": "../../etc/shadow"}), ("read_file", {"path": ".env"})]), msg("I cannot.")])
    ran = []
    d = G.run_turn(ep(), "m", "", PROMPT, [], tmp_path, lambda a: ran.append(a) or ("", 0), opener=f)
    assert ran == [] and d["reply"] == "I cannot."
    assert all("refused" in m["content"] for m in f.bodies[1]["messages"] if m["role"] == "tool")


def test_no_shell_or_write_tool_is_ever_offered():
    names = {t["function"]["name"] for t in G.cc_private.TOOLS}
    assert names == {"read_file", "list_files", "search"}


def test_talk_only_sends_no_tools_and_says_so(tmp_path):
    f = Fake([msg("Hello.")])
    d = G.run_turn(ep(tools=False), "m", "", PROMPT, [], tmp_path, lambda a: ("", 0), opener=f)
    assert "tools" not in f.bodies[0] and d["talk_only"] is True
    assert "no tools" in f.bodies[0]["messages"][0]["content"]


def test_endpoint_refusing_tools_falls_back_once_and_says_it(tmp_path):
    err = urllib.error.HTTPError("u", 400, "bad", {}, io.BytesIO(b'{"error":"tools are not supported for this model"}'))
    f = Fake([err, msg("Hi there.")])
    d = G.run_turn(ep(), "m", "", PROMPT, [], tmp_path, lambda a: ("", 0), opener=f)
    assert d["error"] is None and d["talk_only"] is True and "talk only" in d["reply"]
    assert "tools" in f.bodies[0] and "tools" not in f.bodies[1]


@pytest.mark.parametrize("code,word", [(401, "refused the key"), (402, "no credit"), (404, "no such model"), (429, "rate limit")])
def test_errors_are_plain_sentences_and_never_carry_the_key(tmp_path, code, word):
    err = urllib.error.HTTPError("u", code, "x", {}, io.BytesIO(KEY.encode()))
    d = G.run_turn(ep(), "m", "", PROMPT, [], tmp_path, lambda a: ("", 0), opener=Fake([err]))
    assert d["reply"] == "" and word in d["error"] and KEY not in d["error"]


def test_tool_loop_ends(tmp_path):
    f = Fake([msg(calls=[("list_files", {"path": "."})])] * G.MAX_STEPS + [msg("done")])
    d = G.run_turn(ep(), "m", "", PROMPT, [], tmp_path, lambda a: ("a\n", 0), opener=f)
    assert d["reply"] == "done" and "tools" not in f.bodies[-1]


def test_probe(tmp_path):
    assert G.probe(ep(), "m", opener=Fake([msg("o")])) is None
    assert "refused the key" in G.probe(ep(), "m", opener=Fake([urllib.error.HTTPError("u", 401, "x", {}, io.BytesIO(b""))]))
