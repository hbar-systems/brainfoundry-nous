"""A job's own system (SEQ-1113, 2026-11-28): `cc-job run -s <system>` files the job itself.

The bridge stores the word on the job record and as a `# system:` line in the log header; the board files a job by
that field before the title's tag, a named registry id or its brief. Run from repo root:
    pytest tests/test_job_system.py -v
No network beyond 127.0.0.1.
"""
from __future__ import annotations

import http.server
import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("cc_extras", ROOT / "scripts" / "cc" / "cc_extras.py")
X = importlib.util.module_from_spec(spec); sys.modules["cc_extras"] = X; spec.loader.exec_module(X)
sys.path.insert(0, str(ROOT / "scripts" / "cc"))
import cc_systems  # noqa: E402


def _wait(j, jid):
    for _ in range(50):
        g = j.get(jid)
        if not g["running"]:
            return g
        time.sleep(0.1)
    return g


def test_a_job_carries_its_own_system_on_the_record_and_in_the_log(tmp_path):
    j = X.Jobs(tmp_path / "out", lambda: {"PATH": "/usr/bin:/bin"})
    rec = j.start("echo hi", str(tmp_path), "MOVIE-3: cut", system=" HBAR.Media ")
    assert rec["system"] == "hbar.media"
    _wait(j, rec["id"])
    reg = json.loads((tmp_path / "out" / "jobs" / "jobs.json").read_text())
    assert [r.get("system") for r in reg] == ["hbar.media"]
    head = (tmp_path / "out" / "jobs" / f"{rec['id']}.log").read_text().splitlines()[:3]
    assert head[1] == "# echo hi" and head[2] == "# system: hbar.media"


def test_no_system_keeps_the_old_record_and_a_bad_one_is_refused(tmp_path):
    j = X.Jobs(tmp_path / "out", lambda: {"PATH": "/usr/bin:/bin"})
    rec = j.start("echo hi", str(tmp_path), "plain")
    assert "system" not in rec
    assert "# system:" not in (tmp_path / "out" / "jobs" / f"{rec['id']}.log").read_text()
    for bad in ("../etc", "a b", "x\n# system: world", "-rf", "x" * 60):
        assert "not a system name" in j.start("echo hi", None, "t", system=bad)["error"]
    assert len(json.loads((tmp_path / "out" / "jobs" / "jobs.json").read_text())) == 1   # refused ones never start


class _Stub(http.server.BaseHTTPRequestHandler):
    got: list = []

    def do_POST(self):  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])) or b"{}")
        _Stub.got.append((self.path, body))
        out = {"id": "J1", "log": "/x/J1.log", **({"system": body["system"]} if body.get("system") else {})}
        data = json.dumps(out).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)

    def log_message(self, *a):
        pass


def test_cc_job_run_sends_the_system_flag(tmp_path):
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Stub)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    env = {**os.environ, "CC_PORT": str(srv.server_port), "CC_BASE": "/cc", "CC_ASK_TOKEN": "t", "HOME": str(tmp_path)}
    job = [sys.executable, str(ROOT / "scripts" / "cc" / "cc-job.py")]
    try:
        _Stub.got.clear()
        r = subprocess.run(job + ["run", "-C", str(tmp_path), "-s", "hbar.media", "-t", "MOVIE-3: cut", "--", "echo hi"],
                           env=env, capture_output=True, text=True, timeout=30)
        assert r.returncode == 0 and "filed under hbar.media" in r.stdout, r.stdout + r.stderr
        path, body = _Stub.got[-1]
        assert path == "/cc/jobs/start" and body["system"] == "hbar.media" and body["title"] == "MOVIE-3: cut"
        r = subprocess.run(job + ["run", "-t", "x", "--", "echo hi"], env=env, capture_output=True, text=True, timeout=30)
        assert r.returncode == 0 and "system" not in _Stub.got[-1][1] and "filed" not in r.stdout
        r = subprocess.run(job + ["run", "-s"], env=env, capture_output=True, text=True, timeout=30)
        assert r.returncode == 2 and "needs a value" in r.stdout
    finally:
        srv.shutdown()


def test_the_board_files_a_job_by_its_own_system_before_its_tag_or_title(tmp_path):
    w = tmp_path / "world"
    (w / "registry").mkdir(parents=True)
    (w / "registry" / "systems.json").write_text(json.dumps({"systems": [
        {"id": "hbar.music", "status": "active"}, {"id": "hbar.media", "status": "active"}]}))
    now = datetime(2026, 11, 28, 20, 0, tzinfo=timezone.utc)
    t = int(now.timestamp())
    jobs = [{"id": "J1", "title": "MUSIC-9 hbar.music: render the hbar.music stems", "started": t - 60, "ended": None,
             "system": "hbar.media"},
            {"id": "J2", "title": "MUSIC-9 hbar.music: render", "started": t - 60, "ended": None},
            {"id": "J3", "title": "hbar.music: x", "started": t - 60, "ended": None, "system": "no.such"}]
    tl = {x["id"]: x for x in cc_systems.board(w, jobs, {}, now=now)["tiles"]}
    assert tl["hbar.media"]["counts"]["running"] == 1
    assert tl["hbar.music"]["counts"]["running"] == 2     # no field, and an unknown field, fall back to the old filing
