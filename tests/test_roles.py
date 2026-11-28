"""Tests for roles (2026-10-27): brain-apps/roles.json, the /apps/roles routes,
the role in the first-use state, and the picker glue (ui/lib/roles.js) under node.

Cloning is monkeypatched away (as in test_packs.py); the shipped roles.json and
packs are copied into a temp brain-apps dir so the real files are what is tested.

Created 2026-10-27.
"""
import json
import pathlib
import shutil
import subprocess
import sys

import pytest
from fastapi import HTTPException

from api import apps
from api.onboarding import first_use as fu

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "cc"))
import cc_layout as L  # noqa: E402


@pytest.fixture(autouse=True)
def _tmp_apps(tmp_path, monkeypatch):
    shutil.copytree(ROOT / "brain-apps" / "packs", tmp_path / "packs")
    shutil.copy(ROOT / "brain-apps" / "roles.json", tmp_path / "roles.json")
    monkeypatch.setattr(apps, "BRAIN_APPS_DIR", tmp_path)
    monkeypatch.setattr(apps, "INSTALLED_JSON", tmp_path / "installed.json")
    monkeypatch.setattr(apps, "DEFAULTS_JSON", tmp_path / "defaults.json")
    monkeypatch.setattr(apps, "PACKS_DIR", tmp_path / "packs")
    monkeypatch.setattr(apps, "ROLES_JSON", tmp_path / "roles.json")
    monkeypatch.delenv(apps.PACKS_ENV, raising=False)

    def fake(repo_url, ref, installed_ids, installed_routes, **kw):   # sha= since the 2026-11-13 pinned-sha audit
        tail = (repo_url or "").rsplit("/", 1)[-1]
        aid = kw.get("shipped") or {"hbar-mirror-app": "mirror", "hbar.ink": "hbar-ink",   # a shipped app (week, base pack since 2026-11-10) has no repo
                                    "hbar-science-experiment": "science-experiment", "hbar-poker-journal": "poker-journal",
                                    "hbar-university-quantum-room": "quantum-room"}.get(tail, tail.replace("brain-app-", ""))
        if aid in installed_ids:
            return None
        return {"id": aid, "name": aid, "version": "0.1.0", "description": "d", "license": "AGPL-3.0",
                "repo": repo_url, "commit_sha": "deadbeef", "installed_at": "t", "enabled": True,
                "tab": {"label": aid, "route": f"/{aid}"}, "entries": {}, "permissions": [],
                "requires_layers": [], "requires_endpoints": [], "compute": None, "token_hash": "h",
                "preinstalled": True}
    monkeypatch.setattr(apps, "_install_default", fake)


def _ids():
    return [a["id"] for a in apps._load_installed().get("apps", [])]


# ---- the shipped file ----

def test_shipped_roles_validate_and_fit_the_rules():
    roles = apps.load_roles()
    assert 4 <= len(roles) <= 6
    for r in roles:
        assert 1 <= r["first_task"]["minutes"] <= 15
        assert r["first_task"]["holds"]
        for p in r["packs"]:
            apps.load_pack(p)                      # every named pack exists and validates


def test_role_layout_answers_are_interview_answers():
    """A role's layout must pass the bridge's own answer check, and only carry structural ids."""
    for r in apps.load_roles():
        assert set(r["layout"]) <= {"first", "panes", "side", "width", "never"}
        L.validate_answers(r["layout"])           # raises on an unknown id or option
        L.from_answers(r["layout"])


def test_schema_enums_match_the_interview():
    schema = json.loads(apps.ROLES_SCHEMA_PATH.read_text())
    props = schema["properties"]["roles"]["items"]["properties"]["layout"]["properties"]
    qs = {q["id"]: [o[0] for o in q["options"]] for q in L.QUESTIONS}
    for k, spec in props.items():
        want = spec["items"]["enum"] if "items" in spec else spec["enum"]
        assert want == qs[k], k


def test_available_and_locked_roles():
    view = {r["name"]: r for r in apps.list_roles()["roles"]}
    for name in ("organizer", "scientist", "writer", "mirror", "learner"):
        assert view[name]["available"], (name, view[name]["reason"])
        assert view[name]["home"] in view[name]["apps"]
    assert view["producer"]["available"] is False
    assert view["producer"]["reason"].startswith("take:")
    assert "science-experiment" in view["scientist"]["to_install"] and "daybook" in view["scientist"]["to_install"]
    assert apps.list_roles()["current"] is None


# ---- choosing and switching ----

def test_choose_installs_records_and_switch_keeps_everything():
    res = apps.choose_role("writer", None)
    assert res["home_route"] == "/apps/hbar-ink" and res["home_installed"]
    assert res["layout"]["first"] == "talk"
    assert "hbar-ink" in _ids() and "daybook" in _ids()         # base comes with it
    assert apps.current_role()["name"] == "writer"
    before = set(_ids())
    res2 = apps.choose_role("mirror", None)
    assert res2["home_route"] == "/apps/self-portrait"
    after = set(_ids())
    assert before <= after and {"self-portrait", "oracle"} <= after   # nothing removed
    st = apps._load_installed()
    assert st["role"]["name"] == "mirror" and st["role_history"][-1]["name"] == "writer"
    view = {r["name"]: r for r in apps.list_roles()["roles"]}
    assert view["mirror"]["current"] and not view["writer"]["current"]
    assert view["writer"]["to_install"] == []                          # switching back installs nothing
    apps.choose_role("mirror", None)                                   # same role again: no history row
    assert len(apps._load_installed()["role_history"]) == 1


def test_choose_refuses_locked_and_unknown():
    with pytest.raises(HTTPException) as e:
        apps.choose_role("producer", None)
    assert e.value.status_code == 409 and e.value.detail["error"] == "role_locked"
    with pytest.raises(HTTPException) as e:
        apps.choose_role("ghost", None)
    assert e.value.status_code == 404
    assert apps._load_installed().get("role") is None


def test_broken_roles_file_is_reported_not_raised(tmp_path):
    (tmp_path / "roles.json").write_text(json.dumps({"dialect": "brain-roles/v1", "roles": [{"name": "x"}]}))
    out = apps.list_roles()
    assert out["roles"] == [] and "invalid" in out["error"]
    with pytest.raises(HTTPException) as e:
        apps.choose_role("x", None)
    assert e.value.status_code == 503


def test_install_pack_route_unchanged():
    res = apps.install_pack("self", None)
    assert set(res["packs"]) == {"base", "self"} and "oracle" in _ids()


# ---- first use ----

APPS = [{"id": "daybook", "name": "Daybook", "enabled": True},
        {"id": "hbar-ink", "name": "hbar.ink", "enabled": True}]


def test_first_use_prefers_role_home_and_asks_for_a_role_once():
    s = fu.build_state(has_key=False, doc_count=0, chunk_count=0, session_count=0, installed=APPS,
                       roles_offered=True)
    assert s["pick_role"] is True and s["first_app"]["id"] == "daybook"
    s = fu.build_state(has_key=False, doc_count=0, chunk_count=0, session_count=0, installed=APPS,
                       role={"name": "writer", "home": "hbar-ink"}, roles_offered=True)
    assert s["pick_role"] is False and s["first_app"]["id"] == "hbar-ink"
    s = fu.build_state(has_key=True, doc_count=3, chunk_count=9, session_count=1, installed=APPS, roles_offered=True)
    assert s["pick_role"] is False                                    # not fresh: never pushed to the picker
    s = fu.build_state(has_key=False, doc_count=0, chunk_count=0, session_count=0, installed=APPS)
    assert s["pick_role"] is False                                    # no roles shipped


# ---- the picker glue under node ----

def _node_json(script: str):
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=30, cwd=str(ROOT / "ui" / "lib"))
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_js_merge_keeps_the_owners_look():
    out = _node_json("const r=require('./roles.js');console.log(JSON.stringify(r.mergeAnswers("
                     "{tone:'black',face:'mono',first:'talk',never:['hero']},{first:'panes',never:['board'],width:'full'})))")
    assert out == {"tone": "black", "face": "mono", "first": "panes", "never": ["board"], "width": "full"}
    out = _node_json("const r=require('./roles.js');console.log(JSON.stringify(r.mergeAnswers(null,{first:'talk',css:'x'})))")
    assert out == {"first": "talk"}                                   # only the role keys travel


def test_js_buttons_and_install_line():
    out = _node_json(
        "const r=require('./roles.js');console.log(JSON.stringify(["
        "r.buttonFor({current:true,available:true},true),"
        "r.buttonFor({available:false},false),"
        "r.buttonFor({available:true},false),r.buttonFor({available:true},true),"
        "r.installLine({available:true,to_install:['a','b']}),r.installLine({available:true,to_install:[]}),"
        "r.installLine({available:false,reason:'take: no repo'}),"
        "r.buttonFor({current:true,available:true,to_install:['science-experiment']},true)]))")
    assert out[0] == {"label": "Your role", "enabled": False}
    assert out[1]["enabled"] is False
    assert out[2]["label"] == "Start here" and out[3]["label"] == "Switch to this"
    assert out[4] == "Installs 2 apps: a, b. Nothing is removed."
    assert out[5].startswith("Everything") and out[6] == "take: no repo"
    # the chosen role whose home app failed to install can be pressed again
    assert out[7] == {"label": "Finish installing", "enabled": True}
