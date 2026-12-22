"""The terminal pane keeps your place (TERM-PANE-1, 2026-12-22).

hbar, verbatim: "Inside my side stuff appears like this terminal, but I don't know what the copy so I have to close it but
then I lose where I am and I don't know how to get back to the terminal after I copy it. This is really bad has to be
good product user experience."

Pins, without a browser (tests/browser/test_term_pane.py presses the real page):
  - ui/lib/termdock.js under node: what goes into the shell (never a trailing newline, so never an Enter; a "$ " prompt
    dropped), which code blocks and inline code get "run in terminal", the kept state, the lower half's share, the place.
  - ui/pages/cc.js wiring: /terminal never opens as a side pane, "hide" keeps the dock mounted (off screen at its size),
    the bar comes back with one press, "close the window" sits behind "...", the code block carries run + copy.

Run from repo root:
    pytest tests/test_term_pane.py -v
"""
from __future__ import annotations

import json
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
UI = ROOT / "ui"
CC = (UI / "pages" / "cc.js").read_text()


def _node(script: str):
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=30, cwd=str(UI / "lib"))
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


def _td(expr: str):
    return _node("const T = require('./termdock'); console.log(JSON.stringify(" + expr + "))")


def test_for_terminal_never_presses_enter():
    cases = ["sudo bash scripts/cc/install.sh\n", "git status\r\n\r\n", "$ ls -la\n$ df -h\n", "  \n\necho hi\n\n",
             "a\nb\n", "$ only one has a prompt\nsecond\n", "", None]
    out = _td(json.dumps(cases) + ".map(T.forTerminal)")
    assert out[0] == "sudo bash scripts/cc/install.sh"
    assert out[1] == "git status"
    assert out[2] == "ls -la\ndf -h"                 # every line had "$ ": the prompts go
    assert out[3] == "echo hi"
    assert out[4] == "a\nb"                          # the inner newline stays (bracketed paste: not run line by line)
    assert out[5] == "$ only one has a prompt\nsecond"   # not every line: left as written
    assert out[6] == "" and out[7] == ""
    for t in out:
        assert not t.endswith("\n") and "\r" not in t


def test_which_blocks_run():
    langs = ["", "bash", "sh", "shell", "console", "zsh", "language-bash", "json", "python", "yaml", "diff", "mermaid", "JSON", "tsv"]
    out = _td(json.dumps(langs) + ".map(T.blockRuns)")
    assert out == [True, True, True, True, True, True, True, False, False, False, False, False, False, False]


def test_which_inline_code_runs():
    texts = ["git status", "sudo bash /home/hands/world/ops/x.sh", "./install.sh", "cd ~/brain", "python3 scripts/jobs.py",
             "git", "ops/cards/systems.md", "README.md", "the court", "push the site", "a\nb", "x" * 500, "systemctl status caddy"]
    out = _td(json.dumps(texts) + ".map(T.inlineRuns)")
    assert out == [True, True, True, True, True, False, False, False, False, False, False, False, True]


def test_state_share_and_place():
    d = _td("{ k: [T.termKey(null), T.termKey('2'), T.termKey('sys-a')], s: ['open', 'hidden', 'closed', null, ''].map(T.readState),"
            " f: [0.5, 0.1, 0.95, 'x', 0, -1, 0.33].map(T.clampFrac),"
            " p: [[null, 1440], [null, 959], ['1', 1440], ['2', 390], [null, 390]].map(a => T.place(a[0], a[1])) }")
    assert d["k"] == ["cc.term.main", "cc.term.2", "cc.term.sys-a"]
    assert d["s"] == ["open", "hidden", None, None, None]
    assert d["f"] == [0.5, 0.2, 0.8, 0.5, 0.5, 0.5, 0.33]
    assert d["p"] == ["beside", "below", "below", "below", "below"]


def test_terminal_never_opens_as_the_side_pane():
    # every way to /terminal goes to the dock; the old toggle that set the pane (and closed it, losing the shell) is gone
    assert "setPane(p => (p && p.route === '/terminal' ? null" not in CC
    assert "if (isTermRoute(p.route)) { setTerm('open'); return }" in CC
    assert "const toggleTerminal = () => setTerm(t => (t === 'open' ? 'hidden' : 'open'))" in CC
    assert "if (p && isTermRoute(p.route)) setPane(null)" in CC


def test_hide_keeps_the_dock_mounted_and_the_bar_brings_it_back():
    # hidden: the same element, moved off screen at the size it had (no resize reaches the shell, the socket stays)
    assert "left: '-20000px'" in CC and "sizeRef.current.w + 'px'" in CC
    assert "{term && termWhere === 'below' && termDock}" in CC and "{term && termWhere === 'beside' && termDock}" in CC
    assert "{term === 'hidden' && <TermBar onShow={() => setTerm('open')} onClose={() => setTerm(null)} />}" in CC
    assert "terminal · running ▸" in CC
    # the real close is quiet, behind "...", and says the box keeps the shell
    assert CC.count(">close the window</a>") == 2
    assert "keeps running in its tmux session" in CC
    # the dock frames the door itself (one frame, window.term reachable), not /terminal's page in a frame
    assert '<iframe ref={frameRef} src="/claude/"' in CC


def test_code_blocks_carry_run_and_copy():
    assert "{runs && <TermRunRow text={text} />}" in CC and "<CopyLink text={text} style=" in CC
    assert "{inlineRuns(txt) && <RunInTerm text={txt} small" in CC
    assert "ccEmit('cc-term-type', text)" in CC
    assert "window.addEventListener('cc-term-type', onType)" in CC
    # paste, never a typed Enter: the text goes through window.term.paste and forTerminal cut the newline
    assert "t.paste(feed.text)" in CC and "\\r" not in CC[CC.index("function TermDock"):CC.index("function TermBar")]
    # copy out: a real press with the clipboard API, plus ttyd's own copy-on-select
    assert "navigator.clipboard.writeText(s)" in CC and "{narrow ? 'copy' : 'copy selection'}</button>" in CC
