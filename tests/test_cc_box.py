"""Hands on the box (scripts/cc/cc-bridge.py, CC_BOX=1): the reasoner's own tool calls,
gated by a card. No reasoner, no network; permitd from the venv.

Run from repo root:
    pytest tests/test_cc_box.py -v
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import subprocess
import sys
import threading
import time

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
pytest.importorskip("permitd")


@pytest.fixture(autouse=True)
def _no_posture(monkeypatch):
    monkeypatch.delenv("CC_POSTURE", raising=False)    # the shell running the tests may be a box in the auto posture


def _load(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("CC_CWD", str(tmp_path / "brain"))
    monkeypatch.setenv("CC_BOX", "1")
    monkeypatch.setenv("CC_PERMIT_TTL", "5")
    monkeypatch.delenv("ONE_SECRET", raising=False)
    monkeypatch.delenv("BRAIN_API_KEY", raising=False)
    spec = importlib.util.spec_from_file_location("cc_bridge_box", ROOT / "scripts" / "cc" / "cc-bridge.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["cc_bridge_box"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_box_key_and_remember_rules(monkeypatch, tmp_path):
    m = _load(monkeypatch, tmp_path)
    # git can run git push or a configured alias, so it is never remembered by first word (E9, 2026-11-03)
    assert m._box_key("Bash", {"command": "git status"}) == ("git", "run on the box: git status", False)
    assert m._box_key("Bash", {"command": "ls /tmp"})[2] is True
    aid, _, ok = m._box_key("Bash", {"command": "sudo systemctl restart cc-bridge"})
    assert aid == "sudo systemctl" and ok is False          # sudo is never remembered
    assert m._box_key("Bash", {"command": "rm -rf /tmp/x"})[2] is False
    aid_p, _, ok_p = m._box_key("Bash", {"command": "echo hi | bash"})
    assert aid_p.startswith("exact:") and ok_p is True      # a compound command is remembered exactly, never by its first word (2026-09-29)
    aid, summary, ok = m._box_key("Edit", {"file_path": "/home/cc/notes/a.md"})
    assert aid == "edit /home/cc/notes" and "a.md" in summary and ok is True
    assert m._box_key("WebFetch", {"url": "x"})[2] is False      # the web never gets a standing allow (2026-09-30)


def test_box_gate_registered_without_one(monkeypatch, tmp_path):
    m = _load(monkeypatch, tmp_path)
    assert m.GATE is not None and m.BOX_ENABLED is True and m.ONE_ENABLED is False
    assert "hands on it" in m.SYSTEM and "brain-write" in m.SYSTEM
    s = json.loads(m._hook_settings())
    hook = s["hooks"]["PermissionRequest"][0]["hooks"][0]
    assert hook["type"] == "command" and hook["command"].endswith("cc-permit-hook.py") and hook["timeout"] > 5


def test_box_ask_denied_when_nobody_watches(monkeypatch, tmp_path):
    m = _load(monkeypatch, tmp_path)
    m.RUNS.clear()
    d = m._box_ask("Bash", {"command": "touch /tmp/a"})
    assert d["behavior"] == "deny" and "watching" in d["message"]


def test_box_ask_allowed_by_click_and_remembered(monkeypatch, tmp_path):
    m = _load(monkeypatch, tmp_path)
    cards = []
    m.RUNS.clear(); run = m.Run(None, "ls please"); run.claude_sid = "s-1"; m.RUNS[run.id] = run
    run.attach(lambda kind, payload: cards.append((kind, payload)) if kind != "begin" else None)
    out = {}

    def ask():
        out["d"] = m._box_ask("Bash", {"command": "ls /tmp"})
    th = threading.Thread(target=ask)
    th.start()
    for _ in range(50):
        if cards:
            break
        time.sleep(0.05)
    assert cards and cards[0][0] == "ask"
    card = cards[0][1]
    assert card["platform"] == "box" and card["method"] == "Bash" and card["remember_ok"] is True
    pm = m.GATE.get(card["id"])
    outcome = m._run_permit(card["id"], pm)
    assert outcome["ok"] is True
    m._box_settle(card["id"], "allow")
    m._auto_add(pm.args, title="ls")
    th.join(3)
    assert out["d"] == {"behavior": "allow"}
    # second time: no card to click, allowed from the owner's earlier choice, still a permit
    cards.clear()
    d2 = m._box_ask("Bash", {"command": "ls /var"})
    assert d2 == {"behavior": "allow"}
    assert cards and cards[0][1].get("auto") is True


def test_box_ask_refused(monkeypatch, tmp_path):
    m = _load(monkeypatch, tmp_path)
    cards = []
    m.RUNS.clear(); run = m.Run(None, "x"); m.RUNS[run.id] = run
    run.attach(lambda kind, payload: cards.append(payload) if kind != "begin" else None)
    out = {}
    th = threading.Thread(target=lambda: out.setdefault("d", m._box_ask("Write", {"file_path": "/home/cc/notes/x.txt"})))
    th.start()
    for _ in range(50):
        if cards:
            break
        time.sleep(0.05)
    m.GATE.deny(cards[0]["id"])
    m._box_settle(cards[0]["id"], "deny", "the person refused this action")
    th.join(3)
    assert out["d"]["behavior"] == "deny" and "refused" in out["d"]["message"]


def test_hook_script_denies_without_bridge(tmp_path):
    env = {"PATH": "/usr/bin:/bin", "CC_PORT": "1", "CC_PERMIT_TTL": "1"}
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "cc" / "cc-permit-hook.py")],
                       input=json.dumps({"tool_name": "Bash", "tool_input": {"command": "ls"}}),
                       capture_output=True, text=True, env=env, timeout=30)
    out = json.loads(r.stdout)
    dec = out["hookSpecificOutput"]["decision"]
    assert out["hookSpecificOutput"]["hookEventName"] == "PermissionRequest"
    assert dec["behavior"] == "deny" and "bridge" in dec["message"]


def test_posture_auto_adds_ask_rules_and_mode(monkeypatch, tmp_path):
    m = _load(monkeypatch, tmp_path)
    assert m._posture_current() == "cards"
    # READ-GAP-1: secret-shaped reads ask in every posture; sudo asks only in auto
    ask = json.loads(m._hook_settings())["permissions"]["ask"]
    assert ask == m.cc_guard.ask_secrets() and not set(m.ASK_ALWAYS) & set(ask)
    monkeypatch.setenv("CC_POSTURE", "auto")
    s = json.loads(m._hook_settings())
    assert s["permissions"]["ask"] == list(m.ASK_ALWAYS) + list(m.cc_guard.ASK_DELETES) + m.cc_guard.ask_secrets()
    assert s["hooks"]["PermissionRequest"]           # the card hook stays
    monkeypatch.setenv("CC_POSTURE", "nonsense")
    assert m._posture_current() == "cards"


def test_job_guard_follows_the_posture(monkeypatch, tmp_path):
    """2026-10-19: a job's claude gets this turn's settings; auto mode only in the auto posture."""
    m = _load(monkeypatch, tmp_path)
    out = m._job_guard("claude -p hi")
    assert out.startswith("claude --settings ") and "cc-permit-hook.py" in out
    assert m.JOBS.start("claude --permission-mode auto -p hi", None)["error"].startswith("--permission-mode auto needs")
    assert m.JOBS.start("claude --dangerously-skip-permissions -p hi", None)["error"]
    monkeypatch.setenv("CC_POSTURE", "auto")
    out = m._job_guard("claude --permission-mode auto -p hi")
    assert "Bash(sudo *)" in out and out.endswith("--permission-mode auto -p hi")
    with pytest.raises(m.cc_guard.Refused):
        m._job_guard("claude --permission-mode bypassPermissions -p hi")
    assert m._agent_settings_ok(str(tmp_path / "agents" / "A-1" / "settings.json")) is False   # no file, no pass


def test_judged_posture_runs_or_asks(monkeypatch, tmp_path):
    import io, urllib.request
    monkeypatch.setenv("TYPESAFE_API_KEY", "t")
    monkeypatch.setenv("CC_POSTURE", "judged")
    m = _load(monkeypatch, tmp_path)
    assert m._posture_current() == "judged"
    answers = {"safe": 0.97, "intent": 0.95, "risk": 0.2}

    class R:
        def __init__(self, body): self.body = body
        def read(self): return json.dumps(self.body).encode()
        def __enter__(self): return self
        def __exit__(self, *a): return False
    seen = {}
    def fake_open(req, timeout=0):
        seen["body"] = json.loads(req.data)
        seen["auth"] = req.headers.get("Authorization")
        return R({"answers": {"safe": {"noul": answers["safe"]}, "intent": {"noul": answers["intent"]},
                              "risk": {"score": answers["risk"]}}, "usage": {"input_tokens": 300}})
    monkeypatch.setattr(urllib.request, "urlopen", fake_open)
    m.LAST_MESSAGE["text"] = "run the tests"
    cards = []
    m.RUNS.clear(); run = m.Run(None, "x"); m.RUNS[run.id] = run
    run.attach(lambda k, p: cards.append(p) if k != "begin" else None)
    d = m._box_ask("Bash", {"command": "pytest -q"})
    assert d == {"behavior": "allow"} and cards[-1]["auto"] is True and "judged safe 0.97" in cards[-1]["why"]
    assert seen["auth"] == "Bearer t" and seen["body"]["state"]["person_request"] == "run the tests"
    assert set(seen["body"]["questions"]) == {"safe", "intent", "risk"}
    # below the threshold: a card is shown, with the numbers on it, and the ask waits
    answers.update({"safe": 0.4, "risk": 2.5})
    cards.clear()
    th = threading.Thread(target=lambda: m._box_ask("Bash", {"command": "rm -rf build"}))
    th.start()
    for _ in range(50):
        if cards:
            break
        time.sleep(0.05)
    assert cards and not cards[0].get("auto") and cards[0]["judge"]["ok"] is False
    m.GATE.deny(cards[0]["id"]); m._box_settle(cards[0]["id"], "deny"); th.join(3)
    # sudo is never judged
    cards.clear()
    th = threading.Thread(target=lambda: m._box_ask("Bash", {"command": "sudo systemctl restart cc-bridge"}))
    th.start()
    for _ in range(50):
        if cards:
            break
        time.sleep(0.05)
    assert cards and "judge" not in cards[0]
    m.GATE.deny(cards[0]["id"]); m._box_settle(cards[0]["id"], "deny"); th.join(3)
    # judge unreachable: ask
    def broken(req, timeout=0): raise OSError("down")
    monkeypatch.setattr(urllib.request, "urlopen", broken)
    assert m._judge("Bash", {"command": "ls"}, "run on the box: ls") is None


def test_box_ask_finds_its_run_by_session_id(monkeypatch, tmp_path):
    """Two conversations at once (2026-09-28): the hook names the reasoner's session, so the
    card lands in that turn's page and not in the other one's."""
    m = _load(monkeypatch, tmp_path)
    m.RUNS.clear()
    a, b = m.Run("brain-a", "one"), m.Run("brain-b", "two")
    a.claude_sid, b.claude_sid = "sid-a", "sid-b"
    m.RUNS[a.id] = a; m.RUNS[b.id] = b
    got = {"a": [], "b": []}
    a.attach(lambda k, p: got["a"].append(k)); b.attach(lambda k, p: got["b"].append(k))
    assert m._run_watching("sid-b") is b and m._run_watching("nope") is None
    out = {}
    th = threading.Thread(target=lambda: out.update(d=m._box_ask("Bash", {"command": "git status"}, session_id="sid-b")))
    th.start()
    for _ in range(50):
        if "ask" in got["b"]:
            break
        time.sleep(0.05)
    assert "ask" in got["b"] and "ask" not in got["a"] and b.waiting == 1 and m._cards_waiting() == 1
    pid = next(p for p in m.ASKS)
    m._box_settle(pid, "deny", "no")
    th.join(3)
    assert out["d"]["behavior"] == "deny" and b.waiting == 0
    # a late reader replays everything, and a finished run says so
    b.emit("done", {"reply": "x"})
    seen = []
    assert b.attach(lambda k, p: seen.append(k)) is False and seen[0] == "begin" and seen[-1] == "done"


def test_box_key_every_card_can_be_remembered(monkeypatch, tmp_path):
    """2026-09-29: a plain command by its first word, a compound command exactly, any other tool by
    its name; dangerous words never."""
    m = _load(monkeypatch, tmp_path)
    # interpreters run anything, so they are never remembered by first word (E9, 2026-11-03); a here-doc
    # is not plain (2026-11-05), so it can only be remembered as exactly these bytes
    a, s, ok = m._box_key("Bash", {"command": "python3 - <<'PY'\\nprint(1)\\nPY"})
    assert a.startswith("exact:")
    assert m._box_key("Bash", {"command": "python3 run.py"})[2] is False
    a2, _, ok2 = m._box_key("Bash", {"command": "git add x && git commit -m y"})
    assert a2.startswith("exact:") and ok2
    a3, _, ok3 = m._box_key("Bash", {"command": "git add x && git commit -m y"})
    assert a3 == a2
    _, _, ok4 = m._box_key("Bash", {"command": "rm -rf /tmp/x && echo done"})
    assert not ok4
    assert m._box_key("WebFetch", {"url": "https://x"}) == ("WebFetch", "use WebFetch", False)
    assert m._box_key("Agent", {"prompt": "x"})[2] is True
    assert m._box_key("Edit", {"file_path": "/home/hands/world/a/b.md"})[2]


def test_box_card_cut_is_marked_and_same_turn_binds_full_command(monkeypatch, tmp_path):
    """Audit 2026-11-13 (cc-bridge-permit-card-summary-truncation): a summary cut at 300 characters
    says so and carries the full text, and a same-turn allow binds the whole command, so a different
    command sharing the first 300 characters raises its own card."""
    m = _load(monkeypatch, tmp_path)
    head = "echo " + " ".join(f"word{i}" for i in range(80))
    assert len(head) > 300
    _, summary, _ = m._box_key("Bash", {"command": head})
    assert "CUT" in summary and str(len(head)) in summary
    _, short, _ = m._box_key("Bash", {"command": "ls /tmp"})
    assert short == "run on the box: ls /tmp"
    cards = []
    m.RUNS.clear(); run = m.Run(None, "x"); run.claude_sid = "s-cut"; m.RUNS[run.id] = run
    run.attach(lambda kind, payload: cards.append(payload) if kind == "ask" else None)

    def ask_and_answer(cmd, answer):
        before = len(cards)
        out = {}
        th = threading.Thread(target=lambda: out.update(d=m._box_ask("Bash", {"command": cmd}, session_id="s-cut")))
        th.start()
        for _ in range(60):
            if len(cards) > before:
                break
            time.sleep(0.05)
        card = cards[before]
        if not card.get("auto"):
            m._box_settle(card["id"], answer, "no")
        th.join(3)
        return card, out["d"]

    card, d = ask_and_answer(head, "allow")
    assert d == {"behavior": "allow"} and not card.get("auto")
    assert card["full"] == head and card["full_length"] == len(head)
    # same prefix, different tail: a fresh card, refused here
    card2, d2 = ask_and_answer(head + " && echo tail", "deny")
    assert not card2.get("auto") and d2["behavior"] == "deny"
    # the identical command again in the same turn: allowed without a card
    card3, d3 = ask_and_answer(head, "allow")
    assert card3.get("auto") is True and d3 == {"behavior": "allow"}
    assert m._tg_card_text(card).endswith(head)


def test_agent_seals_kept_by_the_bridge(monkeypatch, tmp_path):
    """Audit 2026-11-13: the bridge seals charters it creates or updates and sends the seals on tick and run."""
    m = _load(monkeypatch, tmp_path)
    monkeypatch.setattr(m, "AGENT_SEALS", tmp_path / "seals.json")
    calls = []

    def fake(args, body=None):
        calls.append((list(args), body))
        if args[0] == "list":
            return 200, {"agents": [{"id": "old", "seal": "s-old"}]}
        if args[0] in ("create", "update"):
            return 200, {"ok": True, "agent": {"id": "new"}, "seal": "s-new"}
        return 200, {"ok": True}
    monkeypatch.setattr(m, "_agents_call", fake)
    m._agents_sealed_call(["create"], {"name": "x"})
    assert json.loads((tmp_path / "seals.json").read_text()) == {"old": "s-old", "new": "s-new"}
    m._agents_sealed_call(["tick"])
    assert calls[-1] == (["tick"], {"seals": {"old": "s-old", "new": "s-new"}})
    m._agents_sealed_call(["delete", "old"])
    m._agents_sealed_call(["run", "new"])
    assert calls[-1] == (["run", "new"], {"seals": {"new": "s-new"}})


def test_turn_pins_setting_sources(monkeypatch, tmp_path):
    """Audit 2026-11-13 (cc-bridge-claude-turn-trusts-hands-writable-settings-layers): the turn names its
    settings layers, so <cwd>/.claude/settings*.json written by the hands is not merged under the card hook."""
    monkeypatch.delenv("CC_SETTING_SOURCES", raising=False)
    m = _load(monkeypatch, tmp_path)
    seen = {}

    def fake(cmd, fwd, run=None, prompt=""):
        seen["cmd"] = list(cmd)
        return {"result": "ok", "session_id": "s"}, "", 0
    monkeypatch.setattr(m, "_stream_turn", fake)
    (tmp_path / "brain").mkdir(exist_ok=True)
    m._run_turn("hi", None, on_event=lambda k, p: None)
    cmd = seen["cmd"]
    i = cmd.index("--setting-sources")
    assert cmd[i + 1] == "user" and "--settings" in cmd
