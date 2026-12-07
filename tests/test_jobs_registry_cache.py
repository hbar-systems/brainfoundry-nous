"""JOBS-CACHE-1 (2026-12-07): the jobs registry is parsed once per version of the file, not once per read.

With 1228 jobs one parse took 43 ms under the lock and every health, activity and jobs poll paid it; the bridge
fell a minute behind and the chat page said it was not answering. Run from repo root:
    pytest tests/test_jobs_registry_cache.py -v
"""
from __future__ import annotations

import importlib.util
import json
import os
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("cc_extras_cache", ROOT / "scripts" / "cc" / "cc_extras.py")
X = importlib.util.module_from_spec(spec); sys.modules["cc_extras_cache"] = X; spec.loader.exec_module(X)


def _jobs(tmp_path, n=3, age=10):
    j = X.Jobs(tmp_path, lambda: dict(os.environ))
    recs = [{"id": f"J{1000 + i}", "title": f"t{i}", "command": "true", "pid": None, "started": 1, "ended": 2, "rc": 0,
             "thread": "th"} for i in range(n)]
    j.reg.write_text(json.dumps(recs))
    old = time.time() - age
    os.utime(j.reg, (old, old))
    return j


def _count_parses(monkeypatch):
    calls = {"n": 0}
    real = X.json.loads

    def counting(*a, **k):
        calls["n"] += 1
        return real(*a, **k)
    monkeypatch.setattr(X.json, "loads", counting)
    return calls


def test_a_settled_registry_is_parsed_once_for_many_reads(tmp_path, monkeypatch):
    j = _jobs(tmp_path)
    calls = _count_parses(monkeypatch)
    for _ in range(20):
        assert [r["id"] for r in j._load()] == ["J1000", "J1001", "J1002"]
    assert calls["n"] == 1


def test_a_record_changed_by_one_reader_never_reaches_the_next(tmp_path):
    j = _jobs(tmp_path)
    a = j._load()
    a[0]["title"] = "changed and never saved"
    a.pop()
    b = j._load()
    assert b[0]["title"] == "t0" and len(b) == 3


def test_a_save_here_and_a_rewrite_by_another_process_are_both_seen(tmp_path):
    j = _jobs(tmp_path)
    items = j._load()
    items[0]["title"] = "saved"
    j._save(items)
    assert j._load()[0]["title"] == "saved"
    j._load()
    # the hands' own writer replaces the file (a new inode)
    tmp = j.reg.with_suffix(".tmp")
    tmp.write_text(json.dumps([{"id": "J2000", "title": "other", "ended": 2}]))
    os.replace(tmp, j.reg)
    assert [r["id"] for r in j._load()] == ["J2000"]


def test_a_file_just_written_is_not_kept(tmp_path, monkeypatch):
    j = _jobs(tmp_path, age=0)
    calls = _count_parses(monkeypatch)
    j._load(); j._load()
    assert calls["n"] == 2


def test_a_missing_or_broken_registry_reads_empty(tmp_path):
    j = _jobs(tmp_path)
    j._load()
    j.reg.write_text("{ not json")
    assert j._load() == []
    j.reg.unlink()
    assert j._load() == []
