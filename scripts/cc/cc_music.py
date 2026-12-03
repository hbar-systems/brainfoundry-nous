"""cc_music: the music door, Treblo generation through the bridge (MUSIC-DOOR-1, 2026-12-03).

Imported by cc-bridge.py (same directory). Standard library only.

hbar 2026-12-03: "we select the music too so we need the music generation API too". The Treblo key lives in
the bridge's environment only; the hands never hold it (cc-bridge.py _hands_env). The hands ask the bridge:

    POST /cc/music/balance    free, no card: the credit balance
    POST /cc/music/generate   PAID: name, prompt, tags, bpm, instrumental, num_songs, seed, register
    POST /cc/music/fetch      free, no card: an earlier task's WAVs again (a poll that died)

A generation raises a card first (the bridge's box card, tool "music_generate": never remembered, never
judged, never reused, never auto). The card shows the request and the price in credits beside the balance.
Nothing is sent to Treblo before the person's Allow. After it, the bridge submits, polls, downloads the
WAVs into <hands>/out/<date>/music-gen/<name>/ (group-readable), writes run.json there and one line per
run in <bridge state>/music-door.jsonl, and answers with the paths.

Facts carried over from the ableton.systems plugin (treblo.py, measured September 2026): v2 generations,
bpm always pinned, an invalid tag is a 422, status is a bare string, CDN files die after 168 h (download at
once, WAV only), about 100 credits for one song and 150 for two.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

API = os.environ.get("CC_TREBLO_API", "").strip() or "https://api.treblo.com/v1"
KEY_NAMES = ("TREBLO_API_KEY", "SONAUTO_API_KEY")
PRICE = {1: 100, 2: 150}        # credits per generation by num_songs (measured, treblo.py PAID_NOTE)
POLL_EVERY = 15.0
POLL_TIMEOUT = int(os.environ.get("CC_MUSIC_TIMEOUT", "1800"))
PROMPT_MAX = 3000
TAGS_MAX = 12
CARD_PROMPT = 300               # characters of the prompt on the card line; the whole prompt rides as "full"
LEDGER_NAME = "music-door.jsonl"


def key(env=None) -> str:
    env = os.environ if env is None else env
    for n in KEY_NAMES:
        v = (env.get(n) or "").strip()
        if v:
            return v
    return ""


def _scrub(text: str, k: str) -> str:
    text = str(text or "")
    return text.replace(k, "[key]") if k else text


def http(method: str, path: str, body=None, k: str = "", timeout: float = 120):
    """One Treblo call. Returns parsed JSON (or the bare text). Raises RuntimeError with the status, never the key."""
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(API + path, data=data, method=method,
                                 headers={"Authorization": f"Bearer {k}", "Content-Type": "application/json",
                                          "User-Agent": "brainfoundry-music-door/1"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:400]
        raise RuntimeError(_scrub(f"Treblo {method} {path} -> {e.code}: {detail}", k))
    except (urllib.error.URLError, OSError) as e:
        raise RuntimeError(_scrub(f"Treblo {method} {path} unreachable: {e}", k))
    try:
        return json.loads(raw)
    except ValueError:
        return raw.strip().strip('"')


def download(url: str, dst: Path, timeout: float = 600) -> None:
    if not str(url).startswith("https://"):
        raise RuntimeError("Treblo answered a file link that is not https")
    tmp = dst.with_suffix(dst.suffix + ".part")
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "brainfoundry-music-door/1"}),
                                timeout=timeout) as r, open(tmp, "wb") as fh:
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            fh.write(chunk)
    os.chmod(tmp, 0o664)
    tmp.rename(dst)


def slug(s: str, n: int = 48) -> str:
    s = re.sub(r"[^A-Za-z0-9._-]+", "-", str(s or "")).strip("-.")
    return s[:n]


def price(num_songs: int) -> int:
    return PRICE.get(int(num_songs), 100 + 50 * (int(num_songs) - 1))


def clean(body: dict) -> tuple[dict | None, str]:
    """The request as the door accepts it, or (None, why). Pure; tested."""
    b = body if isinstance(body, dict) else {}
    name = slug(b.get("name"))
    if not name:
        return None, "need a name (letters, digits, - _ .)"
    prompt = str(b.get("prompt") or "").strip()
    if not prompt or len(prompt) > PROMPT_MAX or "\x00" in prompt:
        return None, f"need a prompt of 1 to {PROMPT_MAX} characters"
    tags = b.get("tags") or []
    if isinstance(tags, str):
        try:
            tags = json.loads(tags) if tags.strip().startswith("[") else [t.strip() for t in tags.split(",")]
        except ValueError:
            return None, "tags: a list of words from Treblo's tag list"
    if not isinstance(tags, list) or len(tags) > TAGS_MAX or not all(isinstance(t, str) and 0 < len(t.strip()) <= 40 for t in tags):
        return None, f"tags: a list of at most {TAGS_MAX} words from Treblo's tag list"
    try:
        bpm = int(b.get("bpm"))
        seed = int(b.get("seed") if b.get("seed") is not None else 42)
        num = int(b.get("num_songs") if b.get("num_songs") is not None else 2)
    except (TypeError, ValueError):
        return None, "need bpm as a whole number (always pin the tempo); seed and num_songs whole numbers"
    if not 40 <= bpm <= 240:
        return None, "bpm between 40 and 240"
    if num not in (1, 2):
        return None, "num_songs is 1 or 2"
    if not 0 <= seed < 2 ** 31:
        return None, "seed between 0 and 2147483647"
    inst = b.get("instrumental", True)
    inst = inst if isinstance(inst, bool) else str(inst).strip().lower() not in ("0", "false", "no", "off")
    reg = str(b.get("register") or "").strip()[:60] or None
    try:
        strength = float(b.get("prompt_strength") if b.get("prompt_strength") is not None else 2.2)
    except (TypeError, ValueError):
        return None, "prompt_strength is a number"
    if not 0 <= strength <= 5:
        return None, "prompt_strength between 0 and 5"
    return {"name": name, "prompt": prompt, "tags": [t.strip() for t in tags], "bpm": bpm, "seed": seed,
            "num_songs": num, "instrumental": inst, "register": reg, "prompt_strength": strength}, ""


def styled(prompt: str, register: str | None, style_path: Path | None) -> str:
    """The prompt with the owner's register block and negatives appended, as the plugin's style.append_style."""
    if not register:
        return prompt
    if style_path is None or not Path(style_path).is_file():
        raise ValueError(f"register {register!r} named but no style file is readable by the bridge ({style_path})")
    d = json.loads(Path(style_path).read_text())
    regs = d.get("registers") or {}
    if register not in regs:
        raise ValueError(f"unknown register {register!r}; known: {sorted(regs)}")
    block = str((regs[register] or {}).get("block") or "").strip()
    if not block:
        raise ValueError(f"register {register!r} has an empty block")
    neg = str(d.get("negative") or "").strip()
    return prompt.rstrip().rstrip(",") + ". " + block + ((" " + neg + ".") if neg else "")


def summary(req: dict, cost: int, bal) -> str:
    """The card line: what will be made and what it costs, before anything is spent."""
    p = req["prompt"]
    cut = p if len(p) <= CARD_PROMPT else p[:CARD_PROMPT] + f" ... [CUT: {CARD_PROMPT} of {len(p)} characters; full prompt below]"
    have = f"; balance {bal}" if isinstance(bal, (int, float)) else ""
    return (f"generate music, PAID about {cost} Treblo credits{have}: \"{req['name']}\", {req['num_songs']} song"
            f"{'s' if req['num_songs'] != 1 else ''} at {req['bpm']} bpm, "
            f"{'instrumental' if req['instrumental'] else 'with vocals'}, seed {req['seed']}"
            + (f", register {req['register']}" if req.get("register") else "")
            + f", tags {', '.join(req['tags']) or 'none'}; prompt: {cut}")


def balance_value(raw):
    """Treblo's balance answer as a number when it is one (it has answered a bare number and an object)."""
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return raw
    if isinstance(raw, dict):
        for k in ("num_credits", "credits", "balance", "remaining"):
            v = raw.get(k)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                return v
    try:
        return float(str(raw).strip())
    except (TypeError, ValueError):
        return None


def out_dir(out_root: Path, name: str, today: str | None = None) -> Path:
    """<out>/<date>/music-gen/<name>/, or <name>_02 ... when that exists. Group-writable, never overwritten."""
    today = today or time.strftime("%Y-%m-%d", time.gmtime())
    base = Path(out_root) / today / "music-gen"
    base.mkdir(parents=True, exist_ok=True)
    for p in (base.parent, base):
        try:
            os.chmod(p, 0o2775)
        except OSError:
            pass
    for i in range(1, 1000):
        d = base / (name if i == 1 else f"{name}_{i:02d}")
        try:
            d.mkdir()
        except FileExistsError:
            continue
        os.chmod(d, 0o2775)
        return d
    raise RuntimeError("too many runs under this name today")


def _write(path: Path, obj) -> None:
    path.write_text(json.dumps(obj, indent=1, ensure_ascii=False, default=str))
    os.chmod(path, 0o664)


def ledger(state_dir: Path, row: dict) -> None:
    """One line per run, append only. Never raises."""
    try:
        Path(state_dir).mkdir(mode=0o700, parents=True, exist_ok=True)
        with open(Path(state_dir) / LEDGER_NAME, "a") as f:
            f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
    except Exception:
        pass


def status_of(st) -> str:
    return st if isinstance(st, str) else (str(st.get("status")) if isinstance(st, dict) else str(st))


def poll_and_fetch(task_id: str, d: Path, name: str, k: str, api=None, fetch=None, sleep=time.sleep,
                   timeout_s: int = POLL_TIMEOUT, every: float = POLL_EVERY) -> dict:
    """Poll one task to SUCCESS or FAILURE and download its WAVs into d. Returns {"status", "files", "error"}."""
    api = api or http
    fetch = fetch or download
    t0, last_err, st = time.time(), "", ""
    while time.time() - t0 < timeout_s:
        try:
            st = status_of(api("GET", f"/generations/status/{task_id}", None, k))
        except RuntimeError as e:
            last_err = str(e)          # a status blip: keep polling
            st = ""
        if st in ("SUCCESS", "FAILURE"):
            break
        sleep(every)
    if st != "SUCCESS":
        return {"status": st or "TIMEOUT", "files": [],
                "error": last_err or ("Treblo said FAILURE" if st == "FAILURE" else f"no SUCCESS within {timeout_s} s; fetch it later with the task id")}
    g = api("GET", f"/generations/{task_id}", None, k)
    urls = g.get("song_paths", []) if isinstance(g, dict) else []
    files = []
    for i, u in enumerate(urls):
        dst = d / f"{name}_t{i + 1}.wav"
        if not dst.exists():
            fetch(u, dst)
        files.append(str(dst))
    return {"status": "SUCCESS", "files": files, "error": "" if files else "Treblo answered SUCCESS with no files"}


class Door:
    """The bridge's music door. Everything outside is injected so the tests run with no network and no key."""

    def __init__(self, out_root: Path, state_dir: Path, style_path: Path | None, ask, env=None, api=None, fetch=None,
                 sleep=time.sleep, spend=None, timeout_s: int = POLL_TIMEOUT):
        self.out_root, self.state_dir, self.style_path = Path(out_root), Path(state_dir), style_path
        self.ask, self.env = ask, env
        self.api, self.fetch, self.sleep, self.spend = api or http, fetch or download, sleep, spend
        self.timeout_s = timeout_s

    def _key(self) -> str:
        return key(self.env)

    def balance(self) -> tuple[int, dict]:
        k = self._key()
        if not k:
            return 409, {"ok": False, "error": "no Treblo key on the bridge (TREBLO_API_KEY in its env file)"}
        try:
            raw = self.api("GET", "/credits/balance", None, k)
        except RuntimeError as e:
            return 502, {"ok": False, "error": str(e)}
        return 200, {"ok": True, "balance": balance_value(raw), "raw": raw if not isinstance(raw, (dict, list)) or len(json.dumps(raw)) < 600 else None}

    def fetch_task(self, body: dict) -> tuple[int, dict]:
        """Free: an existing task's WAVs again (a poll that died). No card: nothing is spent."""
        k = self._key()
        if not k:
            return 409, {"ok": False, "error": "no Treblo key on the bridge (TREBLO_API_KEY in its env file)"}
        tid = str((body or {}).get("task_id") or "").strip()
        name = slug((body or {}).get("name") or "") or "fetch"
        if not re.fullmatch(r"[A-Za-z0-9-]{8,80}", tid):
            return 400, {"ok": False, "error": "need a task_id"}
        d = out_dir(self.out_root, name)
        r = poll_and_fetch(tid, d, name, k, self.api, self.fetch, self.sleep, self.timeout_s)
        _write(d / "run.json", {"task_id": tid, "fetched": True, **r})
        return (200 if r["status"] == "SUCCESS" else 502), {"ok": r["status"] == "SUCCESS", "task_id": tid, "dir": str(d), **r}

    def generate(self, body: dict) -> tuple[int, dict]:
        k = self._key()
        if not k:
            return 409, {"ok": False, "error": "no Treblo key on the bridge (TREBLO_API_KEY in its env file)"}
        req, why = clean(body)
        if req is None:
            return 400, {"ok": False, "error": why}
        try:
            req["prompt"] = styled(req["prompt"], req["register"], self.style_path)
        except (ValueError, OSError) as e:
            return 400, {"ok": False, "error": str(e)}
        cost = price(req["num_songs"])
        bal = None
        try:
            bal = balance_value(self.api("GET", "/credits/balance", None, k))
        except RuntimeError:
            pass                       # the card says the balance is unknown; Treblo still refuses an empty account
        if isinstance(bal, (int, float)) and bal < cost:
            return 402, {"ok": False, "error": f"Treblo balance {bal} is under the price of about {cost} credits; nothing was asked or spent",
                         "balance": bal, "price": cost}
        card = {**req, "price_credits": cost, "balance": bal, "summary": summary(req, cost, bal)}
        d = self.ask("music_generate", card, None, str((body or {}).get("run") or "") or None)
        if d.get("behavior") != "allow":
            ledger(self.state_dir, {"date": _iso(), "name": req["name"], "decided": "no", "why": d.get("message") or "",
                                    "price": cost, "balance": bal})
            return 403, {"ok": False, "error": d.get("message") or "not allowed", "price": cost, "balance": bal}
        api_body = {"prompt": req["prompt"], "tags": req["tags"], "instrumental": req["instrumental"], "bpm": req["bpm"],
                    "seed": req["seed"], "num_songs": req["num_songs"], "output_format": "wav",
                    "prompt_strength": req["prompt_strength"]}
        t0 = time.time()
        try:
            r = self.api("POST", "/generations/v2", api_body, k)
            tid = str(r["task_id"]) if isinstance(r, dict) and r.get("task_id") else ""
            if not tid:
                raise RuntimeError(f"Treblo answered no task id: {str(r)[:200]}")
        except (RuntimeError, KeyError) as e:
            ledger(self.state_dir, {"date": _iso(), "name": req["name"], "decided": "allow", "status": "SUBMIT_FAILED",
                                    "error": str(e)[:300], "price": cost, "balance": bal})
            return 502, {"ok": False, "error": str(e), "price": cost, "balance": bal}
        out = out_dir(self.out_root, req["name"])
        _write(out / "run.json", {"task_id": tid, "body": api_body, "register": req["register"], "price_credits": cost,
                                  "balance_before": bal, "submitted": _iso()})
        res = poll_and_fetch(tid, out, req["name"], k, self.api, self.fetch, self.sleep, self.timeout_s)
        after = None
        try:
            after = balance_value(self.api("GET", "/credits/balance", None, k))
        except RuntimeError:
            pass
        spent = (bal - after) if isinstance(bal, (int, float)) and isinstance(after, (int, float)) else None
        run = {"task_id": tid, "body": api_body, "register": req["register"], "price_credits": cost, "balance_before": bal,
               "balance_after": after, "spent_credits": spent, "minutes": round((time.time() - t0) / 60, 1), **res}
        _write(out / "run.json", run)
        ledger(self.state_dir, {"date": _iso(), "name": req["name"], "decided": "allow", "task_id": tid, "status": res["status"],
                                "songs": req["num_songs"], "bpm": req["bpm"], "price": cost, "spent": spent,
                                "balance_after": after, "dir": str(out), "files": len(res["files"])})
        if self.spend:
            try:
                self.spend(f"music: {req['name']} ({req['num_songs']} songs, {spent if spent is not None else cost} Treblo credits)",
                           "Treblo", run["minutes"])
            except Exception:
                pass
        ok = res["status"] == "SUCCESS" and bool(res["files"])
        return (200 if ok else 502), {"ok": ok, "task_id": tid, "dir": str(out), "files": res["files"], "status": res["status"],
                                      "error": res["error"], "price": cost, "spent": spent, "balance": after}


def _iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
