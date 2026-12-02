"""The lectures pack and the learning packs (PARENTS-PACKS-1, created 2026-12-02): pack files valid and pointing at
template scripts and existing subjects, the Learn app's manifest and subject data valid, the two host scripts in a
fake home (defaults written once and never over the person's ticks; a subject added once, in order)."""
import json
import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "brain-apps/shipped/learn"
SUBJECTS = json.loads((APP / "subjects/index.json").read_text())["subjects"]


def sh(*args, env=None):
    e = dict(os.environ)
    e.update(env or {})
    return subprocess.run(["bash", *args], cwd=ROOT, env=e, capture_output=True, text=True, timeout=60)


def test_learn_and_lectures_packs_valid():
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads((ROOT / "api/schemas/brain-pack.schema.json").read_text())
    names = {p.stem for p in (ROOT / "brain-apps/packs").glob("*.json")}
    assert "lectures" in names and {"learn-" + s for s in SUBJECTS} <= names
    for n in ["lectures"] + ["learn-" + s for s in SUBJECTS]:
        d = json.loads((ROOT / f"brain-apps/packs/{n}.json").read_text())
        jsonschema.validate(d, schema)
        for s in d["host"]["steps"]:
            assert (ROOT / s["run"].split()[0]).is_file()
        if n.startswith("learn-"):
            assert d["apps"] == [{"id": "learn", "shipped": "learn"}]
            assert d["host"]["steps"][0]["run"].split()[2] == n[len("learn-"):]


def test_learn_app_manifest_valid():
    jsonschema = pytest.importorskip("jsonschema")
    yaml = pytest.importorskip("yaml")
    schema = json.loads((ROOT / "api/schemas/brain-app.schema.json").read_text())
    m = yaml.safe_load((APP / "brain-app.yaml").read_text())
    jsonschema.validate(m, schema)
    assert m["id"] == "learn" and set(m["permissions"]) == {"files.read", "network.outbound"}


def test_subjects_valid_and_complete():
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads((APP / "subjects/subject.schema.json").read_text())
    assert len(SUBJECTS) == 8
    ids = set()
    for s in SUBJECTS:
        d = json.loads((APP / f"subjects/{s}.json").read_text())
        jsonschema.validate(d, schema)
        assert d["id"] == s
        assert "proposal" in d["persona_proposal"]["status"]
        for it in d["practice"]["items"]:
            assert it["id"] not in ids
            ids.add(it["id"])
        urls = [b["url"] for b in d["shelf"]]
        assert len(urls) == len(set(urls))


def test_deck_features_defaults_once(tmp_path):
    env = {"DECK_HANDS_HOME": str(tmp_path)}
    r = sh("scripts/deck-features.sh", "elena", "--dry-run", env=env)
    assert r.returncode == 0 and "would write" in r.stdout and not (tmp_path / ".config").exists()
    r = sh("scripts/deck-features.sh", "elena", "--apply", env=env)
    f = tmp_path / ".config/deck/features.json"
    assert r.returncode == 0 and all(json.loads(f.read_text())["features"].values())
    f.write_text('{"features": {"cards": false}}')
    r = sh("scripts/deck-features.sh", "elena", "--apply", env=env)
    assert "kept" in r.stdout and json.loads(f.read_text()) == {"features": {"cards": False}}
    assert sh("scripts/deck-features.sh", "Elena;x", "--apply", env=env).returncode == 2


def test_learn_subject_adds_once_in_order(tmp_path):
    env = {"LEARN_HANDS_HOME": str(tmp_path)}
    f = tmp_path / "out/learn/subjects.json"
    assert "would add" in sh("scripts/learn-subject.sh", "alexander", "history", "--dry-run", env=env).stdout
    assert not f.exists()
    for s in ("history", "religion", "history"):
        r = sh("scripts/learn-subject.sh", "alexander", s, "--apply", env=env)
        assert r.returncode == 0, r.stdout + r.stderr
    assert json.loads(f.read_text())["subjects"] == ["history", "religion"]
    assert sh("scripts/learn-subject.sh", "alexander", "astrology", "--apply", env=env).returncode == 2


def test_member_pack_plan_for_a_learn_pack():
    r = sh("scripts/member-pack.sh", "alexander", "learn-music-theory", "--plan")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "scripts/learn-subject.sh alexander music-theory --dry-run" in r.stdout
    assert "POST /apps/packs/learn-music-theory/install" in r.stdout
