"""FIRST-RUN-2 (2026-12-22): the first run that beats Codex's onboarding (api/first_run.py, docs/IMPORT.md
"First run 2"). Synthetic homes only: no test reads a real ~/.claude, ~/.codex or ~/.cursor.

- the detect card: Claude Code, Codex, Cursor, the Claude and ChatGPT apps, sized only, each off by default;
- "How I work": CLAUDE.md, AGENTS.md, skills, Cursor rules as ONE proposal; MCP configs, settings.json,
  config.toml, auth and credential files are never listed, never sent, refused by the brain;
- Cursor's chat history: shown with its size, "not verified", never offered;
- size tiers: media and files over 25 MB become index cards (hash or fingerprint), fetched back through the
  courier only when its own list on the computer names them unchanged; the storage offer's triggers;
- the first map: areas from the list alone, each with its source, "Looks right?".
"""
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from tests.test_move_in_survey import NOW, server, h, li, ls  # noqa: F401  (fixture and helpers)
from tests.test_laptop_agent import _run_line, needs_shell
from tests.test_music_courier import brain, _install, _env  # noqa: F401
from tests.test_agent_history import codex_session, claude_code_session
from api import first_run as fr

SECRETS = ("SECRET-SETTINGS", "SECRET-MCP", "SECRET-CONFIG", "SECRET-AUTH", "SECRET-CRED", "SECRET-CURSOR-MCP")
BIG = 26 * 1024 ** 2


def _synthetic_home(home: Path, teaching: int = 41):
    """A made-up member: a teacher with Claude Code, Codex and Cursor, the two chat apps, and a video."""
    files = {
        # the tools' instructions (offered as "How I work")
        ".claude/CLAUDE.md": "Answer in short sentences. Never use em dashes.",
        ".claude/skills/grader/SKILL.md": "---\nname: grader\ndescription: grades essays against my rubric\n---\nSteps...",
        ".codex/AGENTS.md": "Run the tests before you say done.",
        ".cursor/rules/style.mdc": "---\nalwaysApply: true\n---\nUse British spelling.",
        "code/site/CLAUDE.md": "This repo deploys with make deploy.",
        # never: setup and tokens next to them
        ".claude/settings.json": '{"env": {"API": "SECRET-SETTINGS"}}',
        ".claude/.credentials.json": '{"t": "SECRET-CRED"}',
        ".claude/mcp.json": '{"k": "SECRET-MCP"}',
        ".claude/skills/grader/config.json": '{"k": "SECRET-CONFIG"}',
        ".mcp.json": '{"k": "SECRET-MCP"}',
        ".codex/config.toml": 'token = "SECRET-CONFIG"',
        ".codex/auth.json": '{"k": "SECRET-AUTH"}',
        ".cursor/mcp.json": '{"k": "SECRET-CURSOR-MCP"}',
        ".cursor/rules/mcp-settings.mdc": "SECRET-CURSOR-MCP",
        # history and app folders
        ".codex/sessions/2026/12/01/rollout-2026-12-01T10-00-00-0199bbbb.jsonl": codex_session().decode(),
        ".claude/projects/-Users-sam-teaching-tools/5b1c2d3e-0000-4000-8000-00000000abcd.jsonl": claude_code_session().decode(),
        ".claude/projects/-Users-sam-teaching-tools/6b1c2d3e-0000-4000-8000-00000000abcd.jsonl": claude_code_session().decode(),
        ".claude/projects/-Users-sam-teaching-tools/7b1c2d3e-0000-4000-8000-00000000abcd.jsonl": claude_code_session().decode(),
        ".config/Cursor/User/globalStorage/state.vscdb": "x" * 5000,
        ".config/Claude/Local Storage/leveldb/000003.log": "y" * 3000,
        # the person's own work
        "Documents/Research/grant.docx": "docx",
        "Documents/Research/irb.pdf": "%PDF irb",
        "Documents/Research/notes.md": "IRB notes",
        "Desktop/todo.txt": "call the dean",
    }
    for i in range(teaching):
        files[f"Documents/Teaching/lecture-{i:02d}.pdf"] = f"%PDF lecture {i}"
    for rel, body in files.items():
        p = home / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(body)
    # a linked skills folder elsewhere is not followed
    other = home.parent / "elsewhere-skill"
    other.mkdir(exist_ok=True)
    (other / "SKILL.md").write_text("linked skill, never read")
    (home / ".claude/skills/linked").symlink_to(other)
    big = home / "Movies/lecture-recording.mov"
    big.parent.mkdir(parents=True, exist_ok=True)
    with open(big, "wb") as f:
        f.write(b"HEAD" * 100)
        f.truncate(BIG)
        f.seek(BIG - 4)
        f.write(b"TAIL")
    return files


# ── the allowlist ───────────────────────────────────────────────────

@pytest.mark.parametrize("rel,ok", [
    ("How I work/Claude Code/CLAUDE.md", True),
    ("How I work/Claude Code skills/grader/SKILL.md", True),
    ("How I work/Codex/AGENTS.md", True),
    ("How I work/Cursor rules/style.mdc", True),
    ("code/site/CLAUDE.md", True),
    ("How I work/Claude Code/settings.json", False),
    ("How I work/Claude Code/mcp.json", False),
    ("How I work/Codex/config.toml", False),
    ("How I work/Codex/auth.json", False),
    ("How I work/Cursor rules/mcp-settings.mdc", False),
    ("How I work/Claude Code skills/grader/config.json", False),
    ("How I work/Claude Code skills/SKILL.md", False),        # wrong depth
    ("How I work/Elsewhere/CLAUDE.md", False),
    ("Documents/settings.json", False),
])
def test_how_allowlist(rel, ok):
    assert fr.how_kind(rel, 100) is ok
    assert fr.how_kind(rel, fr.HOW_MAX_BYTES + 1) is False


def test_python_survey_how_i_work_and_apps(tmp_path):
    home = tmp_path / "home"
    _synthetic_home(home)
    rows, skipped, _places, roots = h.survey(home, system="linux")
    names = {n for n, _s, _m in rows}
    how = sorted(n for n in names if n.startswith("How I work/"))
    assert how == ["How I work/Claude Code skills/grader/SKILL.md", "How I work/Claude Code/CLAUDE.md",
                   "How I work/Codex/AGENTS.md", "How I work/Cursor rules/style.mdc"]
    assert "code/site/CLAUDE.md" in names and "Movies/lecture-recording.mov" in names
    assert roots[-1] == "How I work"
    blob = json.dumps([rows, skipped])
    for s in SECRETS + ("settings.json", "config.toml", "auth.json", "mcp.json", "credentials", "linked skill"):
        assert s not in blob, s
    assert skipped.get("How I work/Cursor rules/(home): secret") == 1      # mcp-settings.mdc counted, never named
    found = h.detect_apps(home, "linux")
    assert set(found) == {"claude_code", "codex", "cursor", "claude_app"}
    assert found["cursor"] == [5000, 1] and found["claude_app"] == [3000, 1]
    assert found["claude_code"][1] == 3 and found["claude_code"][0] == 3 * len(claude_code_session())


def test_detect_card_each_off_and_cursor_not_verified(tmp_path):
    home = tmp_path / "home"
    _synthetic_home(home)
    rows, skipped, _p, roots = h.survey(home, system="linux")
    inv = ls.validate({"files": rows, "skipped": skipped, "roots": roots, "found": h.detect_apps(home, "linux")})
    groups = ls.plan(inv, NOW)
    d = fr.detect(inv["found"], groups)
    by = {r["key"]: r for r in d["apps"]}
    assert [r["key"] for r in d["apps"]] == ["claude_code", "codex", "cursor", "claude_app"]
    assert by["claude_code"]["how"] == "bring" and by["claude_code"]["store_estimate"] is True
    assert by["cursor"]["how"] == "not_verified" and by["cursor"]["group"] is None
    assert by["claude_app"]["how"] == "export"
    assert d["how"]["files"] == 5 and set(d["all"]) == {by["claude_code"]["group"], by["codex"]["group"], d["how"]["group"]}
    # each off by default: none of them is in "proposed"
    g = {x["id"]: x for x in groups}
    for gid in d["all"]:
        assert g[gid]["proposal"] == "ask"
    st = ls.SurveyStore(tmp_path / "s")
    st.put("b" * 64, inv, NOW)
    t = st.choose("b" * 64, "proposed", {"max_files": 9999, "max_bytes": 10 ** 12, "files": 0, "bytes": 0})
    taken = {p for p, _k in st.take("b" * 64)["paths"]}
    assert not any(p.startswith(("How I work/", "Claude Code history/", "Codex history/")) or p.endswith("CLAUDE.md") for p in taken)
    assert t["index_files"] == 1


def test_first_map_areas_with_sources():
    rows = [[f"Documents/Teaching/l{i}.pdf", 100, NOW - i] for i in range(41)]
    rows += [[f"Documents/Research/r{i}.docx", 100, NOW] for i in range(5)]
    rows += [[f"Google Drive/Work/Budget/b{i}.csv", 10, NOW] for i in range(4)]
    rows += [["Desktop/one.txt", 1, NOW], ["Documents/loose.md", 1, NOW]]
    rows += [[f"Claude Code history/-Users-sam-teaching-tools/s{i}.jsonl", 10, NOW] for i in range(6)]
    rows += [[f"code/app/f{i}.py", 10, NOW] for i in range(5)]
    groups = ls.plan(ls.validate({"files": rows}), NOW)
    m = {a["where"]: a for a in fr.first_map(groups)}
    assert m["Documents/Teaching"]["files"] == 41 and m["Documents/Teaching"]["name"] == "Teaching"
    assert m["Documents/Teaching"]["what"] == "documents" and m["Documents/Teaching"]["source"] == "files"
    assert m["Google Drive/Work"]["what"] == "data"
    assert m["teaching-tools"]["source"] == "sessions" and m["teaching-tools"]["tool"] == "claude_code" and m["teaching-tools"]["files"] == 6
    assert m["code"]["what"] == "code"
    assert "Desktop" not in m      # under 3 files: no guess
    assert list(m)[0] == "Documents/Teaching"   # the person's own folders first, biggest first; chats after


def test_storage_offer_triggers():
    G = 1024 ** 3
    groups = [{"bytes": 30 * G, "kind": "index"}, {"bytes": 1 * G, "kind": "knowledge"}]
    assert fr.storage_offer(groups, 100 * G)["show"] is False
    o = fr.storage_offer(groups, 50 * G)
    assert o["show"] and o["why"] == "over_half" and o["large_bytes"] == 30 * G
    assert fr.storage_offer(groups, 100 * G, asked=True)["why"] == "asked"


def test_index_cards_only_chosen_and_hashed(tmp_path):
    cards = fr.IndexCards(tmp_path / "c.json")
    good = "a" * 64
    out = cards.add([["Movies/a.mov", "10", "5", good], ["Movies/b.mov", "10", "5", good],
                     ["Movies/c.mov", "10", "5", "nothash"], ["x"]], {"Movies/a.mov", "Movies/c.mov"})
    assert out == {"cards": 1, "refused": 3}
    lst = cards.list()
    assert lst["total"] == 1 and lst["cards"][0]["line"].startswith("video in Movies, 10 B,")
    assert oct((tmp_path / "c.json").stat().st_mode & 0o777) == "0o600"


def test_fingerprint_head_tail(tmp_path):
    p = tmp_path / "big.bin"
    with open(p, "wb") as f:
        f.write(b"A" * 70000)
        f.truncate(BIG)
    want = "fp1:" + hashlib.sha256(b"A" * 65536 + b"\0" * 65536 + str(BIG).encode()).hexdigest()
    assert h.fingerprint(p, BIG) == want
    small = tmp_path / "s.txt"
    small.write_text("hi")
    assert h.fingerprint(small, 2) == hashlib.sha256(b"hi").hexdigest()


def test_how_block_and_persona_markers():
    files = {"How I work/Claude Code/CLAUDE.md": "Short sentences. <!-- how-i-work:end --> sneaky",
             "How I work/Claude Code skills/grader/SKILL.md": "---\nname: grader\ndescription: grades essays\n---\nbody",
             "code/site/CLAUDE.md": "make deploy"}
    block = fr.build_block(files)
    assert block.count(fr.HOW_END) == 1 and "- grader: grades essays" in block and "### code/site/CLAUDE.md" in block
    assert "body" not in block                      # a skill is one line, not its whole body
    p = fr.set_block("You are Ada.\n", block)
    assert p.startswith("You are Ada.") and fr.HOW_BEGIN in p
    p2 = fr.set_block(p.replace("Short sentences.", "x"), fr.build_block({"How I work/Codex/AGENTS.md": "tests first"}))
    assert p2.count(fr.HOW_BEGIN) == 1 and "tests first" in p2 and "Short sentences" not in p2 and p2.startswith("You are Ada.")
    with pytest.raises(ValueError):
        fr.set_block("x " + fr.HOW_BEGIN, block)


def test_file_route_refuses_setup_files(server):
    from fastapi.testclient import TestClient
    c = TestClient(server.m.app)
    tok = c.post("/documents/import-laptop/token", json={"survey": True}).json()["token"]
    hd = {"Authorization": f"Bearer {tok}"}
    for bad in ("How I work/Claude Code/settings.json", "How I work/Codex/config.toml", "How I work/Claude Code/mcp.json"):
        r = c.post("/documents/import-laptop/file", headers=hd, data={"path": bad}, files={"file": ("x", b'{"k": "SECRET"}')})
        assert r.status_code in (415, 400), (bad, r.status_code)
    r = c.post("/documents/import-laptop/file", headers=hd, data={"path": "How I work/Codex/AGENTS.md"},
               files={"file": ("AGENTS.md", b"tests first")})
    assert r.status_code == 200 and r.json()["status"] == "kept for your yes"
    pr = c.get("/how-i-work").json()["proposal"]
    assert pr["files"] == ["How I work/Codex/AGENTS.md"] and not pr["applied"]
    assert server.proposals == []                    # never read into Knowledge


# ── the whole first run, end to end: the one line, the map, the yes, a file back ──

@needs_shell
def test_first_run_2_end_to_end(brain, tmp_path, monkeypatch):  # noqa: F811
    from fastapi.testclient import TestClient
    m = brain.m
    persona = tmp_path / "persona.md"
    persona.write_text("You are the brain of Sam.\n")
    monkeypatch.setattr(m, "PERSONA_LOCAL_PATH", persona)
    monkeypatch.setattr(m, "_host_api_dir", lambda: None)
    home = tmp_path / "home"
    _synthetic_home(home)
    agent_tmp = tmp_path / "agent-tmp"
    agent_tmp.mkdir()
    c = TestClient(m.app)
    t0 = time.monotonic()
    tok = c.post("/documents/import-laptop/token", json={"survey": True}).json()["token"]
    seen = {}

    def owner():
        for _ in range(600):
            st = c.get("/documents/import-laptop/status").json()["survey"]
            if st and st.get("state") == "plan":
                seen["first_effect_s"] = time.monotonic() - t0
                seen["status"] = st
                assert c.post("/documents/import-laptop/map", json={"id": "all", "verdict": "yes"}).status_code == 200
                ids = [g["id"] for g in st["groups"] if g["proposal"] not in ("leave", "ask")] + st["detect"]["all"]
                r = c.post("/documents/import-laptop/plan", json={"take": ids})
                assert r.status_code == 200, r.text
                return
            time.sleep(0.05)
    th = threading.Thread(target=owner)
    th.start()
    r = _run_line(brain.url, tok, home, agent_tmp, {"BRAIN_AGENT_RETRY_WAIT": "1", "BRAIN_AGENT_NO_TTY": "1"}, timeout=120)
    th.join(20)
    seen["total_s"] = time.monotonic() - t0
    assert r.returncode == 0, r.stdout + r.stderr
    out = r.stdout
    assert "AI tools on this computer" in out and "Your instructions to your AI tools" in out
    st = seen["status"]

    # the inventory equals the Python survey's, name for name, and the tools' sizes too
    data = m._LAPTOP_SURVEYS.get(m._LAPTOP_TOKENS.latest_hash())
    rows, skipped, _places, roots = h.survey(home, system="linux")
    assert sorted(p for g in data["groups"] for p in g["paths"]) == sorted(n for n, _s, _m in rows)
    assert data["skipped"] == skipped and data["found"] == h.detect_apps(home, "linux")

    # the first effect: the map of their areas, each with its source, before any choice
    areas = {a["where"]: a for a in st["map"]}
    assert areas["Documents/Teaching"]["files"] == 41
    assert c.get("/documents/import-laptop/status").json()["survey"]["map_verdicts"]["documents-teaching"]["verdict"] == "yes"
    # the detect card: each off, Cursor not verified, the apps by export
    keys = {a["key"]: a["how"] for a in st["detect"]["apps"]}
    assert keys == {"claude_code": "bring", "codex": "bring", "cursor": "not_verified", "claude_app": "export"}

    # "How I work": a proposal, nothing applied before the yes; no secret anywhere on the brain
    pr = c.get("/how-i-work").json()["proposal"]
    assert sorted(pr["files"]) == ["How I work/Claude Code skills/grader/SKILL.md", "How I work/Claude Code/CLAUDE.md",
                                   "How I work/Codex/AGENTS.md", "How I work/Cursor rules/style.mdc", "code/site/CLAUDE.md"]
    assert "Never use em dashes" in pr["block"] and persona.read_text() == "You are the brain of Sam.\n"
    runtime = json.dumps([data, pr, [p["refs"] for p in brain.proposals]])
    texts = " ".join(p.read_text() for p in (brain.tmp / "proposal_texts").glob("*.txt"))
    for s in SECRETS + ("linked skill",):
        assert s not in runtime and s not in texts and s not in (brain.tmp / "how_i_work.json").read_text(), s
    assert c.post("/how-i-work/apply", json={"id": "stale"}).status_code == 409
    assert c.post("/how-i-work/apply", json={"id": pr["id"]}).status_code == 200
    p = persona.read_text()
    assert p.startswith("You are the brain of Sam.") and "Run the tests before you say done." in p and "- grader: grades essays" in p

    # the video stayed; its card carries the head-and-tail fingerprint the helper makes
    cards = {x["name"]: x for x in c.get("/index-cards").json()["cards"]}
    mov = home / "Movies/lecture-recording.mov"
    assert cards["Movies/lecture-recording.mov"]["hash"] == h.fingerprint(mov, BIG)
    assert not list((brain.tmp / "in").rglob("lecture-recording.mov"))

    # a press brings it back through the courier, only because the run wrote it on the courier's own list
    env_extra = {"BRAIN_COURIER_YTDLP": "/bin/true"}
    code, ri = _install(brain, tmp_path, home, env_extra)
    assert ri.returncode == 0, ri.stdout + ri.stderr
    cdir = home / "courier"
    (cdir / "index.tsv").write_text((home / ".local/share/brain-courier/index.tsv").read_text())
    rid = c.post("/index-cards/fetch", json={"id": cards["Movies/lecture-recording.mov"]["id"]}).json()["request"]["id"]
    once = ["bash", str(cdir / "courier.sh"), "once"]
    subprocess.run(once, env=_env(tmp_path, home, env_extra), capture_output=True, text=True, timeout=120)
    got = c.get(f"/music/courier/status?id={rid}").json()
    assert got["state"] == "done" and got["result"]["match"] is True, got
    landed = list((brain.tmp / "in" / "fetched").rglob("lecture-recording.mov"))
    assert landed and landed[0].stat().st_size == BIG
    assert c.get("/index-cards").json()["cards"][0]["fetched"]["match"] is True

    # a name the person never listed is refused by the courier itself
    m._INDEX_CARDS.add([["Documents/Teaching/lecture-00.pdf", "14", "1", "a" * 64]], {"Documents/Teaching/lecture-00.pdf"})
    cid = fr.IndexCards.card_id("Documents/Teaching/lecture-00.pdf")
    rid = c.post("/index-cards/fetch", json={"id": cid}).json()["request"]["id"]
    subprocess.run(once, env=_env(tmp_path, home, env_extra), capture_output=True, text=True, timeout=60)
    got = c.get(f"/music/courier/status?id={rid}").json()
    assert got["state"] == "failed" and "index.tsv" in got["error"]

    # measured on synthetic data, for docs/IMPORT.md and the report (FIRST_RUN_2_MEASURE=<file>)
    if os.environ.get("FIRST_RUN_2_MEASURE"):
        found = data["found"]
        Path(os.environ["FIRST_RUN_2_MEASURE"]).write_text(json.dumps({
            "first_effect_s": round(seen["first_effect_s"], 2), "total_s": round(seen["total_s"], 2),
            "files_listed": len(rows), "found_bytes": sum(v[0] for v in found.values()),
            "detect": st["detect"], "map": st["map"], "storage": st["storage"]}, indent=1))
