"""tests/test_cc_column_opening.py: ui/lib/opening.js (COLUMN-1, 2026-12-02), run in node; no build needed."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def run(js: str) -> str:
    node = shutil.which("node")
    if not node:
        pytest.skip("no node")
    src = re.sub(r"^export ", "", (ROOT / "ui/lib/opening.js").read_text(), flags=re.M)
    r = subprocess.run([node, "-e", src + "\n;(async () => {" + js + "})()"], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def test_a_read_that_never_answers_ends_with_a_plain_reason():
    out = run("globalThis.fetch = (u, o) => new Promise((_, no) => o.signal.addEventListener('abort', () => no(new Error('x'))));"
              "try { await readJson('/a', 1000) } catch (e) { console.log(e.message) }")
    assert out == "no answer in 1 s"


def test_a_refusal_keeps_its_status_and_a_dead_line_is_said():
    assert run("globalThis.fetch = async () => ({ ok: false, status: 502 });"
               "try { await readJson('/a') } catch (e) { console.log(e.message, e.status) }") == "the brain answered 502 502"
    assert run("globalThis.fetch = async () => { throw new TypeError('Failed to fetch') };"
               "try { await readJson('/a') } catch (e) { console.log(e.message) }") == "the brain could not be reached"


def test_retry_grows_to_thirty_seconds():
    assert run("console.log([0,1,2,3,4,9].map(retryIn).join(' '))") == "3000 6000 12000 24000 30000 30000"


def test_the_record_goes_under_what_is_live_without_doubling():
    assert run("const r=[{who:'me',text:'a'},{who:'brain',text:'b'},{who:'me',text:'new'}];"
               "console.log(underLive(r,[{who:'me',text:'new'},{who:'brain',text:'',live:1}]).map(x=>x.text||'live').join(','))") == "a,b,new,live"


def test_the_pane_reads_its_thread_before_the_check():
    s = (ROOT / "ui/pages/cc.js").read_text()
    assert s.index("if (early) { showThread(pin); loadHistory(pin) }") < s.index("const firstHealth = () => sharedHealth()")
    assert "This thread could not be read" in s
