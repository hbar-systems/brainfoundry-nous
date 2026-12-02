"""NOTIFY-1 (2026-12-02): a card never expires unseen.

hbar 2026-12-02: "we need notification on this because I've been noticing. I'm missing stuff often times". A card
raised in the console reached the page only; after 15 minutes it ended without a word. These tests pin: one line
at two thirds of a card's life, one line when it expired, never twice, nothing for an answered card, no buttons,
and that a notice never approves or lengthens anything.

Run from repo root:
    pytest tests/test_cc_card_notice.py -v
"""
from __future__ import annotations

import importlib.util
import pathlib
import sys
import threading
import time

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
pytest.importorskip("permitd")


class FakeTG:
    def __init__(self, ok=True, owner=42):
        self.sent, self.calls, self.ok, self._owner = [], [], ok, owner

    def owner(self):
        return self._owner

    def call(self, method, **p):
        self.calls.append((method, p))
        if self.ok:
            self.sent.append(p["text"])
        return {"ok": self.ok}


def _load(monkeypatch, tmp_path, ttl=900):
    monkeypatch.delenv("CC_POSTURE", raising=False)
    monkeypatch.delenv("CC_CARD_NOTICE", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("CC_CWD", str(tmp_path / "brain"))
    monkeypatch.setenv("CC_BOX", "1")
    monkeypatch.setenv("CC_PERMIT_TTL", str(ttl))
    for k in ("ONE_SECRET", "BRAIN_API_KEY", "CC_OPERATOR_TOKEN"):
        monkeypatch.delenv(k, raising=False)
    spec = importlib.util.spec_from_file_location("cc_bridge_notice", ROOT / "scripts" / "cc" / "cc-bridge.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules["cc_bridge_notice"] = m
    spec.loader.exec_module(m)
    m.RUNS.clear(); m.ASKS.clear(); m.SETTLED.clear()
    tg = FakeTG()
    monkeypatch.setattr(m, "TG", tg)
    return m, tg


def _waiting(m, command="echo hello", title="DEFENSE"):
    """A console card with its hook waiting: (thread, out, permit id)."""
    run = m.Run(None, "do it", title=title); m.RUNS[run.id] = run
    cards, out = [], {}
    run.attach(lambda kind, payload: cards.append(payload) if kind == "ask" else None)
    th = threading.Thread(target=lambda: out.setdefault("d", m._box_ask("Bash", {"command": command})), daemon=True)
    th.start()
    for _ in range(150):
        if cards:
            break
        time.sleep(0.02)
    assert cards, "no card was raised"
    return th, out, cards[0]["id"]


def test_a_console_card_warns_once_at_two_thirds(monkeypatch, tmp_path):
    m, tg = _load(monkeypatch, tmp_path)
    th, out, pid = _waiting(m)
    t0 = time.time()
    assert m._card_tick(t0) == [] and tg.sent == []              # fresh: nothing
    assert m._card_tick(t0 + 550) == []                          # under two thirds: nothing
    m._card_tick(t0 + 620); m._card_tick(t0 + 640); m._card_tick(t0 + 800)
    assert len(tg.sent) == 1
    line = tg.sent[0]
    assert "expires in about 5 minutes" in line and "echo hello" in line and "DEFENSE" in line and "open the console" in line
    assert "reply_markup" not in tg.calls[0][1]                  # a notice carries no Allow button
    assert m.GATE.get(pid).status == "proposed"                  # and decides nothing
    m._decide_permit(pid, "deny"); th.join(3)
    m._card_tick(t0 + 2000)
    assert len(tg.sent) == 1 and m.CARD_CARDS == {}              # refused by him: no expiry line


def test_an_expired_card_is_said_once_with_what_waits(monkeypatch, tmp_path):
    m, tg = _load(monkeypatch, tmp_path, ttl=2)
    th, out, pid = _waiting(m, "sudo journalctl -u ssh")
    m._card_tick()
    th.join(5)
    assert out["d"]["behavior"] == "deny" and "expired" in out["d"]["message"]
    for _ in range(3):
        m._card_tick(time.time() + 5)
    gone = [x for x in tg.sent if "expired with no answer" in x]
    assert len(gone) == 1 and "sudo journalctl -u ssh" in gone[0] and "Nothing ran" in gone[0]
    assert m.GATE.get(pid).status == "denied"


def test_an_answered_card_says_nothing(monkeypatch, tmp_path):
    m, tg = _load(monkeypatch, tmp_path)
    th, out, pid = _waiting(m)
    m._card_tick()
    code, d = m._approve_permit(pid, m.GATE.get(pid), "page")
    assert code == 200; th.join(3)
    m._card_tick(time.time() + 5000)
    assert tg.sent == []


def test_a_card_nobody_waits_on_gets_no_warning_but_its_end_is_said(monkeypatch, tmp_path):
    m, tg = _load(monkeypatch, tmp_path, ttl=1)
    r = m.GATE.call("box_act", {"platform": "box", "method": "Bash", "action_id": "x", "summary": "left over", "remember_ok": False})
    m._card_tick(time.time() + 0.8)
    assert tg.sent == []                                          # he cannot answer it any more: no warning
    time.sleep(1.3)
    m._card_tick()
    assert [x for x in tg.sent if "left over" in x and "expired with no answer" in x] == tg.sent and len(tg.sent) == 1


def test_a_send_that_fails_is_tried_again_then_given_up(monkeypatch, tmp_path):
    m, tg = _load(monkeypatch, tmp_path)
    th, out, pid = _waiting(m)
    t0 = time.time()
    tg.ok = False
    assert m._card_tick(t0 + 620) == [] and m.CARD_SENT == []     # a failed send does not use up the hour
    tg.ok = True
    assert len(m._card_tick(t0 + 640)) == 1
    m._decide_permit(pid, "deny"); th.join(3)


def test_no_phone_paired_is_quiet(monkeypatch, tmp_path):
    m, tg = _load(monkeypatch, tmp_path)
    monkeypatch.setattr(m, "TG", None)
    assert m._card_send("x") is False
    monkeypatch.setattr(m, "TG", FakeTG(owner=None))
    assert m._card_send("x") is False


def test_card_lines_have_their_own_hour_and_do_not_eat_notify(monkeypatch, tmp_path):
    m, tg = _load(monkeypatch, tmp_path)
    for i in range(30):
        m._card_send(f"c{i}")
    assert len(tg.sent) == m.CARD_NOTICE_HOUR + 1 and tg.sent[-1].startswith("More than")
    assert m._notify("watch line")[0] == 200


def test_a_step_refused_with_no_page_open_is_said(monkeypatch, tmp_path):
    m, tg = _load(monkeypatch, tmp_path)
    d = m._box_ask("Bash", {"command": "touch /tmp/nobody"})
    assert d["behavior"] == "deny"
    for _ in range(100):
        if tg.sent:
            break
        time.sleep(0.02)
    assert len(tg.sent) == 1 and "no console page was open" in tg.sent[0] and "touch /tmp/nobody" in tg.sent[0]


def test_the_line_that_meets_the_cap_is_kept_by_its_sender(monkeypatch, tmp_path):
    m, tg = _load(monkeypatch, tmp_path)
    codes = [m._notify(f"l{i}")[0] for i in range(12)]
    assert codes == [200] * 10 + [429, 429]
    assert not any("l10" in x for x in tg.sent)                   # and it really did not go out


def test_ttl_is_unchanged():
    src = (ROOT / "scripts" / "cc" / "cc-bridge.py").read_text()
    assert 'PERMIT_TTL = int(os.environ.get("CC_PERMIT_TTL", "900"))' in src
