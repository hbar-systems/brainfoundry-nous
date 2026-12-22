"""The first Workshop kit, sociology-kit (SOCIO-KIT-1, created 2026-12-10): the pack and its two new shipped apps
(science-kit, recall) are valid; the stripped science app carries no owner name, site, publication flow, key or box
path (grep over every shipped file of both apps); publishing is off by default and the tilt slot ships empty; the
pack installs by copy into a scratch brain-apps dir through the real install path and every app uninstalls clean."""
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from api import apps

ROOT = Path(__file__).resolve().parents[1]
SHIPPED = ROOT / "brain-apps/shipped"
PACK = ROOT / "brain-apps/packs/sociology-kit.json"
KIT_APPS = ("science-kit", "recall")

FORBIDDEN = [
    (re.compile(r"hbar", re.I), "owner name or brand"),
    (re.compile("ℏ|&#8463;|%E2%84%8F", re.I), "owner mark"),
    (re.compile(r"harvest", re.I), "site harvest flow"),
    (re.compile(r"artifact[- ]candidate", re.I), "site publication flow"),
    (re.compile(r"/home/|/mnt/|/srv/|/root/"), "box path"),
    (re.compile(r"hello@|@gmail", re.I), "owner mail"),
    (re.compile(r"elena|chernyak", re.I), "member material"),
    (re.compile(r"sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|BEGIN [A-Z ]*PRIVATE KEY"), "key-shaped string"),
    (re.compile(r"100\.97\.177\.63|100\.116\.116\.51"), "owner box address"),
]
# brain-app/v1 requires a forge URL in `repo`; it names the AGPL template these apps ship in (copied, never cloned).
ALLOW = {"repo: https://github.com/hbar-systems/brainfoundry-nous"}


def test_pack_valid_and_points_at_shipped_apps_and_template_scripts():
    jsonschema = pytest.importorskip("jsonschema")
    d = json.loads(PACK.read_text())
    jsonschema.validate(d, json.loads((ROOT / "api/schemas/brain-pack.schema.json").read_text()))
    assert d["name"] == "sociology-kit" and d["requires"] == ["base"]
    assert [a["shipped"] for a in d["apps"]] == ["science-kit", "recall", "learn"]
    for a in d["apps"]:
        assert (SHIPPED / a["shipped"] / "brain-app.yaml").is_file()
    assert [s["id"] for s in d["host"]["steps"]] == ["sociology", "statistics", "tilt"]
    assert [s["run"].split()[2] for s in d["host"]["steps"][:2]] == ["sociology", "statistics"]
    for s in d["host"]["steps"]:
        assert (ROOT / s["run"].split()[0]).is_file()


@pytest.mark.parametrize("name", KIT_APPS)
def test_kit_app_manifest_valid(name):
    jsonschema = pytest.importorskip("jsonschema")
    yaml = pytest.importorskip("yaml")
    m = yaml.safe_load((SHIPPED / name / "brain-app.yaml").read_text())
    jsonschema.validate(m, json.loads((ROOT / "api/schemas/brain-app.schema.json").read_text()))
    assert m["id"] == name and m["license"] == "AGPL-3.0"
    assert "GNU AFFERO GENERAL PUBLIC LICENSE" in (SHIPPED / name / "LICENSE").read_text()


def test_kit_apps_carry_nothing_of_the_owner():
    hits, files = [], 0
    for name in KIT_APPS:
        for f in sorted((SHIPPED / name).rglob("*")):
            if not f.is_file() or f.name == "LICENSE":
                continue
            files += 1
            for i, ln in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
                if ln.strip() in ALLOW:
                    continue
                hits += [f"{f.relative_to(SHIPPED)}:{i} {why}" for rx, why in FORBIDDEN if rx.search(ln)]
    assert files >= 10 and not hits, hits


def test_the_strip_check_catches_the_unstripped_original(tmp_path):
    # The same patterns over lines of the original app's publish flow and header must hit.
    original = ['<p class="hint">Brain-app · part of hbar.science.</p>',
                'kind: "artifact-candidate",',
                "the box harvest turns it into a draft folder"]
    assert all(any(rx.search(ln) for rx, _ in FORBIDDEN) for ln in original)


def test_publishing_off_by_default_and_tilt_empty():
    html = (SHIPPED / "science-kit/index.html").read_text()
    assert 'return { publish: false, destination: "" };' in html
    assert "if (settings.publish) row.appendChild(pubBtn);" in html
    assert 'Bridge.call("files.save"' in html and "artifact" not in html
    tilt = json.loads((SHIPPED / "science-kit/tilt.json").read_text())
    assert (tilt["field"], tilt["links"], tilt["corpus_folder"]) == ("", [], "")
    tpl = json.loads((SHIPPED / "science-kit/templates.json").read_text())
    assert tpl["field"] == "sociology" and {t["kind"] for t in tpl["templates"]} >= {"survey", "field", "comparative"}
    for t in tpl["templates"]:
        assert set(t["fields"]) == {"hypothesis", "prediction", "method", "result", "critique"}


def test_rubric_tests_green_under_node():
    if not shutil.which("node"):
        pytest.skip("node not installed")
    r = subprocess.run(["node", "test/rubric.test.js"], cwd=SHIPPED / "science-kit", capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and "not ok" not in r.stdout, r.stdout + r.stderr


class _Req:
    class app:  # hot-mount is wrapped in try/except in apps.py
        pass


def test_pack_installs_by_copy_into_a_scratch_brain_and_uninstalls_clean(tmp_path, monkeypatch):
    # A scratch brain-apps dir: the real shipped apps and this pack, and an empty base (the base shelf clones from
    # GitHub, which is not what this test is about).
    shutil.copytree(SHIPPED, tmp_path / "shipped")
    (tmp_path / "packs").mkdir()
    shutil.copy(PACK, tmp_path / "packs/sociology-kit.json")
    (tmp_path / "packs/base.json").write_text(json.dumps({"dialect": "brain-apps-pack/v1", "name": "base",
                                                          "version": "0.0.1", "description": "empty", "apps": []}))
    for k, v in {"BRAIN_APPS_DIR": tmp_path, "INSTALLED_JSON": tmp_path / "installed.json",
                 "DEFAULTS_JSON": tmp_path / "defaults.json", "PACKS_DIR": tmp_path / "packs",
                 "SHIPPED_DIR": tmp_path / "shipped"}.items():
        monkeypatch.setattr(apps, k, v)
    monkeypatch.setattr(apps, "_chown_to_host_owner", lambda p: None)
    res = apps.install_pack("sociology-kit", _Req())
    assert res["packs"]["sociology-kit"]["installed"] == ["science-kit", "recall", "learn"], res
    state = apps._load_installed()
    by = {a["id"]: a for a in state["apps"]}
    assert set(by) == {"science-kit", "recall", "learn"}
    assert by["science-kit"]["tab"]["route"] == "/science-kit" and by["recall"]["tab"]["route"] == "/recall"
    for i in by:
        assert (tmp_path / i / "index.html").is_file()
    assert (tmp_path / "science-kit/templates.json").is_file() and (tmp_path / "recall/recall.js").is_file()
    # idempotent
    again = apps.install_pack("sociology-kit", _Req())
    assert again["packs"]["sociology-kit"]["installed"] == []
    for i in ("science-kit", "recall", "learn"):
        assert apps.uninstall_app(i, _Req())["uninstalled"] is True
        assert not (tmp_path / i).exists()
    assert apps._load_installed()["apps"] == []
    # the shipped sources are untouched by install and uninstall
    assert (tmp_path / "shipped/science-kit/index.html").read_bytes() == (SHIPPED / "science-kit/index.html").read_bytes()


def test_member_pack_plan_names_both_subjects_and_the_pack_door():
    r = subprocess.run(["bash", "scripts/member-pack.sh", "scratch-kit", "sociology-kit", "--plan"], cwd=ROOT,
                       capture_output=True, text=True, timeout=60, env=dict(os.environ))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "scripts/learn-subject.sh scratch-kit sociology --dry-run" in r.stdout
    assert "scripts/learn-subject.sh scratch-kit statistics --dry-run" in r.stdout
    assert "scripts/kit-tilt.sh scratch-kit --dry-run" in r.stdout
    assert "POST /apps/packs/sociology-kit/install" in r.stdout


def test_kit_tilt_writes_the_empty_slot_once_and_never_over_theirs(tmp_path):
    env = dict(os.environ, KIT_HANDS_HOME=str(tmp_path))
    run = lambda *a: subprocess.run(["bash", "scripts/kit-tilt.sh", *a], cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)
    f = tmp_path / "out/kit/tilt.json"
    assert "would write" in run("scratch-kit", "--dry-run").stdout and not f.exists()
    assert run("scratch-kit", "--apply").returncode == 0
    assert json.loads(f.read_text()) == {"field": "", "links": [], "corpus_folder": ""}
    f.write_text('{"field": "theirs"}')
    assert "kept" in run("scratch-kit", "--apply").stdout and json.loads(f.read_text()) == {"field": "theirs"}
    assert run("Bad;name", "--apply").returncode == 2
