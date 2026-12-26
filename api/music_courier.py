"""Fetch on my computer: the music courier (MUSIC-GO-1, 2026-12-21, docs/IMPORT.md "Fetch on my computer").

Why. YouTube answers every brain server with "Sign in to confirm you're not a bot" (a datacenter address).
The same link from a member's own computer (a home address) comes in 2 to 3 s, no cookies, no JS runtime
(measured on hbar's Mac 2026-12-21: opus 128.7 kbps 48 kHz webm). So the download runs on the member's
computer and hands the file to their brain.

How. A small resident courier on the member's computer (scripts/import/courier.sh: a macOS LaunchAgent, a
systemd --user service on Linux) dials OUT over HTTPS every ~20 s, asks its brain for a fetch request, runs
the official yt-dlp release binary there with `-f bestaudio[ext=m4a]/bestaudio[acodec^=mp4a]/bestaudio/best`
(AAC first: CDJs and rekordbox play it, not Opus/WebM; stream copy, the source's own container and codec, never
re-encoded), and uploads the file plus yt-dlp's facts. The brain keeps it in the member's
music inbox (in/music-inbox/<date>/, the hands' own ~/in on a member brain) with a quality card beside it.

Keys. The console mints a one-time pairing code (cpr_, 1 hour, used once); the line the member pastes carries
it. The installer trades it for the long-lived courier key (cou_), kept on the computer in a mode-600 file,
never in a command line or an address. The brain keeps only sha256 of either. The console can revoke a
courier; its next polls answer 401 and it removes itself.

This module is the state and the pure rules (no FastAPI): tokens, the queue, expiry, one claim at a time,
the quality card and its verdict, and the rendered courier script.
"""
import hashlib
import json
import os
import re
import secrets
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

PAIR_TTL = 3600                 # a pairing code lives one hour and works once
REQUEST_TTL = 3600              # a fetch nobody claimed in an hour expires
CLAIM_TTL = 1800                # a claimed fetch with no answer in 30 min fails (the computer went away mid-fetch)
FRESH = 90                      # a courier seen within 90 s is "checked in"
POLL_SECONDS = 20               # what the courier is told to wait between polls
MAX_QUEUED = 20
REQUESTS_KEPT = 200
MAX_URL = 2048
MAX_BYTES = int(float(os.getenv("MUSIC_COURIER_MAX_MB") or 300) * 1024 ** 2)
INBOX = "music-inbox"
# what an upload may be: audio containers as the sources give them (the "best" fallback may be a video file)
EXTS = {"webm", "opus", "ogg", "oga", "m4a", "mp4", "aac", "mp3", "flac", "wav", "aif", "aiff", "mka", "weba"}
PAIR_RE = re.compile(r"^cpr_[A-Za-z0-9_-]{32,64}$")
KEY_RE = re.compile(r"^cou_[A-Za-z0-9_-]{32,64}$")
BOT_SAY = "your computer has not checked in: is it on?"


class CourierError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


def _hash(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def clean_url(url) -> str:
    """A link the courier may hand to yt-dlp: http(s), a host, no spaces or control characters, not an
    option (it is passed after `--` too). Raises CourierError(400)."""
    u = (url or "").strip() if isinstance(url, str) else ""
    if not u or len(u) > MAX_URL:
        raise CourierError(400, "a link is needed (http or https, under 2048 characters)")
    if any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in u):
        raise CourierError(400, "the link may not hold spaces or control characters")
    p = urlsplit(u)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise CourierError(400, "the link must start with http:// or https:// and name a site")
    return u


def clean_name(name: str, ext: str) -> str:
    """The file's name in the inbox: one path part, no hidden or odd characters, the real extension."""
    stem = (name or "").strip()
    if "." in stem and stem.rsplit(".", 1)[1].lower() in EXTS:
        stem = stem.rsplit(".", 1)[0]
    stem = re.sub(r"[\x00-\x1f\x7f]", "", stem).replace("/", "-").replace("\\", "-")
    stem = re.sub(r"[<>:\"|?*]", "_", stem).strip(" .-")
    stem = stem[:150] or "track"
    return f"{stem}.{ext}"


# ── the state ───────────────────────────────────────────────────────

class CourierStore:
    """One JSON file in the api's runtime folder (mode 600): pairing codes and courier keys by sha256,
    the couriers' last check-in, and the fetch requests (newest REQUESTS_KEPT)."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.Lock()

    def _load(self) -> dict:
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
        except (FileNotFoundError, ValueError):
            d = {}
        d.setdefault("pairs", {})
        d.setdefault("couriers", {})
        d.setdefault("requests", [])
        return d

    def _save(self, d: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, indent=1), encoding="utf-8")
        os.chmod(tmp, 0o600)
        os.replace(tmp, self.path)

    @staticmethod
    def _expire(d: dict, now: float) -> None:
        for r in d["requests"]:
            if r["state"] == "queued" and now - r["created"] > REQUEST_TTL:
                r.update(state="expired", done_at=now, error=BOT_SAY)
            elif r["state"] == "claimed" and now - (r.get("claimed_at") or now) > CLAIM_TTL:
                r.update(state="failed", done_at=now, error="your computer took the fetch but never answered: was it closed?")
        d["pairs"] = {h: p for h, p in d["pairs"].items() if now - p["created"] < 86400}
        del d["requests"][:-REQUESTS_KEPT]

    # pairing
    def pair(self) -> dict:
        raw = "cpr_" + secrets.token_urlsafe(32)
        now = time.time()
        with self._lock:
            d = self._load()
            for p in d["pairs"].values():   # one open code at a time
                p["used"] = p.get("used") or now
            d["pairs"][_hash(raw)] = {"created": now, "expires": now + PAIR_TTL, "used": None}
            self._expire(d, now)
            self._save(d)
        return {"code": raw, "expires_at": int(now + PAIR_TTL)}

    def hello(self, code: str, os_name: str = "", label: str = "") -> dict:
        """The installer trades its one-time code for the long-lived courier key."""
        if not code or not PAIR_RE.match(code):
            raise CourierError(401, "this needs the line from your brain's home (cpr_...)")
        now = time.time()
        with self._lock:
            d = self._load()
            p = d["pairs"].get(_hash(code))
            if p is None:
                raise CourierError(401, "unknown line: make a new one on your brain's home")
            if p.get("used"):
                raise CourierError(401, "this line was used already: make a new one on your brain's home")
            if now > p["expires"]:
                raise CourierError(401, "this line expired: make a new one on your brain's home")
            p["used"] = now
            key = "cou_" + secrets.token_urlsafe(32)
            cid = secrets.token_hex(4)
            d["couriers"][_hash(key)] = {"id": cid, "created": now, "last_seen": now, "revoked": None,
                                          "os": re.sub(r"[^a-z]", "", (os_name or "").lower())[:12],
                                          "label": re.sub(r"[\x00-\x1f\x7f]", "", label or "")[:60], "version": ""}
            self._save(d)
        return {"key": key, "id": cid}

    def _courier(self, d: dict, key: str) -> dict:
        if not key or not KEY_RE.match(key):
            raise CourierError(401, "courier key missing or malformed")
        c = d["couriers"].get(_hash(key))
        if c is None:
            raise CourierError(401, "unknown courier key")
        if c.get("revoked"):
            raise CourierError(401, "this courier was disconnected on the brain")
        return c

    def revoke(self, cid: str | None = None) -> int:
        now, n = time.time(), 0
        with self._lock:
            d = self._load()
            for c in d["couriers"].values():
                if not c.get("revoked") and (cid is None or c["id"] == cid):
                    c["revoked"] = now
                    n += 1
            for r in d["requests"]:     # what a revoked courier held goes back to the queue
                if r["state"] == "claimed" and r.get("courier") and (cid is None or r["courier"] == cid):
                    r.update(state="queued", courier=None, claimed_at=None)
            self._save(d)
        return n

    # the queue
    def queue(self, url: str, by: str = "console") -> dict:
        u = clean_url(url)
        now = time.time()
        with self._lock:
            d = self._load()
            self._expire(d, now)
            if sum(1 for r in d["requests"] if r["state"] in ("queued", "claimed")) >= MAX_QUEUED:
                raise CourierError(429, f"{MAX_QUEUED} fetches already wait; let your computer catch up")
            r = {"id": secrets.token_hex(6), "url": u, "by": by if by in ("console", "reasoner") else "console",
                 "created": now, "state": "queued", "courier": None, "claimed_at": None, "done_at": None,
                 "error": None, "result": None}
            d["requests"].append(r)
            self._save(d)
        return dict(r)

    def queue_file(self, card: dict, by: str = "console") -> dict:
        """FIRST-RUN-2: one file that stays on the computer (an index card), asked back on a press. The courier
        sends it only if its own list (written by the run the person pasted) holds that name, same size and
        date. The request carries the card's id, name, size and mtime; no address."""
        now = time.time()
        name = str(card["name"])
        if "\t" in name or "\n" in name:
            raise CourierError(400, "odd file name")
        with self._lock:
            d = self._load()
            self._expire(d, now)
            if sum(1 for r in d["requests"] if r["state"] in ("queued", "claimed")) >= MAX_QUEUED:
                raise CourierError(429, f"{MAX_QUEUED} fetches already wait; let your computer catch up")
            r = {"id": secrets.token_hex(6), "url": f"file:{name}", "by": by if by in ("console", "reasoner") else "console",
                 "created": now, "state": "queued", "courier": None, "claimed_at": None, "done_at": None,
                 "error": None, "result": None,
                 "file": {"card": card["id"], "name": name, "size": int(card["size"]), "mtime": int(card["mtime"]),
                          "hash": card.get("hash", "")}}
            d["requests"].append(r)
            self._save(d)
        return dict(r)

    def claim(self, key: str, version: str = "") -> dict | None:
        """A courier's poll: it checks in, and takes the oldest waiting fetch, one at a time (a fetch it
        already holds comes back again, so a restarted courier picks up where it was)."""
        now = time.time()
        with self._lock:
            d = self._load()
            c = self._courier(d, key)
            c["last_seen"] = now
            if version:
                c["version"] = re.sub(r"[^A-Za-z0-9./_-]", "", version)[:40]
            self._expire(d, now)
            mine = next((r for r in d["requests"] if r["state"] == "claimed" and r.get("courier") == c["id"]), None)
            if mine is None:
                mine = next((r for r in d["requests"] if r["state"] == "queued"), None)
                if mine is not None:
                    mine.update(state="claimed", courier=c["id"], claimed_at=now)
            self._save(d)
            return dict(mine) if mine else None

    def _held(self, d: dict, key: str, rid: str) -> dict:
        c = self._courier(d, key)
        r = next((r for r in d["requests"] if r["id"] == rid), None)
        if r is None or r["state"] != "claimed" or r.get("courier") != c["id"]:
            raise CourierError(409, "this courier does not hold that fetch (expired, or taken back)")
        return r

    def check_held(self, key: str, rid: str) -> dict:
        with self._lock:
            d = self._load()
            self._expire(d, time.time())
            return dict(self._held(d, key, rid))

    def done(self, key: str, rid: str, result: dict) -> dict:
        now = time.time()
        with self._lock:
            d = self._load()
            r = self._held(d, key, rid)
            r.update(state="done", done_at=now, result=result)
            self._courier(d, key)["last_seen"] = now
            self._save(d)
            return dict(r)

    def fail(self, key: str, rid: str, error: str, tried: str = "") -> dict:
        now = time.time()
        with self._lock:
            d = self._load()
            r = self._held(d, key, rid)
            r.update(state="failed", done_at=now, error=(error or "the fetch failed")[-600:], tried=(tried or "")[:80])
            self._courier(d, key)["last_seen"] = now
            self._save(d)
            return dict(r)

    def status(self) -> dict:
        now = time.time()
        with self._lock:
            d = self._load()
            self._expire(d, now)
            self._save(d)
        live = [c for c in d["couriers"].values() if not c.get("revoked")]
        seen = max((c["last_seen"] for c in live), default=0)
        checked_in = bool(live) and now - seen <= FRESH
        out = []
        for r in reversed(d["requests"][-20:]):
            out.append(public_request(r, bool(live), checked_in))
        return {"installed": bool(live), "checked_in": checked_in, "last_seen": int(seen) if seen else None,
                "couriers": [{"id": c["id"], "os": c["os"], "label": c["label"], "created": int(c["created"]),
                              "last_seen": int(c["last_seen"]), "version": c.get("version", "")} for c in live],
                "pair_open": any(not p.get("used") and now <= p["expires"] for p in d["pairs"].values()),
                "requests": out, "poll_seconds": POLL_SECONDS, "max_bytes": MAX_BYTES}

    def get(self, rid: str) -> dict | None:
        status = self.status()
        return next((r for r in status["requests"] if r["id"] == rid), None)


def public_request(r: dict, installed: bool, checked_in: bool) -> dict:
    """One fetch for the console and the reasoner, with the plain sentence of where it stands."""
    st = r["state"]
    if st == "queued":
        say = ("no courier on your computer yet: install it once with the line" if not installed
               else "waiting for your computer" if checked_in else BOT_SAY)
    elif st == "claimed":
        say = "your computer is fetching it"
    elif st == "done" and r.get("file"):
        res = r.get("result") or {}
        say = f"on your brain: {res.get('where', '')}" + ("" if res.get("match", True) else " (its hash differs from the card: the file changed)")
    elif st == "done":
        res = r.get("result") or {}
        say = f"in your music inbox: {res.get('where', '')}. {(res.get('card') or {}).get('verdict', '')}".strip()
    elif st == "expired":
        say = f"expired after an hour: {BOT_SAY}"
    else:
        err = r.get("error") or "no reason given"
        if re.search(r"not a bot|sign in to confirm|sign in to view|login required", err, re.I):
            tried = r.get("tried") or "none"
            say = ("failed: the site asked for a sign-in, and no browser on your computer had one it took (browsers tried: "
                   f"{tried}). Sign in to the site in Chrome, Firefox or Brave on that computer, then press again.")
        else:
            say = f"failed: {err[-300:]}"
    return {"id": r["id"], "url": r["url"], "state": st, "by": r.get("by"), "created": int(r["created"]),
            "done_at": int(r["done_at"]) if r.get("done_at") else None, "say": say,
            "result": r.get("result"), "error": r.get("error"), "tried": r.get("tried"),
            "file": r.get("file")}


# ── the quality card ────────────────────────────────────────────────

LOSSLESS = ("flac", "alac", "pcm", "wav", "aiff")
CODEC_NAMES = {"opus": "Opus", "mp3": "MP3", "vorbis": "Vorbis", "aac": "AAC", "mp4a": "AAC", "flac": "FLAC",
               "alac": "ALAC", "pcm": "PCM", "wav": "PCM", "aiff": "PCM", "ac-3": "AC-3", "ec-3": "E-AC-3"}


def _num(x):
    try:
        v = float(x)
        return v if v == v and v > 0 else None
    except (TypeError, ValueError):
        return None


def codec_name(acodec: str, ext: str) -> str:
    a = (acodec or "").lower()
    if not a or a in ("none", "unknown"):
        a = {"mp3": "mp3", "flac": "flac", "wav": "pcm", "opus": "opus", "ogg": "vorbis", "m4a": "aac", "aac": "aac",
             "aif": "pcm", "aiff": "pcm"}.get((ext or "").lower(), "")
    for k, v in CODEC_NAMES.items():
        if a.startswith(k):
            return v
    return a.upper() or "unknown codec"


CDJ_CODECS = ("MP3", "AAC", "PCM", "FLAC", "ALAC")
CDJ_EXTS = ("mp3", "m4a", "aac", "wav", "aif", "aiff", "flac")


def cdj_playable(codec: str, ext: str) -> bool:
    """Pioneer CDJs and rekordbox play MP3, AAC (m4a), WAV, AIFF and FLAC; not Opus, Vorbis or WebM."""
    return codec in CDJ_CODECS and ext in CDJ_EXTS


def verdict(codec: str, kbps, has_video: bool = False, ext: str = "") -> str:
    """The plain sentence on the card, so nobody plays a low-bitrate rip thinking it is a master."""
    low = codec.lower()
    if any(low.startswith(x) for x in LOSSLESS):
        v = f"lossless {codec}: fine to play out and to work from (still a copy of what the site holds, check it is not an upsampled rip)"
    elif kbps is None:
        v = f"stream copy, {codec}, bitrate unknown: treat it as a preview, not a master"
    elif kbps >= 256:
        v = f"stream copy, {codec} {round(kbps)} kbps: fine to play out and practise, not a master"
    elif kbps >= 96:
        v = f"stream copy, {codec} {round(kbps)} kbps: fine to practise and preview, not a master"
    else:
        v = f"stream copy, {codec} {round(kbps)} kbps: low, a preview only, not for playing out"
    if has_video:
        v += "; the file carries video too (the source offered no audio-only stream)"
    if ext and not cdj_playable(codec, ext):
        v += f"; not playable on CDJs or in rekordbox ({codec} in .{ext})"
    if not any(low.startswith(x) for x in LOSSLESS) and kbps is not None and kbps < 256:
        v += "; a WAV or 320 MP3 made from it would only be bigger, not better"
    return v


def card(info: dict, ext: str, size: int, sha: str, url: str, where: str, cookies: str = "") -> dict:
    """The quality card beside the file (<file>.card.json), from yt-dlp's own facts."""
    i = info if isinstance(info, dict) else {}
    codec = codec_name(str(i.get("acodec") or ""), ext)
    kbps = _num(i.get("abr"))
    dur = _num(i.get("duration"))
    hdr = i.get("_from_header") or []
    if kbps is None and dur and codec.lower() not in ("flac", "pcm", "alac"):
        kbps = round(size * 8 / dur / 1000, 1)   # measured from the file, said as such below
        bfrom = "file size"
    else:
        bfrom = "file header" if "abr" in hdr else "source"
    vc = str(i.get("vcodec") or "none").lower()
    has_video = vc not in ("none", "", "null") and ext not in ("mp3", "opus", "m4a", "flac", "wav", "ogg", "aac")
    sr = _num(i.get("asr"))

    def s(k, n=300):
        v = i.get(k)
        return str(v)[:n] if v not in (None, "", "NA") else None
    return {
        "source_url": s("webpage_url", MAX_URL) or url, "asked_url": url,
        "title": s("title"), "artist": s("artist") or s("uploader"), "uploader": s("uploader"),
        "codec": codec, "bitrate_kbps": round(kbps, 1) if kbps else None, "bitrate_from": bfrom if kbps else None,
        "bits": i.get("bits") if isinstance(i.get("bits"), int) else None,
        "channels": i.get("audio_channels") if isinstance(i.get("audio_channels"), int) else None,
        "facts_from_file_header": hdr or None,
        "sample_rate": int(sr) if sr else None, "container": ext, "duration": round(dur, 2) if dur else None,
        "bytes": size, "sha256": sha, "fetched_on": "member's computer", "cookies_from": cookies or None,
        "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "file": where,
        "cdj_playable": cdj_playable(codec, ext),
        "verdict": verdict(codec, kbps, has_video, ext),
    }


# ── what the file's own header says (a direct link carries no facts from the site) ──
_MP3_BR = {1: [0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 0],
           2: [0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160, 0]}
_MP3_SR = {3: [44100, 48000, 32000], 2: [22050, 24000, 16000], 0: [11025, 12000, 8000]}
HEAD_BYTES = 2 * 1024 ** 2


def sniff(head: bytes, ext: str, size: int = 0) -> dict:
    """Codec, bitrate, sample rate and length from the first bytes of an MP3, WAV or FLAC file (no ffmpeg on
    either side). Only what the header states; {} for anything else or a header it cannot read."""
    try:
        if ext == "mp3":
            i = 0
            if head[:3] == b"ID3" and len(head) >= 10:
                i = 10 + ((head[6] & 0x7F) << 21 | (head[7] & 0x7F) << 14 | (head[8] & 0x7F) << 7 | (head[9] & 0x7F))
            end = min(len(head) - 4, i + 64 * 1024)
            while i < end:
                if head[i] == 0xFF and (head[i + 1] & 0xE0) == 0xE0:
                    ver, layer = (head[i + 1] >> 3) & 3, (head[i + 1] >> 1) & 3
                    bri, sri = head[i + 2] >> 4, (head[i + 2] >> 2) & 3
                    if ver != 1 and layer == 1 and bri not in (0, 15) and sri != 3:
                        sr = _MP3_SR[ver][sri]
                        br = _MP3_BR[1 if ver == 3 else 2][bri]
                        out = {"acodec": "mp3", "asr": sr, "audio_channels": 1 if (head[i + 3] >> 6) == 3 else 2}
                        win = head[i:i + 200]
                        tag = max(win.find(b"Xing"), win.find(b"Info"), win.find(b"VBRI"))
                        if tag >= 0 and win[tag:tag + 4] in (b"Xing", b"Info"):
                            p = i + tag
                            flags = int.from_bytes(head[p + 4:p + 8], "big")
                            if flags & 1:
                                frames = int.from_bytes(head[p + 8:p + 12], "big")
                                out["duration"] = frames * (1152 if ver == 3 else 576) / sr
                            if win[tag:tag + 4] == b"Info":
                                out["abr"] = br
                        elif tag < 0:
                            out["abr"] = br              # no VBR tag: constant bitrate
                            if size:
                                out["duration"] = (size - i) * 8 / (br * 1000)
                        return out
                i += 1
        elif ext == "wav" and head[:4] == b"RIFF" and head[8:12] == b"WAVE":
            p = head.find(b"fmt ", 12)
            if p > 0:
                ch = int.from_bytes(head[p + 10:p + 12], "little")
                sr = int.from_bytes(head[p + 12:p + 16], "little")
                byte_rate = int.from_bytes(head[p + 16:p + 20], "little")
                bits = int.from_bytes(head[p + 22:p + 24], "little")
                out = {"acodec": "pcm", "asr": sr, "audio_channels": ch, "bits": bits, "abr": byte_rate * 8 / 1000}
                if byte_rate and size:
                    out["duration"] = size / byte_rate
                return out
        elif ext == "flac" and head[:4] == b"fLaC":
            b = head[18:26]
            sr = (b[0] << 12) | (b[1] << 4) | (b[2] >> 4)
            ch = ((b[2] >> 1) & 7) + 1
            bits = (((b[2] & 1) << 4) | (b[3] >> 4)) + 1
            total = ((b[3] & 0x0F) << 32) | int.from_bytes(b[4:8], "big")
            out = {"acodec": "flac", "asr": sr, "audio_channels": ch, "bits": bits}
            if sr and total:
                out["duration"] = total / sr
            return out
    except (IndexError, ValueError, KeyError, ZeroDivisionError):
        return {}
    return {}


def merge_facts(site: dict, header: dict) -> dict:
    """yt-dlp's facts first; the file's header fills only what the site did not say (and is named so)."""
    out = dict(site or {})
    filled = []
    for k, v in (header or {}).items():
        if out.get(k) in (None, "", "NA", "none") or (k == "acodec" and str(out.get(k)).lower() in ("none", "unknown")):
            out[k] = v
            filled.append(k)
    if filled:
        out["_from_header"] = filled
    return out


def parse_info(text: str) -> dict:
    """yt-dlp's printed facts (one JSON object, the courier sends it as it came); {} when unreadable."""
    t = (text or "").strip()
    if len(t) > 64 * 1024:
        return {}
    for line in reversed(t.splitlines()):
        line = line.strip()
        if line.startswith("{"):
            try:
                v = json.loads(line)
                return v if isinstance(v, dict) else {}
            except ValueError:
                continue
    return {}


def lines_next(r: dict | None) -> str:
    """GET /music/courier/c/next?form=lines for the shell courier: 'none', or 'fetch<TAB>id<TAB>url'."""
    if not r:
        return f"none\npoll {POLL_SECONDS}\n"
    f = r.get("file")
    if f:  # FIRST-RUN-2: 'file<TAB>id<TAB>size<TAB>mtime<TAB>name' (the name last: it may hold spaces)
        return f"file\t{r['id']}\t{f['size']}\t{f['mtime']}\t{f['name']}\npoll {POLL_SECONDS}\n"
    return f"fetch\t{r['id']}\t{r['url']}\npoll {POLL_SECONDS}\n"


# ── the courier script ──────────────────────────────────────────────

TEMPLATE = Path(__file__).resolve().parent.parent / "scripts" / "import" / "courier.sh"


def render(base: str) -> str:
    text = TEMPLATE.read_text(encoding="utf-8")
    text = text.replace("@@BASE@@", base).replace("@@MAX_BYTES@@", str(MAX_BYTES)).replace("@@POLL@@", str(POLL_SECONDS))
    left = re.findall(r"@@[A-Z_]+@@", text)
    if left:
        raise ValueError(f"unfilled: {left}")
    return text


def install_line(base: str, code: str) -> str:
    return f"curl -fsSL {base}/laptop/courier.sh | bash -s -- {code}"


