"""CC_IN_DIR (BRIDGE-IN-1, 2026-12-01): the inbox folder is a setting, not a link.

hbar 2026-12-01: an attach failed on a full home disk ("the box has 4.1 GB free; ... keeps 5.0 GB free") and then,
after a link from ~/in to the volume, on the link guard ("refused: in in /home/hands/in/.partial is a link
another user made"). The fix: CC_IN_DIR names the real folder; the floor is measured on that folder's disk; the
link guard is unchanged.
    pytest tests/test_cc_in_dir.py -v
"""
from __future__ import annotations

import importlib.util
import io
import os
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
GB = 1024 ** 3
MB = 1024 ** 2
_REAL_STATVFS = os.statvfs


class _V:
    def __init__(self, free):
        self.f_bavail, self.f_frsize = free, 1


@pytest.fixture(autouse=True)
def _roomy_disk(monkeypatch):
    """Every test sees 500 GB free, so the 5 GB upload floor never reads the real disk under tmp_path.

    SEQ-1204-c65b68 (2026-12-04): the tests faked only their home path while pytest's temp dir sat on the box's root
    disk; with 4.6 GB free there the guard answered 507 and the push gate went red on every nous push. The two floor
    tests below still set their own small disks with _fake_disks.
    """
    def fake(p):
        _REAL_STATVFS(str(p))                     # the folder must exist, as on the box
        return _V(500 * GB)
    monkeypatch.setattr(os, "statvfs", fake)


def _load(monkeypatch, tmp_path, in_dir: str | None, tape_dir: str | None = None):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("CC_CWD", str(tmp_path / "brain"))
    monkeypatch.setenv("CC_HANDS_HOME", str(tmp_path / "hands"))
    monkeypatch.delenv("CC_HANDS_USER", raising=False)
    if tape_dir is None:
        monkeypatch.delenv("CC_TAPE_DIR", raising=False)
    else:
        monkeypatch.setenv("CC_TAPE_DIR", tape_dir)
    monkeypatch.delenv("BRAIN_API_KEY", raising=False)
    if in_dir is None:
        monkeypatch.delenv("CC_IN_DIR", raising=False)
    else:
        monkeypatch.setenv("CC_IN_DIR", in_dir)
    (tmp_path / "hands").mkdir(exist_ok=True)
    spec = importlib.util.spec_from_file_location("cc_bridge_in", ROOT / "scripts" / "cc" / "cc-bridge.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["cc_bridge_in"] = mod
    spec.loader.exec_module(mod)
    return mod


class FakeHandler:
    def __init__(self, body: bytes, ctype: str = "application/octet-stream"):
        self.headers = {"Content-Length": str(len(body)), "Content-Type": ctype}
        self.rfile = io.BytesIO(body)


def _multipart(name: str, data: bytes) -> FakeHandler:
    b = "XYZ"
    body = (f"--{b}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{name}\"\r\n"
            f"Content-Type: video/mp4\r\n\r\n").encode() + data + f"\r\n--{b}--\r\n".encode()
    return FakeHandler(body, f"multipart/form-data; boundary={b}")


def _fake_disks(monkeypatch, small_root: pathlib.Path, small_free: int, big_free: int):
    """statvfs answers small_free for paths under small_root (the home disk), big_free elsewhere (the volume)."""
    seen = []

    def fake(p):
        p = str(p); seen.append(p)
        _REAL_STATVFS(p)                          # the folder must exist, as on the box
        return _V(small_free if p.startswith(str(small_root)) else big_free)
    monkeypatch.setattr(os, "statvfs", fake)
    return seen


def test_default_is_the_hands_home_in(monkeypatch, tmp_path):
    m = _load(monkeypatch, tmp_path, None)
    want = tmp_path / "hands" / "in"
    assert m.IN_DIR == want
    assert m.UPLOADS.dir == want and m.BIG_UPLOADS.dir == want
    assert m.TAPE_DIR == str(want / "memos")
    assert m.FILES.roots["in"] == want.resolve()
    assert f"Files the person attaches arrive under {want}/<date>/" in m.SYSTEM
    assert f"{want}/memos/inbox/<YYYY-MM-DD_HHMM>_<slug>.txt" in m.SYSTEM


def test_cc_in_dir_moves_uploads_big_uploads_tape_and_prompt(monkeypatch, tmp_path):
    vol = tmp_path / "vol" / "hands" / "in"
    m = _load(monkeypatch, tmp_path, str(vol))
    assert m.IN_DIR == vol and vol.is_dir() and m.FILES.roots["in"] == vol.resolve()
    assert m.UPLOADS.dir == vol and m.BIG_UPLOADS.dir == vol
    assert m.TAPE_DIR == str(vol / "memos")
    assert f"Files the person attaches arrive under {vol}/<date>/" in m.SYSTEM
    assert f"{vol}/memos/inbox/" in m.SYSTEM and "/home/hands/in/memos" not in m.SYSTEM
    # a small attachment
    d = m.UPLOADS.save_multipart(_multipart("clip.mp4", b"hello"))
    assert d["ok"], d
    p = pathlib.Path(d["files"][0]["path"])
    assert p.parent.parent == vol and p.read_bytes() == b"hello"
    assert not (tmp_path / "hands" / "in").exists() or not any((tmp_path / "hands" / "in").iterdir())
    # a big one, in pieces
    data = os.urandom(m.cc_extras.BIG_CHUNK + 77)
    s = m.BIG_UPLOADS.start({"name": "walk.mov", "size": len(data), "key": "k"})
    assert s["ok"], s
    off = 0
    while off < len(data):
        r = m.BIG_UPLOADS.chunk(s["id"], off, FakeHandler(data[off:off + m.cc_extras.BIG_CHUNK]))
        assert r["ok"], r
        off = r["received"]
    f = m.BIG_UPLOADS.finish(s["id"])
    assert f["ok"], f
    q = pathlib.Path(f["files"][0]["path"])
    assert q.parent.parent == vol and q.read_bytes() == data
    assert (vol / ".partial").is_dir()


def test_tape_dir_setting_still_wins(monkeypatch, tmp_path):
    vol = tmp_path / "vol" / "in"
    m = _load(monkeypatch, tmp_path, str(vol), tape_dir=str(tmp_path / "tape"))
    assert m.TAPE_DIR == str(tmp_path / "tape") and m.IN_DIR == vol


def test_floor_is_measured_on_the_inbox_disk(monkeypatch, tmp_path):
    """The case of 2026-12-01: 4.1 GB free on the home disk, 153 GB on the volume, a 72 MB file."""
    home = tmp_path / "hands"
    vol = tmp_path / "vol" / "in"
    m = _load(monkeypatch, tmp_path, str(vol))
    seen = _fake_disks(monkeypatch, home, small_free=int(4.1 * GB), big_free=153 * GB)
    s = m.BIG_UPLOADS.start({"name": "phone.mov", "size": 72 * MB, "key": "k"})
    assert s["ok"], s
    assert seen and all(p.startswith(str(vol)) for p in seen)
    # the same file into the default inbox on the small disk is refused by the 5 GB floor, as before
    m2 = _load(monkeypatch, tmp_path, None)
    _fake_disks(monkeypatch, home, small_free=int(4.1 * GB), big_free=153 * GB)
    r = m2.BIG_UPLOADS.start({"name": "phone.mov", "size": 72 * MB, "key": "k"})
    assert r.get("status") == 507 and "keeps 5.0 GB free" in r["error"]


def test_floor_refuses_when_the_volume_itself_is_full(monkeypatch, tmp_path):
    vol = tmp_path / "vol" / "in"
    m = _load(monkeypatch, tmp_path, str(vol))
    _fake_disks(monkeypatch, tmp_path / "hands", small_free=153 * GB, big_free=int(4.1 * GB))
    r = m.BIG_UPLOADS.start({"name": "phone.mov", "size": 72 * MB, "key": "k"})
    assert r.get("status") == 507


def test_link_guard_still_refuses_a_planted_link(monkeypatch, tmp_path):
    """A link to the volume in a folder others may write (the hands' 2775 folder) is still refused."""
    real = tmp_path / "vol" / "in"; real.mkdir(parents=True)
    shared = tmp_path / "hands"; shared.mkdir()
    os.chmod(shared, 0o2775)
    (shared / "in").symlink_to(real)
    m = _load(monkeypatch, tmp_path, None)          # the default inbox is the planted link
    code, d = m.BIG_UPLOADS.handle("/upload/big/start", None, {}, lambda: {"name": "v.mov", "size": 4})
    assert code == 400 and d["ok"] is False and "link another user made" in d["error"]
    with pytest.raises(m.cc_extras.UnsafePath):
        m.cc_extras.open_dir(shared / "in" / ".partial", create=True)
    assert not (real / ".partial").exists()
    # the setting reaches the same volume without walking the link
    m2 = _load(monkeypatch, tmp_path, str(real))
    code, d = m2.BIG_UPLOADS.handle("/upload/big/start", None, {}, lambda: {"name": "v.mov", "size": 4})
    assert code == 200 and d["ok"] is True and (real / ".partial").is_dir()


def test_tide_counts_fresh_pieces(monkeypatch, tmp_path):
    vol = tmp_path / "vol" / "in"
    m = _load(monkeypatch, tmp_path, str(vol))
    assert m.BIG_UPLOADS.start({"name": "v.mov", "size": 4, "key": "k"})["ok"]
    assert m._tide_uploads_fresh() >= 1
