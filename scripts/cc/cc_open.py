"""Pick a model, anywhere (MODELS-1, 2026-12-22): open models in the selector, the start card, and the plain line
that replaces a CLI's "issue with the selected model" error.

hbar 2026-12-21, verbatim: "what about the open source I want to see open source available for ease of switching to
various models ... the selection should have a pop-up that says would you like to spin up a server with quick small
card with the conditions and if persons presses, 'da' ; oh, it says issue with the selected model alone it may not
exist.. also there shouldn't be more text presented in the telegram like -- model to pick a different model, but I
don't know how to write the model. I should be able to see what are the options what I should type."

The open models a brain offers are the box owner's, never the template's: a JSON file on the box (CC_OPEN_MODELS, else
<CC_WORLD_DIR>/ops/cc/open-models.json, else ~/.cc-bridge/open-models.json). The template ships the shape only
(docs/open-models.example.json) with no prices in it. Only Apache-2.0 and MIT models are listed; any
other licence in the file is dropped with a line in the bridge log.

    {"idle_minutes": 20,
     "data": "<one line: where the person's data stays>",          (optional; a default line is used)
     "models": [{"id": "gpt-oss-120b",             served name, what the Local seat is asked for
                 "label": "gpt-oss 120B",
                 "licence": "Apache-2.0",
                 "line": "<what it is for>",
                 "profile": "seat",                 scripts/gpu/profiles/<profile>.env (gpu.sh up <profile>)
                 "pull": "openai/gpt-oss-120b",     (optional) gpu.sh --model; "served" (optional) gpu.sh --served
                 "gpu": "1x H100 80GB",             what starts, in words
                 "usd_per_hour": 4.39,              the box's own measured or read price
                 "price_from": "RunPod secure, measured 2026-11-29",
                 "start_minutes": 15, "cap_minutes": 240}]}

Pure helpers; the bridge runs gpu.sh as the hands user, keeps the sitting, and stops it (cc-bridge.py, OPEN SITTING).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

LICENCES = {"apache-2.0": "Apache 2.0", "apache 2.0": "Apache 2.0", "apache2": "Apache 2.0", "apache-2": "Apache 2.0",
            "mit": "MIT"}
PROFILE_OK = re.compile(r"^[a-z][a-z0-9-]{0,30}$")
ID_OK = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/\-]{0,79}$")   # the same shape cc_seats.MODEL_OK lets reach a command line
IDLE_DEFAULT = 20
CAP_DEFAULT = 120
DATA_DEFAULT = ("Your memory and files stay on this box. Only the messages of this thread go to the GPU, through an "
                "encrypted tunnel from this box; nothing is kept there after it stops.")
WORLD_FILE_REL = "ops/cc/open-models.json"

# The one line a person sees when a CLI says the model it was given is not one it can run (every surface).
NOT_AVAILABLE = "That model is not available on this seat."
# The CLIs' own words (cc_seats.REFUSALS has the patterns that name the model); here the shapes whose model may be missing
# or garbled, so the raw text never reaches a person. "Run --model to pick a different model" is the Claude CLI's.
RAW_ERROR = re.compile(r"issue with the selected model|may not exist or you may not have access|"
                       r"--model to pick a different model|model[_ ]not[_ ]found|model is not supported when using Codex",
                       re.IGNORECASE)


def config_path(environ: dict, state_dir: Path) -> Path | None:
    """The box's open-model file: CC_OPEN_MODELS, else the owner's world file, else the bridge's state folder."""
    p = (environ.get("CC_OPEN_MODELS") or "").strip()
    if p:
        return Path(p)
    wd = (environ.get("CC_WORLD_DIR") or "").strip()
    if wd and (Path(wd) / WORLD_FILE_REL).is_file():
        return Path(wd) / WORLD_FILE_REL
    f = Path(state_dir) / "open-models.json"
    return f if f.is_file() else None


def licence(s) -> str | None:
    """'Apache 2.0' or 'MIT' for a licence string that is one of them, else None."""
    return LICENCES.get(str(s or "").strip().lower())


def _num(v, lo: float, hi: float):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if lo <= x <= hi else None


def load(path: Path | None) -> dict:
    """{"models": [...], "idle_minutes", "data", "dropped": [(id, why)]}; an unreadable or missing file is no models."""
    out = {"models": [], "idle_minutes": IDLE_DEFAULT, "data": DATA_DEFAULT, "dropped": []}
    if not path:
        return out
    try:
        d = json.loads(Path(path).read_text())
    except (OSError, ValueError):
        out["dropped"].append(("(file)", "not readable JSON"))
        return out
    if not isinstance(d, dict):
        return out
    idle = _num(d.get("idle_minutes"), 1, 240)
    if idle is not None:
        out["idle_minutes"] = int(idle)
    if isinstance(d.get("data"), str) and d["data"].strip():
        out["data"] = d["data"].strip()[:300]
    seen = set()
    for m in d.get("models") or []:
        if not isinstance(m, dict):
            continue
        mid = str(m.get("id") or "").strip()
        if not ID_OK.match(mid) or mid in seen:
            out["dropped"].append((mid or "(no id)", "not a model name"))
            continue
        lic = licence(m.get("licence") or m.get("license"))
        if not lic:
            out["dropped"].append((mid, f"licence {m.get('licence') or m.get('license') or 'missing'} is not Apache 2.0 or MIT"))
            continue
        prof = str(m.get("profile") or "").strip()
        if not PROFILE_OK.match(prof):
            out["dropped"].append((mid, "no GPU profile"))
            continue
        pull = str(m.get("pull") or "").strip()
        served = str(m.get("served") or "").strip()
        if (pull and not ID_OK.match(pull)) or (served and not ID_OK.match(served)):
            out["dropped"].append((mid, "pull or served is not a model name"))
            continue
        seen.add(mid)
        out["models"].append({
            "id": mid, "label": str(m.get("label") or mid)[:40], "licence": lic, "line": str(m.get("line") or "")[:120],
            "profile": prof, "pull": pull, "served": served, "gpu": str(m.get("gpu") or "a rented GPU")[:60],
            "usd_per_hour": _num(m.get("usd_per_hour"), 0, 500), "price_from": str(m.get("price_from") or "")[:80],
            "start_minutes": int(_num(m.get("start_minutes"), 1, 120) or 10),
            "cap_minutes": int(_num(m.get("cap_minutes"), 5, 240) or CAP_DEFAULT),
        })
    return out


def find(conf: dict, mid: str) -> dict | None:
    return next((m for m in conf.get("models") or [] if m["id"] == mid), None)


def listing(conf: dict, served: set, sitting: dict | None) -> list[dict]:
    """The open models for the selector: each with `served` (the Local seat answers with it now: one press switches)
    or `state` of the sitting that is starting it."""
    out = []
    sit = sitting or {}
    for m in conf.get("models") or []:
        row = {k: m[k] for k in ("id", "label", "licence", "line", "gpu", "usd_per_hour", "start_minutes", "cap_minutes")}
        row["served"] = m["id"] in served
        if sit.get("id") == m["id"] and sit.get("state") in ("starting", "up"):
            row["sitting"] = sit.get("state")
        out.append(row)
    return out


def card(m: dict, conf: dict, can_start: bool, why: str = "", busy: dict | None = None) -> dict:
    """The small card shown before anything starts: what starts, the price per hour, how it stops, where the data
    stays, and whether the Da press can start it here (`why` when it cannot)."""
    idle = int(conf.get("idle_minutes") or IDLE_DEFAULT)
    price = m.get("usd_per_hour")
    out = {
        "id": m["id"], "label": m["label"], "licence": m["licence"],
        "title": f"Start {m['label']} on a GPU?",
        "starts": f"{m['gpu']}, rented for this sitting; ready in about {m['start_minutes']} min",
        "price": (f"about USD {price:.2f} per hour" if price is not None else "price not set on this box")
                 + (f" ({m['price_from']})" if m.get("price_from") and price is not None else ""),
        "stops": f"stops itself after {idle} idle minutes, at {m['cap_minutes']} min at the latest, or when you press stop",
        "data": conf.get("data") or DATA_DEFAULT,
        "can_start": bool(can_start), "yes": "Da, start it", "no": "No",
    }
    if why:
        out["why"] = why
    if busy:
        out["busy"] = busy
    return out


def card_text(c: dict) -> str:
    """The card as a Telegram message (the buttons go with it)."""
    lines = [c["title"], "", f"What starts: {c['starts']}", f"Price: {c['price']}", f"Stops: {c['stops']}",
             f"Your data: {c['data']}", f"Licence: {c['licence']}"]
    if not c.get("can_start"):
        lines += ["", f"Cannot start here: {c.get('why') or 'not set up'}"]
    return "\n".join(lines)


# ---- the plain refusal (item 3) ----
def is_raw_model_error(text: str) -> bool:
    return bool(RAW_ERROR.search(text or ""))


def plain(text: str) -> str:
    """The reply a person sees: a CLI's model error is replaced by one plain line; anything else is unchanged."""
    return NOT_AVAILABLE if is_raw_model_error(text) else text


# ---- Telegram: the catalog as buttons (items 1 and 2) ----
SEAT_SHORT = {"claude": "Claude", "codex": "Codex", "local": "Open"}
PER_ROW = 2


def choices(cat: dict, open_rows: list[dict] | None, seat: str, model: str, limit: int = 24) -> list[dict]:
    """Every model a press can switch to, grouped: the signed-in seats (Claude, Codex, then a set-up Local seat), then
    the open models that start on a GPU. Each: {"kind": "model"|"open", "seat", "model", "text", "on"}. Faded and
    older models are left out (the page has them); the current one is marked."""
    out = []
    for s in cat.get("seats") or []:
        if not s.get("usable"):
            continue
        name = SEAT_SHORT.get(s["seat"], s["seat"])
        held = model if s["seat"] == seat else None
        rows = [m for m in s.get("models") or [] if m.get("usable", True) and not m.get("older")]
        if not rows:
            rows = [{"id": "", "label": "default", "default": True}]
        for m in rows:
            mid = "" if m.get("default") else m["id"]
            on = s["seat"] == seat and ((held or "") == mid or (held and held == m["id"]))
            out.append({"kind": "model", "seat": s["seat"], "model": mid, "on": bool(on),
                        "text": ("● " if on else "") + f"{name} · {m['label']}"})
    have = {(o["seat"], o["model"]) for o in out}
    for r in open_rows or []:
        if r.get("served"):
            if ("local", r["id"]) in have:
                continue
            on = seat == "local" and model == r["id"]
            out.append({"kind": "model", "seat": "local", "model": r["id"], "on": on,
                        "text": ("● " if on else "") + f"Open · {r['label']}"})
        else:
            tag = " (starting)" if r.get("sitting") == "starting" else " · GPU"
            out.append({"kind": "open", "seat": "local", "model": r["id"], "on": False, "text": f"Open · {r['label']}{tag}"})
    return out[:limit]


def keyboard(items: list[dict], token) -> dict:
    """Inline buttons, PER_ROW to a row; token(item) gives each button's short callback key (Telegram allows 64 bytes)."""
    rows, row = [], []
    for it in items:
        row.append({"text": it["text"][:60], "callback_data": token(it)})
        if len(row) == PER_ROW:
            rows.append(row); row = []
    if row:
        rows.append(row)
    return {"inline_keyboard": rows}


def _words(it: dict) -> str:
    return (it["text"].lstrip("● ") + " " + it.get("model", "")).lower()


def close(it: dict, q: str) -> bool:
    """Every word of q is in the item's name: "/model gpt oss 120" names the open gpt-oss 120B."""
    ws = [w for w in re.split(r"[\s_\-]+", (q or "").lower()) if w]
    name = _words(it).replace("-", " ")
    return bool(ws) and all(w in name or w in _words(it) for w in ws)


def nearest(items: list[dict], q: str, open_only: bool = False, n: int = 6) -> list[dict]:
    """The items nearest to what was typed: every word present first, then the closest spellings (difflib)."""
    import difflib
    pool = [it for it in items if not open_only or it["kind"] == "open"]
    whole = [it for it in pool if close(it, q)]
    if whole:
        return whole[:n]
    names = {}
    for it in pool:
        for key in (it.get("model") or "", it["text"].lstrip("● ").split(" · ", 1)[-1]):
            if key:
                names.setdefault(key.lower(), it)
    got = difflib.get_close_matches((q or "").lower(), list(names), n=n, cutoff=0.4)
    out = []
    for g in got:
        if names[g] not in out:
            out.append(names[g])
    return out


def head(seat_label: str, nearest_for: str = "") -> str:
    """The one line above the buttons. No flags, no typing instructions."""
    if nearest_for:
        return f"No model called “{nearest_for[:40]}” here. Nearest:"
    return f"Now: {seat_label}. Press one to switch."


def bridge_env_for(sitting: dict) -> dict:
    """The Local seat's settings while a sitting answers (set in the bridge's process only, never in the env file):
    the tunnel's base, the served name, the engine (vLLM speaks Responses for the Codex engine; Ollama is the native
    engine)."""
    base = str(sitting.get("base") or "").rstrip("/")
    return {"CC_LOCAL_BASE_URL": base, "CC_LOCAL_MODEL": str(sitting.get("served") or sitting.get("id") or ""),
            "CC_LOCAL_ENGINE": "codex" if sitting.get("engine") == "vllm" else "native"}


UP_LINE = re.compile(r"CC_LOCAL_BASE_URL=(http://[0-9A-Za-z.\-\[\]:]+/v1)\s+CC_LOCAL_MODEL=([A-Za-z0-9._:/\-]+)")
OLLAMA_UP = re.compile(r"answers at (http://[0-9A-Za-z.\-\[\]:]+)\s")


def parse_up(log: str) -> dict | None:
    """gpu.sh up's own last lines -> {"base", "served", "engine"}; None when it did not say it is up."""
    if ": up." not in (log or ""):   # gpu.sh prints the CC_LOCAL_* line even when the model does not answer yet
        return None
    m = UP_LINE.search(log or "")
    if m:
        return {"base": m.group(1), "served": m.group(2), "engine": "vllm"}
    m = OLLAMA_UP.search(log or "")
    if m:
        return {"base": m.group(1) + "/v1", "served": "", "engine": "ollama"}
    return None


def gpu_sh(cwd: str, environ: dict) -> Path:
    """The sitting script: CC_GPU_SH, else the brain checkout's scripts/gpu/gpu.sh."""
    p = (environ.get("CC_GPU_SH") or "").strip()
    return Path(p) if p else Path(cwd) / "scripts" / "gpu" / "gpu.sh"


def up_cmd(script: Path, m: dict) -> list[str]:
    cmd = ["bash", str(script), "up", m["profile"], "--minutes", str(int(m["cap_minutes"]))]
    if m.get("pull"):
        cmd += ["--model", m["pull"]]
    if m.get("served"):
        cmd += ["--served", m["served"]]
    return cmd


def down_cmd(script: Path, profile: str) -> list[str]:
    return ["bash", str(script), "down", profile]


def idle_over(sitting: dict, idle_minutes: int, now: float) -> bool:
    last = float(sitting.get("last") or sitting.get("up_at") or sitting.get("started") or now)
    return sitting.get("state") == "up" and now - last >= idle_minutes * 60

