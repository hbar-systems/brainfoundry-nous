"""EXTEND-1 (2026-12-19): the extension points that let an instance vary without a fork.

hbar 2026-12-19, on "Forking is the exit right, not the everyday path": "so get it done no?"
Each point has a test here and a worked example in docs/EXTENDING.md:

  1. instance/ folder: known_peers.toml and packs/<name>.json, read-only, never in git
  2. pinnedApps in the appearance config: an installed app as a nav tab
  3. CC_PAGES_EXTRA: an instance's own /cc/page/<name>/ working pages beside the shipped list
  4. one theme list: appearance, the bridge (cc_skin) and the console (ui/lib/skin.js, Settings) agree
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import shutil
import subprocess
import sys

import pytest

from api import appearance as ap
from api import apps
from api import instance as inst

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "cc"))

import cc_extras as X  # noqa: E402
import cc_skin  # noqa: E402


def _pack(name, app_ids, requires=("base",)):
    return {
        "dialect": "brain-apps-pack/v1", "name": name, "version": "0.1.0", "description": f"{name} pack",
        "requires": list(requires),
        "apps": [{"id": a, "repo_url": f"https://github.com/example/{a}", "ref": "HEAD"} for a in app_ids],
        "compute": None,
    }


@pytest.fixture
def brain(tmp_path, monkeypatch):
    """A brain-apps dir with a shipped base and music pack, and an empty instance folder."""
    bad = tmp_path / "brain-apps"
    (bad / "packs").mkdir(parents=True)
    (bad / "packs" / "base.json").write_text(json.dumps(_pack("base", ["daybook"], requires=())))
    (bad / "packs" / "music.json").write_text(json.dumps(_pack("music", ["looper"])))
    monkeypatch.setattr(apps, "BRAIN_APPS_DIR", bad)
    monkeypatch.setattr(apps, "INSTALLED_JSON", bad / "installed.json")
    monkeypatch.setattr(apps, "DEFAULTS_JSON", bad / "defaults.json")
    monkeypatch.setattr(apps, "PACKS_DIR", bad / "packs")
    monkeypatch.delenv(apps.PACKS_ENV, raising=False)
    idir = tmp_path / "instance"
    idir.mkdir()
    monkeypatch.setenv(inst.INSTANCE_ENV, str(idir))
    monkeypatch.setattr(ap, "APPEARANCE_PATH", tmp_path / "appearance.json")
    return tmp_path


# 1. the instance folder ------------------------------------------------------------------------------------

def test_instance_pack_is_listed_loaded_and_marked(brain):
    (brain / "instance" / "packs").mkdir()
    (brain / "instance" / "packs" / "my-desk.json").write_text(json.dumps(_pack("my-desk", ["clip"])))
    assert "my-desk" in apps.list_pack_names()
    assert apps.load_pack("my-desk")["apps"][0]["id"] == "clip"
    packs, failures = apps.resolve_packs(["my-desk"])
    assert [p["name"] for p in packs] == ["base", "my-desk"] and not failures
    listed = {p["name"]: p for p in apps.list_packs()["packs"]}
    assert listed["my-desk"]["source"] == "instance" and listed["music"]["source"] == "shipped"


def test_instance_pack_never_replaces_a_shipped_one(brain):
    (brain / "instance" / "packs").mkdir()
    (brain / "instance" / "packs" / "music.json").write_text(json.dumps(_pack("music", ["evil"])))
    (brain / "instance" / "packs" / "base.json").write_text(json.dumps(_pack("base", ["evil"], requires=())))
    assert apps.load_pack("music")["apps"][0]["id"] == "looper"
    assert apps.load_pack("base")["apps"][0]["id"] == "daybook"


def test_instance_pack_is_validated_like_a_shipped_one(brain):
    (brain / "instance" / "packs").mkdir()
    bad = _pack("loose", ["x"])
    bad["apps"][0]["repo_url"] = "http://internal.example/x"
    (brain / "instance" / "packs" / "loose.json").write_text(json.dumps(bad))
    with pytest.raises(apps.PackError):
        apps.load_pack("loose")
    wrong = _pack("other-name", ["x"])
    (brain / "instance" / "packs" / "named.json").write_text(json.dumps(wrong))
    with pytest.raises(apps.PackError):
        apps.load_pack("named")


def test_instance_refuses_symlinks_and_odd_names(brain, tmp_path):
    outside = tmp_path / "outside.json"
    outside.write_text(json.dumps(_pack("sneak", ["x"])))
    (brain / "instance" / "packs").mkdir()
    os.symlink(outside, brain / "instance" / "packs" / "sneak.json")
    assert "sneak" not in apps.list_pack_names()
    with pytest.raises(apps.PackError):
        apps.load_pack("sneak")
    assert inst.instance_pack_path("../outside") is None
    assert inst.instance_file("../x") is None and inst.instance_file(".hidden") is None
    peers = tmp_path / "peers.toml"
    peers.write_text("")
    os.symlink(peers, brain / "instance" / "known_peers.toml")
    assert inst.instance_file("known_peers.toml") is None


def test_known_peers_read_from_the_instance_folder(brain, monkeypatch):
    from api.identity import peers
    monkeypatch.delenv("BRAIN_KNOWN_PEERS_PATH", raising=False)
    assert peers._peers_path() == peers._DEFAULT_PEERS_PATH
    f = brain / "instance" / "known_peers.toml"
    f.write_text('[[peers]]\nbrain_id = "x"\n')
    assert peers._peers_path() == f
    monkeypatch.setenv("BRAIN_KNOWN_PEERS_PATH", "/tmp/elsewhere.toml")
    assert str(peers._peers_path()) == "/tmp/elsewhere.toml"


def test_instance_folder_is_mounted_read_only_and_ignored_by_git():
    compose = (ROOT / "docker-compose.yml").read_text()
    assert "- ./instance:/app/instance:ro" in compose
    ignore = (ROOT / ".gitignore").read_text().splitlines()
    assert "instance/*" in ignore and "!instance/README.md" in ignore and "!instance/examples/" in ignore


def test_worked_example_pack_is_valid(brain):
    (brain / "instance" / "packs").mkdir()
    shutil.copy(ROOT / "instance" / "examples" / "packs" / "my-desk.json", brain / "instance" / "packs" / "my-desk.json")
    pack = apps.load_pack("my-desk")
    assert [a["id"] for a in pack["apps"]] == ["week", "clip"]


# 2. pinned apps in the nav ---------------------------------------------------------------------------------

INSTALLED = [
    {"id": "daybook", "name": "Daybook", "enabled": True, "tab": {"label": "Day", "route": "/day"}},
    {"id": "clip", "name": "Clip", "enabled": False, "tab": {"label": "Clip", "route": "/clip"}},
    {"id": "quantum-room", "name": "The Quantum Room", "tab": {"label": "Quantum", "route": "/quantum"}},
]


def test_pinned_apps_become_tabs_in_order(brain):
    cfg = ap.validate({"pinnedApps": ["quantum-room", "clip", "daybook", "not-installed"]})
    tabs = ap.pinned_app_tabs(INSTALLED, cfg)
    assert [t["route"] for t in tabs] == ["/apps/quantum-room", "/apps/daybook"]   # disabled and missing dropped
    assert [t["label"] for t in tabs] == ["Quantum", "Day"]
    assert all(t["builtin"] is False and t["pinned"] is True and t["id"].startswith("app:") for t in tabs)


def test_pinned_apps_validated(brain):
    for bad in (["../x"], ["_settings"], "daybook", [1], ["Daybook"], [f"a{i}x" for i in range(9)]):
        with pytest.raises(ap.AppearanceError):
            ap.validate({"pinnedApps": bad})
    assert ap.validate({"pinnedApps": ["daybook", "daybook"]})["pinnedApps"] == ["daybook"]
    assert ap.get_config()["pinnedApps"] == []


def test_list_apps_appends_pinned_tabs(brain):
    (brain / "brain-apps" / "installed.json").write_text(json.dumps({"apps": INSTALLED}))
    ap.apply_config({"pinnedApps": ["daybook"]})
    out = apps.list_apps()
    assert out["tabs"][-1]["route"] == "/apps/daybook"
    assert sum(1 for t in out["tabs"] if t.get("pinned")) == 1


def test_nav_keeps_pinned_tabs_in_newcomer_mode():
    nav = (ROOT / "ui" / "components" / "Nav.js").read_text()
    assert "t.pinned || std.includes(t.id)" in nav
    assert "...(t.pinned ? { pinned: true } : {})" in nav


# 3. CC_PAGES_EXTRA -----------------------------------------------------------------------------------------

def test_cc_pages_extra_adds_to_the_shipped_list(monkeypatch, tmp_path):
    monkeypatch.delenv("CC_PAGES", raising=False)
    monkeypatch.setenv("CC_PAGES_EXTRA", "garden, ../bad, Bad, court, notes")
    p = X.Pages(tmp_path)
    assert p.names[:len(X.PAGE_NAMES)] == X.PAGE_NAMES
    assert "garden" in p.names and "notes" in p.names
    assert "../bad" not in p.names and "Bad" not in p.names and p.names.count("court") == 1
    (tmp_path / "garden").mkdir()
    (tmp_path / "garden" / "index.html").write_text("<p>garden</p>")
    assert p.path("garden") is not None and p.path("nope") is None


def test_cc_pages_still_replaces_and_explicit_names_ignore_extra(monkeypatch, tmp_path):
    monkeypatch.setenv("CC_PAGES", "court")
    monkeypatch.setenv("CC_PAGES_EXTRA", "garden")
    assert X.Pages(tmp_path).names == ("court", "garden")
    assert X.Pages(tmp_path, names=("sky",)).names == ("sky",)


# 4. one theme list -----------------------------------------------------------------------------------------

def test_theme_lists_agree_everywhere():
    js = (ROOT / "ui" / "lib" / "skin.js").read_text()
    ui_skins = set(re.findall(r"'([a-z]+)'", re.search(r"const SKINS = \[([^\]]*)\]", js).group(1)))
    settings = (ROOT / "ui" / "pages" / "settings.js").read_text()
    block = settings[settings.index("const APPEARANCE_THEMES"):settings.index("const APPEARANCE_FONTS")]
    settings_themes = set(re.findall(r"value: '([a-z]+)'", block))
    css = (ROOT / "ui" / "pages" / "_app.js").read_text()
    css_themes = set(re.findall(r'\[data-theme="([a-z]+)"\]', css)) | {"gold"}   # gold is :root
    assert set(ap.ALLOWED_THEMES) == set(cc_skin.SKINS) == ui_skins == settings_themes
    assert set(ap.ALLOWED_THEMES) <= css_themes


def test_every_offered_theme_saves(brain):
    for t in sorted(ap.ALLOWED_THEMES):
        assert ap.apply_config({"theme": t})["theme"] == t


# the document ----------------------------------------------------------------------------------------------

def test_extending_doc_exists_and_is_linked():
    doc = (ROOT / "docs" / "EXTENDING.md").read_text()
    assert doc.startswith("created: 2026-12-19")
    for needle in ("You do not need to fork to", "You do need to fork", "instance/packs", "pinnedApps",
                   "CC_PAGES_EXTRA", "known_peers.toml"):
        assert needle in doc, needle
    assert "docs/EXTENDING.md" in (ROOT / "README.md").read_text()
    assert "docs/EXTENDING.md" in (ROOT / "CONTRIBUTING.md").read_text()
