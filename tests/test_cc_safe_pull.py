"""scripts/cc/safe-pull.sh refuses a non-fast-forward merge while files are staged
(SEQ-1128-be9784, 2026-12-04; WIPE-1 2026-11-24). Local repos only, no network.

Run from repo root:
    pytest tests/test_cc_safe_pull.py -v
"""
from __future__ import annotations

import pathlib
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "cc" / "safe-pull.sh"


def git(cwd, *a):
    return subprocess.run(["git", "-C", str(cwd), *a], check=True, capture_output=True, text=True).stdout


def _setup(tmp_path):
    origin = tmp_path / "origin.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    seed = tmp_path / "seed"
    subprocess.run(["git", "clone", "-q", str(origin), str(seed)], check=True)
    for r in (seed,):
        git(r, "config", "user.email", "t@t"); git(r, "config", "user.name", "t")
    (seed / "a.txt").write_text("a\n"); git(seed, "add", "a.txt"); git(seed, "commit", "-qm", "a")
    git(seed, "push", "-q", "origin", "HEAD:main")
    work = tmp_path / "work"
    subprocess.run(["git", "clone", "-q", str(origin), str(work)], check=True)
    git(work, "config", "user.email", "t@t"); git(work, "config", "user.name", "t")
    (seed / "b.txt").write_text("b\n"); git(seed, "add", "b.txt"); git(seed, "commit", "-qm", "b")
    git(seed, "push", "-q", "origin", "HEAD:main")                      # work is now behind 1
    (work / "c.txt").write_text("c\n"); git(work, "add", "c.txt"); git(work, "commit", "-qm", "c")  # and ahead 1
    return work


def _run(work, home):
    return subprocess.run(["bash", str(SCRIPT), str(work)], capture_output=True, text=True,
                          env={"HOME": str(home), "PATH": "/usr/bin:/bin"})


def test_refuses_merge_with_staged_files(tmp_path):
    work = _setup(tmp_path)
    (work / "d.txt").write_text("d\n"); git(work, "add", "d.txt")
    head = git(work, "rev-parse", "HEAD")
    r = _run(work, tmp_path)
    assert r.returncode == 1, r.stdout + r.stderr
    assert "staged" in r.stdout
    assert git(work, "rev-parse", "HEAD") == head                       # no merge made
    assert git(work, "diff", "--cached", "--name-only").strip() == "d.txt"   # the staged file is untouched


def test_merges_when_nothing_staged(tmp_path):
    work = _setup(tmp_path)
    r = _run(work, tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "merged 1" in r.stdout
    assert (work / "b.txt").exists()
