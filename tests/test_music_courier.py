"""Fetch on my computer: the music courier (MUSIC-GO-1, 2026-12-21, api/music_courier.py, scripts/import/courier.sh).

The courier runs here exactly as a member runs it, `curl -fsSL <brain>/laptop/courier.sh | bash -s -- cpr_...`,
against the api on 127.0.0.1, with yt-dlp replaced by a fake script (a home address is what YouTube wants; this
box is a datacenter). It must trade the one-time code for its own key (600, hashed on the brain), take one fetch
at a time, stream-copy (the fake prints what yt-dlp prints), retry once with a browser's cookies only when the
source asks for a sign-in, upload the file and its facts, and land them in music-inbox/<date>/ with a card.
"""
import hashlib
import http.server
import json
import os
import shutil
import stat
import subprocess
import threading
import time
from pathlib import Path

import pytest

from tests.test_move_in_survey import server  # noqa: F401  (the uvicorn fixture)
from api import music_courier as mc

BASH = shutil.which("bash")
CURL = shutil.which("curl")
needs_shell = pytest.mark.skipif(not (BASH and CURL), reason="bash and curl needed")
ROOT = Path(__file__).resolve().parents[1]

FAKE_YTDLP = r"""#!/bin/bash
# a stand-in for yt-dlp: writes media.<ext> where -o says, prints the facts line like --print after_move:...j
out=""; url=""; cookies=""; fmt=""; all="$*"
while [ $# -gt 0 ]; do
  case "$1" in
    -o) out="$2"; shift 2 ;;
    -f) fmt="$2"; shift 2 ;;
    --cookies-from-browser) cookies="$2"; shift 2 ;;
    --) url="$2"; shift 2 ;;
    *) shift ;;
  esac
done
printf '%s\n' "$all" >> "$(dirname "$0")/calls.log"
case "$url" in
  *botcheck*) if [ -z "$cookies" ]; then echo "ERROR: [youtube] x: Sign in to confirm you're not a bot. Use --cookies-from-browser" >&2; exit 1; fi ;;
  *broken*) echo "ERROR: Unsupported URL: $url" >&2; exit 1 ;;
esac
f="${out%.%(ext)s}.opus"
head -c 40000 /dev/urandom > "$f"
printf '{"acodec": "opus", "vcodec": "none", "abr": 128.7, "asr": 48000, "ext": "opus", "duration": 2.5, "title": "Night Drive / Edit", "artist": null, "uploader": "Some DJ", "webpage_url": "%s", "id": "abc", "extractor_key": "Fake"}\n' "$url"
"""


@pytest.fixture
def brain(server, monkeypatch, tmp_path):  # noqa: F811
    m = server.m
    monkeypatch.setattr(m, "_COURIER", mc.CourierStore(tmp_path / "courier.json"))
    from fastapi.testclient import TestClient
    server.c = TestClient(m.app, base_url="http://127.0.0.1")
    server.store = m._COURIER
    return server


def _fake(tmp_path) -> Path:
    d = tmp_path / "fakebin"
    d.mkdir(exist_ok=True)
    p = d / "yt-dlp"
    p.write_text(FAKE_YTDLP)
    p.chmod(0o755)
    return p


def _env(tmp_path, home, extra=None):
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(home), "TMPDIR": str(tmp_path),
           "LANG": "C.UTF-8", "BRAIN_COURIER_NO_SERVICE": "1", "BRAIN_COURIER_DIR": str(home / "courier"),
           "BRAIN_COURIER_POLL": "0"}
    env.update(extra or {})
    return env


def _install(brain, tmp_path, home, extra=None):
    code = brain.c.post("/music/courier/pair").json()["code"]
    line = f"curl -fsSL {brain.url}/laptop/courier.sh | bash -s -- {code}"
    r = subprocess.run(["bash", "-c", line], env=_env(tmp_path, home, extra), capture_output=True, text=True, timeout=60)
    return code, r


# ── state: keys, expiry, one at a time ──────────────────────────────

def test_keys_are_hashed_and_one_time(tmp_path):
    s = mc.CourierStore(tmp_path / "c.json")
    code = s.pair()["code"]
    out = s.hello(code, "mac", "Anne's MacBook")
    text = (tmp_path / "c.json").read_text()
    assert code not in text and out["key"] not in text
    assert hashlib.sha256(out["key"].encode()).hexdigest() in text
    assert stat.S_IMODE((tmp_path / "c.json").stat().st_mode) == 0o600
    with pytest.raises(mc.CourierError) as e:
        s.hello(code)                         # used once
    assert e.value.status == 401
    with pytest.raises(mc.CourierError):
        s.claim("cou_" + "x" * 43)            # unknown key
    s.revoke(out["id"])
    with pytest.raises(mc.CourierError) as e:
        s.claim(out["key"])
    assert e.value.status == 401 and "disconnected" in e.value.detail


def test_pair_code_expires(tmp_path, monkeypatch):
    s = mc.CourierStore(tmp_path / "c.json")
    code = s.pair()["code"]
    t = time.time() + mc.PAIR_TTL + 5
    monkeypatch.setattr(mc.time, "time", lambda: t)
    with pytest.raises(mc.CourierError) as e:
        s.hello(code)
    assert "expired" in e.value.detail


def test_request_expires_after_an_hour_unclaimed(tmp_path, monkeypatch):
    s = mc.CourierStore(tmp_path / "c.json")
    r = s.queue("https://www.youtube.com/watch?v=abc")
    assert s.status()["requests"][0]["say"].startswith("no courier on your computer yet")
    key = s.hello(s.pair()["code"])["key"]
    t0 = time.time()
    monkeypatch.setattr(mc.time, "time", lambda: t0 + 200)   # courier seen at t0, now silent 200 s
    assert s.status()["requests"][0]["say"] == mc.BOT_SAY
    monkeypatch.setattr(mc.time, "time", lambda: t0 + mc.REQUEST_TTL + 1)
    st = s.status()
    assert st["requests"][0]["state"] == "expired" and mc.BOT_SAY in st["requests"][0]["say"]
    assert s.claim(key) is None              # an expired fetch is never handed out
    assert r["id"] == st["requests"][0]["id"]


def test_one_claim_at_a_time(tmp_path, monkeypatch):
    s = mc.CourierStore(tmp_path / "c.json")
    k1 = s.hello(s.pair()["code"])["key"]
    k2 = s.hello(s.pair()["code"])["key"]
    a, b = s.queue("https://a.example/1.mp3"), s.queue("https://a.example/2.mp3")
    assert s.claim(k1)["id"] == a["id"]
    assert s.claim(k1)["id"] == a["id"]      # held: the same one again, never a second
    assert s.claim(k2)["id"] == b["id"]      # the other courier takes the next
    with pytest.raises(mc.CourierError) as e:
        s.done(k2, a["id"], {})               # not its fetch
    assert e.value.status == 409
    s.done(k1, a["id"], {"where": "in/x"})
    assert s.claim(k1) is None
    t = time.time() + mc.CLAIM_TTL + 1        # k2 went away mid-fetch
    monkeypatch.setattr(mc.time, "time", lambda: t)
    assert [r["state"] for r in s.status()["requests"]] == ["failed", "done"]


def test_links_refused():
    for bad in ["", "ftp://x.example/a", "javascript:alert(1)", "https://", "-o /etc/passwd", "https://a.example/a b",
                "https://a.example/\x01x", "x" * 3000]:
        with pytest.raises(mc.CourierError):
            mc.clean_url(bad)
    assert mc.clean_url(" https://music.youtube.com/watch?v=a&list=b ") == "https://music.youtube.com/watch?v=a&list=b"


def test_verdict_and_card():
    c = mc.card({"acodec": "opus", "vcodec": "none", "abr": 128.7, "asr": 48000, "duration": 200, "title": "T",
                 "uploader": "U", "webpage_url": "https://youtu.be/x"}, "webm", 3_200_000, "ab", "https://youtu.be/x", "in/m")
    assert c["verdict"] == ("stream copy, Opus 129 kbps: fine to practise and preview, not a master; not playable on CDJs "
                            "or in rekordbox (Opus in .webm); a WAV or 320 MP3 made from it would only be bigger, not better")
    assert c["cdj_playable"] is False
    a = mc.card({"acodec": "mp4a.40.2", "abr": 129.5, "asr": 44100}, "m4a", 1, "", "u", "w")
    assert a["cdj_playable"] is True and a["verdict"] == ("stream copy, AAC 130 kbps: fine to practise and preview, not a master; "
                                                          "a WAV or 320 MP3 made from it would only be bigger, not better")
    assert (c["codec"], c["bitrate_kbps"], c["sample_rate"], c["container"], c["fetched_on"], c["artist"]) == \
        ("Opus", 128.7, 48000, "webm", "member's computer", "U")
    assert mc.card({"acodec": "mp3", "abr": 320}, "mp3", 1, "", "u", "w")["verdict"].endswith("fine to play out and practise, not a master")
    assert mc.card({"acodec": "flac"}, "flac", 1, "", "u", "w")["verdict"].startswith("lossless FLAC")
    assert "low, a preview only" in mc.card({"acodec": "mp4a.40.5", "abr": 48}, "m4a", 1, "", "u", "w")["verdict"]
    c = mc.card({"duration": 10}, "mp3", 160_000, "", "u", "w")   # direct file: bitrate measured from the size
    assert c["bitrate_kbps"] == 128.0 and c["bitrate_from"] == "file size"
    assert "carries video" in mc.card({"acodec": "mp4a.40.2", "vcodec": "avc1", "abr": 128}, "mp4", 1, "", "u", "w")["verdict"]
    assert mc.parse_info("junk\n" + json.dumps({"a": 1})) == {"a": 1} and mc.parse_info("nope") == {}
    assert mc.clean_name("../../.x/Night: Drive?.mp3", "opus") == "x-Night_ Drive_.opus"
    assert mc.clean_name("Mr. Brightside", "webm") == "Mr. Brightside.webm"
    assert mc.clean_name('youtube-dl "\'/\\ä↭ - test song', "mp3") == "youtube-dl _'--ä↭ - test song.mp3"
    assert mc.clean_name("", "webm") == "track.webm"


def _mp3_frame(br_index=9, sr_index=0, xing=b""):
    hdr = bytes([0xFF, 0xFB, (br_index << 4) | (sr_index << 2), 0x44])   # MPEG1 layer 3, stereo
    return hdr + b"\0" * 32 + xing + b"\0" * 300


def test_header_sniff_for_direct_files():
    cbr = b"ID3\x03\x00\x00\x00\x00\x00\x0a" + b"\0" * 10 + _mp3_frame()
    f = mc.sniff(cbr, "mp3", 1_600_020)
    assert (f["acodec"], f["abr"], f["asr"], round(f["duration"])) == ("mp3", 128, 44100, 100)
    vbr = _mp3_frame(xing=b"Xing" + (1).to_bytes(4, "big") + (3828).to_bytes(4, "big"))
    f = mc.sniff(vbr, "mp3", 3_000_000)
    assert "abr" not in f and round(f["duration"]) == 100          # VBR: length from the frame count, rate from size
    c = mc.card(mc.merge_facts({"acodec": None, "ext": "mp3"}, f), "mp3", 3_000_000, "", "u", "w")
    assert c["bitrate_kbps"] == 240.0 and c["bitrate_from"] == "file size"
    wav = b"RIFF\0\0\0\0WAVEfmt " + (16).to_bytes(4, "little") + (1).to_bytes(2, "little") + (2).to_bytes(2, "little") + \
        (48000).to_bytes(4, "little") + (192000).to_bytes(4, "little") + (4).to_bytes(2, "little") + (16).to_bytes(2, "little")
    f = mc.sniff(wav, "wav", 1_920_000)
    assert (f["asr"], f["bits"], f["audio_channels"], f["duration"]) == (48000, 16, 2, 10.0)
    assert mc.card(mc.merge_facts({}, f), "wav", 1_920_000, "", "u", "w")["verdict"].startswith("lossless PCM")
    flac = b"fLaC" + bytes([0x80, 0, 0, 34]) + b"\0" * 10 + bytes([0x0A, 0xC4, 0x42, 0xF0, 0x00, 0x43, 0x5D, 0x88])
    f = mc.sniff(flac, "flac")
    assert (f["asr"], f["audio_channels"], f["bits"], round(f["duration"])) == (44100, 2, 16, 100)
    assert mc.sniff(b"junk", "mp3") == {} and mc.sniff(b"", "flac") == {}
    m = mc.merge_facts({"acodec": "opus", "abr": 129, "asr": None}, {"acodec": "mp3", "asr": 48000})
    assert (m["acodec"], m["asr"], m["_from_header"]) == ("opus", 48000, ["asr"])


# ── the script ──────────────────────────────────────────────────────

def test_script_renders_and_parses():
    text = mc.render("https://b.example/api/bf")
    assert "@@" not in text and "BASE_IN='https://b.example/api/bf'" in text
    assert "ffmpeg" not in text.split("main() {", 1)[1].replace("no ffmpeg", "")   # never converts
    assert "--fixup never" in text and "-f 'bestaudio[ext=m4a]/bestaudio[acodec^=mp4a]/bestaudio/best'" in text and "SHA2-256SUMS" in text
    assert subprocess.run(["bash", "-n"], input=text, text=True).returncode == 0
    sc = shutil.which("shellcheck")
    if sc:
        r = subprocess.run([sc, "-S", "error", "-s", "bash", "-"], input=text, text=True, capture_output=True)
        assert r.returncode == 0, r.stdout
    assert mc.install_line("https://b.example/api/bf", "cpr_x") == "curl -fsSL https://b.example/api/bf/laptop/courier.sh | bash -s -- cpr_x"


# ── routes ──────────────────────────────────────────────────────────

def test_routes_owner_and_courier_doors(brain, tmp_path):
    c = brain.c
    assert c.get("/laptop/courier.sh").status_code == 200
    pair = c.post("/music/courier/pair").json()
    assert pair["code"].startswith("cpr_") and pair["line"].endswith(pair["code"])
    r = c.post("/music/courier/c/hello", headers={"Authorization": f"Bearer {pair['code']}"}, data={"os": "mac", "label": "Mac"})
    assert r.status_code == 200
    key = r.text.split()[1]
    assert c.post("/music/courier/c/hello", headers={"Authorization": f"Bearer {pair['code']}"}).status_code == 401
    H = {"Authorization": f"Bearer {key}"}
    assert c.get("/music/courier/c/next?form=lines", headers=H).text.startswith("none")
    assert c.post("/music/courier/fetch", json={"url": "notalink"}).status_code == 400
    f = c.post("/music/courier/fetch", json={"url": "https://x.example/a.mp3"}).json()
    assert f["installed"] and f["checked_in"] and f["request"]["state"] == "queued"
    line = c.get("/music/courier/c/next?form=lines", headers=H).text.splitlines()[0]
    assert line == f"fetch\t{f['request']['id']}\thttps://x.example/a.mp3"
    rid = f["request"]["id"]
    # wrong type, then the real file
    assert c.post("/music/courier/c/upload", headers=H, data={"id": rid}, files={"file": ("a.exe", b"MZ")}).status_code == 415
    info = json.dumps({"acodec": "mp3", "abr": 320, "asr": 44100, "duration": 1, "title": "A Song", "uploader": "X",
                       "webpage_url": "https://x.example/a.mp3"})
    r = c.post("/music/courier/c/upload", headers=H, data={"id": rid, "info": info, "name": "ignored.mp3"},
               files={"file": ("media.mp3", b"ID3" + b"\0" * 1000)})
    assert r.status_code == 200, r.text
    where = r.json()["where"]
    day = time.strftime("%Y-%m-%d", time.gmtime())
    assert where == f"in/music-inbox/{day}/A Song.mp3"
    f_ = brain.tmp / "in" / "music-inbox" / day / "A Song.mp3"
    card = json.loads((f_.parent / "A Song.mp3.card.json").read_text())
    assert card["verdict"] == "stream copy, MP3 320 kbps: fine to play out and practise, not a master"
    assert card["source_url"] == "https://x.example/a.mp3" and card["sha256"] == hashlib.sha256(b"ID3" + b"\0" * 1000).hexdigest()
    assert stat.S_IMODE(f_.stat().st_mode) == 0o644
    assert (brain.tmp / "in" / "music-inbox" / "tracks.tsv").read_text().splitlines()[1].startswith(f"{day}/A Song.mp3\t1003\t")
    st = c.get(f"/music/courier/status?id={rid}").json()
    assert st["state"] == "done" and "in your music inbox" in st["say"]
    # a done fetch cannot be uploaded twice; a revoked courier is refused
    assert c.post("/music/courier/c/upload", headers=H, data={"id": rid}, files={"file": ("m.mp3", b"x")}).status_code == 409
    assert c.post("/music/courier/revoke", json={}).json()["revoked"] == 1
    assert c.get("/music/courier/c/next?form=lines", headers=H).status_code == 401


def test_size_cap(brain, monkeypatch):
    c = brain.c
    monkeypatch.setattr(mc, "MAX_BYTES", 1000)
    code = c.post("/music/courier/pair").json()["code"]
    key = c.post("/music/courier/c/hello", headers={"Authorization": f"Bearer {code}"}).text.split()[1]
    H = {"Authorization": f"Bearer {key}"}
    rid = c.post("/music/courier/fetch", json={"url": "https://x.example/big.wav"}).json()["request"]["id"]
    c.get("/music/courier/c/next?form=lines", headers=H)
    r = c.post("/music/courier/c/upload", headers=H, data={"id": rid}, files={"file": ("m.wav", b"\0" * 5000)})
    assert r.status_code == 413
    assert c.get(f"/music/courier/status?id={rid}").json()["state"] == "failed"
    left = list((brain.tmp / "in" / "music-inbox").rglob("*")) if (brain.tmp / "in" / "music-inbox").exists() else []
    assert not [p for p in left if p.is_file() and p.name != "tracks.tsv"]   # no temp file left behind


def test_owner_routes_need_the_key(brain, monkeypatch):
    monkeypatch.setattr(brain.m, "BRAIN_API_KEY", "owner-secret")
    for method, path in (("post", "/music/courier/pair"), ("post", "/music/courier/fetch"), ("get", "/music/courier/status"),
                         ("post", "/music/courier/revoke")):
        assert getattr(brain.c, method)(path).status_code == 401


# ── end to end: the one line, then a fetch, with a fake yt-dlp ──────

@needs_shell
def test_courier_end_to_end(brain, tmp_path):
    home = tmp_path / "home"
    (home / ".config" / "google-chrome").mkdir(parents=True)     # a browser whose cookies can be tried
    fake = _fake(tmp_path)
    code, r = _install(brain, tmp_path, home, {"BRAIN_COURIER_YTDLP": str(fake)})
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Connected to your brain" in r.stdout and code not in r.stdout
    d = home / "courier"
    keyfile = d / "key"
    assert stat.S_IMODE(keyfile.stat().st_mode) == 0o600 and stat.S_IMODE(d.stat().st_mode) == 0o700
    key = keyfile.read_text().split()[-1]
    assert key.startswith("cou_") and key not in json.dumps(brain.store.status())
    env = _env(tmp_path, home, {"BRAIN_COURIER_YTDLP": str(fake)})
    once = ["bash", str(d / "courier.sh"), "once"]

    # 1. a plain link: no cookies, stream copy
    rid = brain.c.post("/music/courier/fetch", json={"url": "https://soundcloud.com/x/night-drive"}).json()["request"]["id"]
    subprocess.run(once, env=env, capture_output=True, text=True, timeout=60)
    st = brain.c.get(f"/music/courier/status?id={rid}").json()
    assert st["state"] == "done", st
    card = st["result"]["card"]
    assert card["verdict"].startswith("stream copy, Opus 129 kbps: fine to practise and preview, not a master; not playable on CDJs")
    assert card["cookies_from"] is None and card["fetched_on"] == "member's computer"
    calls = (fake.parent / "calls.log").read_text().splitlines()
    assert "bestaudio[ext=m4a]/bestaudio[acodec^=mp4a]/bestaudio/best" in calls[-1] and "--fixup never" in calls[-1] and "-x" not in calls[-1].split()
    assert (brain.tmp / "in" / st["result"]["where"][3:]).exists()
    assert not list(d.glob("work.*"))                               # the copy on the computer is gone

    # 2. the source asks for a sign-in: one more try with the browser's cookies, and the card says which
    rid = brain.c.post("/music/courier/fetch", json={"url": "https://www.youtube.com/watch?v=botcheck"}).json()["request"]["id"]
    subprocess.run(once, env=env, capture_output=True, text=True, timeout=60)
    st = brain.c.get(f"/music/courier/status?id={rid}").json()
    assert st["state"] == "done" and st["result"]["card"]["cookies_from"] == "chrome"

    # 3. a link that fails: the brain hears yt-dlp's words
    rid = brain.c.post("/music/courier/fetch", json={"url": "https://x.example/broken"}).json()["request"]["id"]
    subprocess.run(once, env=env, capture_output=True, text=True, timeout=60)
    st = brain.c.get(f"/music/courier/status?id={rid}").json()
    assert st["state"] == "failed" and "Unsupported URL" in st["error"]

    # 4. disconnected on the brain: the courier removes itself after three refused polls
    brain.c.post("/music/courier/revoke", json={})
    r = subprocess.run(["bash", str(d / "courier.sh"), "run"], env=env, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and not d.exists()


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


@needs_shell
@pytest.mark.parametrize("good", [True, False])
def test_ytdlp_download_is_checked(brain, tmp_path, good):
    rel = tmp_path / "release"
    rel.mkdir()
    asset = "yt-dlp_linux" if os.uname().machine not in ("aarch64", "arm64") else "yt-dlp_linux_aarch64"
    (rel / asset).write_text(FAKE_YTDLP)
    sha = hashlib.sha256((rel / asset).read_bytes()).hexdigest() if good else "0" * 64
    (rel / "SHA2-256SUMS").write_text(f"{'1' * 64}  yt-dlp_macos\n{sha}  {asset}\n")
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), lambda *a, **k: _Quiet(*a, directory=str(rel), **k))
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        home = tmp_path / "home"
        home.mkdir()
        _, r = _install(brain, tmp_path, home, {"BRAIN_COURIER_YTDLP_REL": f"http://127.0.0.1:{srv.server_address[1]}"})
    finally:
        srv.shutdown()
    y = home / "courier" / "yt-dlp"
    if good:
        assert r.returncode == 0, r.stdout + r.stderr
        assert y.exists() and hashlib.sha256(y.read_bytes()).hexdigest() == sha and os.access(y, os.X_OK)
    else:
        assert r.returncode == 6 and not y.exists() and "checksum" in r.stdout


# ── the console's words ─────────────────────────────────────────────

def test_console_lib():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    js = """const m=require('./fetchOnComputer.js'); console.log(JSON.stringify([
      m.courierLine('https://b.example/api/bf','cpr_x'), m.fetchStep(null), m.fetchStep({installed:false}),
      m.fetchStep({installed:true,checked_in:false}), m.fetchStep({installed:true,checked_in:true}),
      m.looksLikeLink('https://youtu.be/x'), m.looksLikeLink('hello'), Object.keys(m.FETCH_TEXT.en).sort().join()===Object.keys(m.FETCH_TEXT.ru).sort().join()]))"""
    r = subprocess.run([node, "-e", js], capture_output=True, text=True, timeout=30, cwd=str(ROOT / "ui" / "lib"))
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert out[0] == "curl -fsSL https://b.example/api/bf/laptop/courier.sh | bash -s -- cpr_x"
    assert out[1:5] == ["loading", "install", "asleep", "ready"]
    assert out[5:] == [True, False, True]
