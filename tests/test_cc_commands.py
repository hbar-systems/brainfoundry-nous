"""The "/" list (SEATS-2, 2026-12-21): scripts/cc/cc_commands.py.

hbar 2026-12-21: "we should surface Claude code to terminal offers such that it can be offered now here through the UI".

Checks: each seat sees only what it supports (Claude's measured headless commands and skills; Codex its effort and
the console's; the Any-model seat neither posture nor seat commands), search order, skill front matter, seat-command
parsing refuses anything but a plain line, effort/plan held on the thread become the seat's own flags and never a
looser mode, the words at rest.
"""
from __future__ import annotations

import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "cc"))
import cc_commands as K  # noqa: E402

SKILLS = [{"name": "verify", "description": "Fact-check and triage anything hbar sends. Long tail."},
          {"name": "new", "description": "a skill that would shadow /new"},
          {"name": "dataviz", "description": "Use this skill whenever you are about to create ANY chart."}]


def cs(seat, skills=None):
    return [x["c"] for x in K.catalog(seat, skills)]


def test_claude_sees_its_headless_commands_and_skills():
    c = cs("claude", SKILLS)
    for x in ("/context", "/compact", "/recap", "/usage", "/effort", "/plan", "/posture", "/verify", "/dataviz"):
        assert x in c
    assert c.count("/new") == 1                         # a skill never shadows a console command
    assert c.index("/dataviz") > c.index("/help")        # skills after the console's own


def test_codex_sees_effort_not_claude_commands():
    c = cs("codex", SKILLS)
    assert "/effort" in c and "/posture" in c
    for x in ("/context", "/compact", "/plan", "/verify", "/usage"):
        assert x not in c


def test_any_model_seat_sees_neither_posture_nor_seat_commands():
    c = cs("local", SKILLS)
    for x in ("/posture", "/effort", "/plan", "/context", "/compact", "/verify", "/file"):
        assert x not in c
    assert "/new" in c and "/model" in c and "/stop" in c


def test_unknown_seat_is_claude():
    assert cs("nope") == cs("claude")


def test_every_item_has_a_short_line():
    for seat in K.SEATS:
        for x in K.catalog(seat, SKILLS):
            assert x["c"].startswith("/") and 0 < len(x["d"]) <= 120


def test_search_order():
    items = K.catalog("claude", SKILLS)
    r = [x["c"] for x in K.search(items, "co")]
    assert r[:2] == ["/context", "/compact"]
    assert [x["c"] for x in K.search(items, "/com")][0] == "/compact"
    assert "/effort" in [x["c"] for x in K.search(items, "thinking")]     # its words
    assert "/compact" in [x["c"] for x in K.search(items, "summar")]       # its line
    assert len(K.search(items, "")) == len(items)


def test_parse_skill():
    assert K.parse_skill("---\nname: verify\ndescription: Check things. More.\n---\nbody", "x") == {"name": "verify", "description": "Check things. More."}
    assert K.parse_skill("---\ndescription: folded\nuser-invocable: false\n---", "y") is None
    assert K.parse_skill("no front matter", "z") is None
    assert K.parse_skill("---\nname: Bad Name\n---", "z") is None
    assert K.parse_skill("---\ndescription: >\n  first line.\n  second\n---", "fold")["name"] == "fold"
    assert K.first_sentence("Fact-check and triage anything. Long tail.") == "Fact-check and triage anything."


@pytest.mark.parametrize("text,want", [
    ("/compact", ("compact", "")), ("/compact keep the plan", ("compact", "keep the plan")), ("/context", ("context", "")),
    ("/goal tests pass", ("goal", "tests pass")),
    ("/compact $(rm -rf ~)", None), ("/compact a; b", None), ("/memory", None), ("/rewind", None), ("compact", None),
])
def test_seat_command(text, want):
    assert K.seat_command("claude", text) == want


def test_seat_commands_only_on_claude():
    assert K.seat_command("codex", "/compact") is None and K.seat_command("local", "/context") is None


def test_effort_and_plan_become_flags_never_looser():
    e = {}
    K.hold_effort(e, "claude", "high")
    K.hold_effort(e, "codex", "xhigh")
    assert K.claude_flags(e) == ["--effort", "high"]
    assert K.codex_overrides(e) == ["-c", 'model_reasoning_effort="xhigh"']
    K.hold_effort(e, "claude", "default")
    assert K.claude_flags(e) == [] and "claude" not in e["effort"]
    with pytest.raises(ValueError):
        K.hold_effort(e, "claude", "--dangerously-skip-permissions")
    with pytest.raises(ValueError):
        K.hold_effort(e, "local", "high")
    for flags in (K.claude_flags({"effort": {"claude": "bypassPermissions"}}), K.codex_overrides({"effort": {"codex": "x\" -s danger"}})):
        assert flags == []
    assert K.plan_on({"plan": True}) and not K.plan_on({})


def test_at_rest_words():
    assert K.at_rest({}, "claude", None, 0) == []
    w = K.at_rest({"effort": {"claude": "high"}, "plan": True}, "claude", {"used": 50_000, "window": 1_000_000}, 2)
    assert w == ["5% context", "effort high", "plan", "2 running"]
    assert K.at_rest({"plan": True}, "codex", None, 0) == []
