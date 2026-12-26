"""ASK-OPERATOR-1 (2026-12-22): "Ask <operator> to ..." is a press that reaches the operator.

scripts/cc/cc_ask_operator.py (the bridge's door) over api/federation_help.py (the signed help door).
The end-to-end test is a scratch member: the member's brain is the real api app (its owner routes), the
operator's brain is a Door, every check of the record door in place, no network. The press is made the
way the bridge makes it (cc-bridge.py _ask_operator: GET /v1/help/status, POST /v1/help/ask).
"""
import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts" / "cc"))
import cc_ask_operator as AO  # noqa: E402

from tests.test_federation_help import HELPER, MEMBER, OWNER, fh, member_app  # noqa: E402,F401


def _bridge(client, asks, done=None, member="scratch"):
    """The bridge's two calls, against the member brain's app, as cc-bridge.py makes them."""
    def status():
        r = client.get("/v1/help/status", headers=OWNER)
        return r.json() if r.status_code == 200 else None

    def send(body):
        r = client.post("/v1/help/ask", headers=OWNER, json=body)
        d = r.json()
        return bool(r.status_code == 200 and d.get("rid")), d

    def press(kind="private-on"):
        return AO.ask(asks, kind, member=member, brain=MEMBER, done=done or {}, help_status=status(), send=send)

    return press, status


def test_scratch_member_press_reaches_the_operator_once(member_app):
    asks = AO.Asks(member_app.tmp / "bridge" / "asks.json")
    press, status = _bridge(member_app.client, asks)

    code, out = press()
    assert code == 200 and out["ok"] and not out.get("already") and out["ask"]["delivered"] is True

    inbox = fh.inbox(member_app.h)
    assert inbox["open"] == 1 and len(inbox["requests"]) == 1          # exactly one ask on the operator's side
    card = inbox["requests"][0]
    assert card["from"] == MEMBER and card["pressed"] == ["ask:private-on"] and card["screen"] == "/cc"
    assert card["words"].startswith("ASK private-on from scratch: please turn on the private brain")
    assert "BRIDGE_USER=scratch-cc bash scripts/cc/set-env.sh CC_PRIVATE" in card["words"]   # the one action that grants it
    assert "sudo systemctl restart cc-bridge-scratch" in card["words"]

    # a second press (and a reload) sends nothing new: one open ask per kind
    code, again = press()
    assert code == 200 and again["already"] and again["ask"]["rid"] == out["ask"]["rid"]
    assert len(fh.inbox(member_app.h)["requests"]) == 1

    # the tile after a reload: "Asked"
    st = AO.state(AO.Asks(asks.path), status(), {})
    assert st["asks"]["private-on"]["rid"] == out["ask"]["rid"] and st["ready"] is True

    # another kind is its own ask
    code, cx = press("codex-install")
    assert code == 200 and cx["ok"] and len(fh.inbox(member_app.h)["requests"]) == 2

    # the operator answers: the ask is closed, a new press may ask again
    fh.answer(member_app.h, frm=MEMBER, rid=out["ask"]["rid"], words="on")
    st = AO.state(asks, status(), {})
    assert st["asks"]["private-on"]["answered"] is True and st["asks"]["private-on"]["answer"] == "on"
    code, third = press()
    assert code == 200 and not third.get("already") and third["ask"]["rid"] != out["ask"]["rid"]


def test_turned_on_clears_the_ask(member_app):
    asks = AO.Asks(member_app.tmp / "bridge" / "asks.json")
    press, status = _bridge(member_app.client, asks)
    assert press()[1]["ok"]
    st = AO.state(asks, status(), {"private-on": True})
    assert "private-on" not in st["asks"] and asks.load() == {}
    code, out = AO.ask(asks, "private-on", member="scratch", brain=MEMBER, done={"private-on": True},
                       help_status=status(), send=lambda b: pytest.fail("sent while on"))
    assert code == 409 and out["on"] is True


def test_name_comes_from_config(member_app, monkeypatch):
    assert member_app.client.get("/v1/help/status", headers=OWNER).json()["name"] is None
    (member_app.tmp / "app" / "help.json").write_text(json.dumps({"helper": HELPER, "name": "hbar"}))
    assert member_app.client.get("/v1/help/status", headers=OWNER).json()["name"] == "hbar"
    monkeypatch.setenv("BRAIN_HELP_NAME", "  Ada   Lovelace ")
    assert member_app.client.get("/v1/help/status", headers=OWNER).json()["name"] == "Ada Lovelace"


def test_name_from_the_helper_peer(member_app, monkeypatch, tmp_path):
    from api import hbar_commands
    peers = tmp_path / "peers2.json"
    peers.write_text(json.dumps([{"brain_id": HELPER, "endpoint": "https://h.example", "public_key": "k", "name": "hbar"}]))
    monkeypatch.setattr(hbar_commands, "_PEERS_PATH", peers)
    assert member_app.client.get("/v1/help/status", headers=OWNER).json()["name"] == "hbar"


def test_no_helper_says_so_and_sends_nothing(tmp_path):
    asks = AO.Asks(tmp_path / "asks.json")
    hs = {"ready": False, "message": fh.NO_HELPER, "asked": []}
    code, out = AO.ask(asks, "private-on", member="m", brain="", done={}, help_status=hs,
                       send=lambda b: pytest.fail("sent without a helper"))
    assert code == 409 and out["error"] == fh.NO_HELPER and asks.load() == {}


def test_unknown_kind_and_no_free_text(tmp_path):
    asks = AO.Asks(tmp_path / "asks.json")
    code, out = AO.ask(asks, "anything", member="m", brain="", done={}, help_status={"ready": True},
                       send=lambda b: pytest.fail("sent"))
    assert code == 400
    sent = []
    AO.ask(asks, "private-on", member="m", brain="", done={}, help_status={"ready": True, "asked": []},
           send=lambda b: (sent.append(b), (True, {"rid": "help-0000000001-0123456789ab", "receipt": {}}))[1])
    assert set(sent[0]) == {"screen", "pressed", "words", "lang"}
    assert sent[0]["words"] == AO.words("private-on", "m")


def test_single_brain_grant_names_the_plain_units():
    w = AO.words("private-on", "", "brain-solo")
    assert "from brain-solo" in w and "BRIDGE_USER=cc " in w and "restart cc-bridge\n" in w
    assert "bash scripts/cc/install-codex.sh ada" in AO.words("codex-install", "ada")


def test_bridge_wiring():
    src = (ROOT / "scripts" / "cc" / "cc-bridge.py").read_text()
    assert 'route == "/ask-operator"' in src and "_ask_operator(str(req.get(\"kind\")" in src
    assert '"/ask-operator"' not in src.split('if route not in ("/ask", "/jobs/start"')[1].split(")")[0]   # operator token only
