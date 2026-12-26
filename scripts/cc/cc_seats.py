"""The switchboard (SEAT-SWITCH-1, 2026-12-21): which seats and models this brain can answer with, and the loose
match behind `/model <name>`.

hbar 2026-12-21, verbatim: "it's not that easy to switch seats in my opinion to an open model or even codex next to
it ... if I type in "/model" and provide you with one. I don't think it's so easy to switch to some specific."

Measured before this module (report: hbar.world out/2026-12-21/seat-switch-1/REPORT.md): the seat was three chips in
the tool line above the conversation, the model a global setting (CC_MODEL, every thread at once) that only Claude
read, `/model` took a name blind (any string, no list, no check), Codex always ran its CLI default and the Local
seat's chip did not show until an endpoint was set, with no word on how to set one.

Pure helpers here; the bridge supplies the facts (sign-ins, the Codex model list, the Local endpoint's models) and
serves GET /cc/seats and POST /cc/seats/match. The seat a thread answers with and the model inside it are kept on the
thread entry (`reasoner`, `models` = {seat: model}); `model_pick` reads them for a turn. Nothing here changes the
gate: a seat's write mode and posture stay what the bridge gives that seat, whichever model it runs.
"""
from __future__ import annotations

import difflib
import json
import re
from pathlib import Path

SEAT_ORDER = ("claude", "codex", "local")
SEAT_LABEL = {"claude": "Claude", "codex": "Codex", "local": "Any model"}
# The Claude CLI resolves these aliases to the newest model of the family (CC_MODEL=fable runs claude-fable-5-2 on
# hbar, measured 2026-12-21). A full id ("claude-opus-5-5") is passed through as it is.
CLAUDE_MODELS = (("fable", "Fable"), ("opus", "Opus"), ("sonnet", "Sonnet"), ("haiku", "Haiku"))
TOP_CLAUDE = "fable"                # EFFICIENCY-2: the top model, one press from the composer when another one answers
CODEX_MAX = 6                       # the Codex CLI's own list ("visibility": "list"), its first six by priority
# The words that name a seat rather than a model
SEAT_WORDS = {
    "claude": "claude", "anthropic": "claude",
    "codex": "codex", "openai": "codex", "chatgpt": "codex", "gpt": "codex",
    "open": "local", "open-model": "local", "any": "local", "any-model": "local", "local": "local", "private": "local", "ollama": "local", "self-hosted": "local",
}
CLAUDE_ID = re.compile(r"^claude-[a-z0-9][a-z0-9.\-]{1,60}(\[[a-z0-9]{1,8}\])?$")
MODEL_OK = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/\-\[\]]{0,79}$")   # what may reach a command line as a model name

# The one step that turns a seat on, and where it is done. Routes are console paths (the page opens them in the pane).
STEP_CLAUDE = {"step": "sign in to Claude on the sign-in screen", "route": "/talk"}
STEP_CODEX_SIGNIN = {"step": "Sign in with ChatGPT (OpenAI's device code, in the terminal pane)", "route": "/claude/?arg=codex-login"}
STEP_CODEX_INSTALL = {"step": "the box owner installs Codex: bash scripts/cc/install-codex.sh", "route": "/terminal"}
STEP_LOCAL_HERE = ("turn on the open-model seat on this box's own Ollama ({n} model{s}, runs on this box's processor): "
                   "cd ~/brain && printf 1 | bash scripts/cc/set-env.sh CC_PRIVATE && sudo systemctl restart cc-bridge")
STEP_LOCAL_NONE = ("name an OpenAI-compatible endpoint (a GPU pod or your own box): cd ~/brain && "
                   "bash scripts/cc/set-env.sh CC_LOCAL_BASE_URL && sudo systemctl restart cc-bridge")


def norm(s: str) -> str:
    """Lower case, spaces and underscores to '-', no surrounding punctuation."""
    s = (s or "").strip().lower()
    s = re.sub(r"[\s_]+", "-", s)
    return s.strip("-.\"'")


def codex_models(cache: Path) -> list[tuple[str, str]]:
    """The Codex CLI's listed models ((slug, display name)), by its own priority, from ~/.codex/models_cache.json
    (written by the CLI itself). Missing or unreadable: an empty list (the seat still runs its default)."""
    try:
        d = json.loads(Path(cache).read_text())
    except (OSError, ValueError):
        return []
    rows = d.get("models") if isinstance(d, dict) else d
    out = []
    for m in sorted((r for r in rows or [] if isinstance(r, dict)), key=lambda r: r.get("priority") or 999):
        slug = str(m.get("slug") or "")
        if m.get("visibility") == "list" and MODEL_OK.match(slug):
            out.append((slug, str(m.get("display_name") or slug)))
    return out[:CODEX_MAX]


def endpoint_models(base: str, key: str = "", opener=None, timeout: float = 3) -> list[str] | None:
    """The model ids an OpenAI-compatible endpoint lists at <base>/models (Ollama, vLLM); None when it does not
    answer. The key goes in a header only and is never returned or logged."""
    import urllib.request
    if not base:
        return None
    req = urllib.request.Request(base.rstrip("/") + "/models", headers={"Authorization": f"Bearer {key}"} if key else {})
    try:
        with (opener or urllib.request.urlopen)(req, timeout=timeout) as r:
            d = json.loads(r.read().decode() or "{}")
    except Exception:  # noqa: BLE001
        return None
    return [str(m.get("id")) for m in (d.get("data") or []) if isinstance(m, dict) and m.get("id")]


def _m(mid: str, label: str, default: bool = False, usable: bool = True, line: str = "", **more) -> dict:
    out = {"id": mid, "label": label, "default": default, "usable": usable}
    if line:
        out["line"] = line
    out.update({k: v for k, v in more.items() if v not in (None, "", False)})
    return out


# ---- SEATS-3 (2026-12-21): every seat's own models, read live from the seat, one line each ----
# hbar 2026-12-21, verbatim, on the seat row "● Codex · GPT-6.1-Sol ▴ | Claude | Open.": "why does this have GPT six but
# Claude doesn't have the model ... ChatGPT or Claude should be shown in a drop-down in the seat ... not just the seat
# that you're changing in terms of claude or codez but the actual model is there too also thats offered by the closed
# source companies".
#
# Claude: the CLI keeps the models it knows, with their price per million tokens, in its own ~/.claude.json
# (additionalModelCostsCache, written by the CLI). The alias of each family runs the newest id of that family; the line
# comes from the price rank among those newest (the dearest is the strongest, the cheapest the fastest).
# Codex: `codex debug models` (the CLI's own catalog for this account), its "list" models, its own one-line descriptions.
# A model the account refused on a real turn (the CLI's own words, see refusal()) is kept faded with that reason.
CLAUDE_FAMILIES = ("fable", "opus", "sonnet", "haiku")
TIER_LINES = ("strongest, for the hardest work; uses the plan fastest", "strong, for hard work",
              "balanced, for everyday work", "fastest and cheapest, for simple tasks")
FAMILY_LINE = dict(zip(CLAUDE_FAMILIES, TIER_LINES))   # when the CLI's price list cannot be read
FAMILY_VERSION = re.compile(r"^(?:claude-)?(fable|opus|sonnet|haiku)-?(\d{1,2})(?:[-.](\d{1,2}))?$")   # after norm()
CLAUDE_ID_PARTS = re.compile(r"^claude-(fable|opus|sonnet|haiku)-(\d{1,2})(?:-(\d{1,2}))?(?:-(\d{8}))?$")


def _claude_version(mid: str):
    m = CLAUDE_ID_PARTS.match(mid or "")
    if not m:
        return None
    return m.group(1), (int(m.group(2)), int(m.group(3) or 0))


def claude_models(prices: dict | None) -> list[dict] | None:
    """The Claude CLI's models from its own price list ({full id: output price per million tokens}): one entry per
    family alias (newest id of the family, a line from its price rank) and every older id after them (older=True).
    None when the list is empty or unreadable (the catalog then shows the four aliases with their fixed lines)."""
    if not isinstance(prices, dict):
        return None
    fam: dict = {}
    older = []
    for mid, out in prices.items():
        v = _claude_version(str(mid))
        if not v or not MODEL_OK.match(str(mid)):
            continue
        fam.setdefault(v[0], []).append((v[1], str(mid), out if isinstance(out, (int, float)) else None))
    if not fam:
        return None
    heads = []
    for f in CLAUDE_FAMILIES:
        if f not in fam:
            continue
        rows = sorted(fam[f], reverse=True)
        (ver, mid, out), rest = rows[0], rows[1:]
        heads.append({"alias": f, "id": mid, "version": f"{ver[0]}.{ver[1]}" if ver[1] else str(ver[0]), "out": out})
        for (v2, m2, _o) in rest:
            older.append({"id": m2, "label": f"{f.title()} {v2[0]}.{v2[1]}" if v2[1] else f"{f.title()} {v2[0]}", "family": f})
    priced = sorted((h for h in heads if h["out"] is not None), key=lambda h: -h["out"])
    n = len(priced)
    for i, h in enumerate(priced):
        h["line"] = TIER_LINES[0] if i == 0 else TIER_LINES[-1] if i == n - 1 else TIER_LINES[min(i, len(TIER_LINES) - 2)]
        cheapest = priced[-1]["out"] or 0
        if cheapest and h["out"] and i < n - 1:
            h["line"] += f"; about {round(h['out'] / cheapest):,}x {priced[-1]['alias'].title()}'s price per token"
    out = []
    for h in heads:
        out.append({"id": h["alias"], "label": h["alias"].title(), "full": h["id"], "version": h["version"],
                    "line": h.get("line") or FAMILY_LINE.get(h["alias"], "")})
    return out + [{**o, "older": True, "line": f"an older {o['family'].title()}"} for o in older]


def claude_run_id(model: str, claude_list: list[dict] | None, refused: dict | None = None) -> str:
    """The id a Claude turn is sent with (LASTDAY-MENDER, 2026-12-23). The picker labels a family alias with the
    newest id of that family in the CLI's own price list (Opus 5.6), but the CLI resolves the alias itself, and
    CLI 2.1.325 resolves "opus" and "sonnet" to the 5-5 ids (measured: every opus turn in 30 days ran
    claude-opus-5-5; the full id claude-opus-5-6 runs). So an alias goes out as the full id the picker names. Kept as
    the alias: anything that is not a bare family alias, an alias without a known full id, and a full id this account
    was refused on (then the CLI's own alias still answers)."""
    a = norm(model)
    if not a or not claude_list:
        return model
    for r in claude_list:
        if r.get("older") or r.get("id") != a:
            continue
        full = str(r.get("full") or "")
        if full and MODEL_OK.match(full) and f"claude:{full}" not in (refused or {}):
            return full
    return model


def codex_rows(rows, method: str = "", now: float | None = None) -> list[dict]:
    """The Codex CLI's own catalog (`codex debug models` or ~/.codex/models_cache.json rows): its "list" models by its
    priority, with its own one-line description. A model it says retires gets that date in its line; one past its date
    is faded; one the CLI marks not usable through an API key is faded when Codex is signed in with a key."""
    import time as _t
    now = _t.time() if now is None else now
    out = []
    for m in sorted((r for r in rows or [] if isinstance(r, dict)), key=lambda r: r.get("priority") or 999):
        slug = str(m.get("slug") or "")
        if m.get("visibility") != "list" or not MODEL_OK.match(slug):
            continue
        line = str(m.get("description") or "").strip().rstrip(".")
        usable, why = True, ""
        up = m.get("upgrade") if isinstance(m.get("upgrade"), dict) else None
        if up and up.get("retirement_at"):
            day = str(up["retirement_at"])[:10]
            try:
                gone = _t.mktime(_t.strptime(day, "%Y-%m-%d")) <= now
            except ValueError:
                gone = False
            if gone:
                usable, why = False, f"retired on {day}" + (f"; use {up.get('model')}" if up.get("model") else "")
            else:
                line += f"; retires {day}" + (f", then {up.get('model')}" if up.get("model") else "")
        if method == "api-key" and m.get("supported_in_api") is False:
            usable, why = False, "only with a ChatGPT sign-in, not an API key"
        out.append(_m(slug, str(m.get("display_name") or slug), usable=usable, line=line, why=why))
    return out[:CODEX_MAX]


def codex_rows_from(text_or_path) -> list:
    """The raw rows from `codex debug models` output (JSON text) or the CLI's cache file; [] when unreadable."""
    try:
        d = json.loads(text_or_path) if isinstance(text_or_path, str) else json.loads(Path(text_or_path).read_text())
    except (OSError, ValueError, TypeError):
        return []
    rows = d.get("models") if isinstance(d, dict) else d
    return rows if isinstance(rows, list) else []


def open_line(mid: str, here: bool = False) -> str:
    """One line for an open model from its name: its size when the name carries one, and where it runs."""
    m = re.search(r"(?<![a-z0-9.])(\d+(?:\.\d+)?)b(?![a-z])", (mid or "").lower())
    size = float(m.group(1)) if m else None
    what = ("small and fast, for short simple answers" if size is not None and size <= 4 else
            "mid-size, everyday answers" if size is not None and size <= 16 else
            "large, stronger answers" if size is not None else "an open model")
    if size is not None:
        what = f"{m.group(1)}B: {what}"
    return what + ("; runs on this box's processor" if here else "")


# The CLIs' own words when an account cannot use a model (measured 2026-12-21 with a model that does not exist):
#   Claude: "There's an issue with the selected model (X). It may not exist or you may not have access to it."
#   Codex:  "The 'X' model is not supported when using Codex with a ChatGPT account." (code model_not_found)
REFUSALS = (
    ("claude", re.compile(r"issue with the selected model \(([^)\s]{1,80})\)"),
     "this Claude account cannot use it (the CLI says it may not exist or the plan has no access)"),
    ("codex", re.compile(r"'([^'\s]{1,80})' model is not supported when using Codex with a ChatGPT account"),
     "this ChatGPT account cannot use it in Codex"),
    ("codex", re.compile(r"model[_ ]not[_ ]found[^\n]{0,200}?'([^'\s]{1,80})'"), "this account cannot use it in Codex"),
)


def refusal(text: str, seat: str, model: str = "") -> str | None:
    """The reason a turn's error says this seat refused the model, else None. The model named in the error must be
    the one the turn ran (or the turn ran the seat's default and the error names it)."""
    for s, rx, why in REFUSALS:
        if s != seat:
            continue
        m = rx.search(text or "")
        if m and (not model or m.group(1) == model):
            return why
    return None


def fade(cat: dict, refused: dict) -> dict:
    """Mark the models a real turn was refused on ({"seat:model": {"why": ...}}) faded with the reason."""
    for s in cat.get("seats", []):
        for m in s.get("models", []):
            r = refused.get(f"{s['seat']}:{m['id']}") or (refused.get(f"{s['seat']}:{m['full']}") if m.get("full") else None)
            if r:
                m["usable"] = False
                m["why"] = r.get("why") or "this account cannot use it"
    return cat


def catalog(*, claude_in: bool, claude_default: str, codex: dict, codex_list: list, codex_default: str,
            local: dict, local_list: list[str], ollama_here: list[str], claude_list: list[dict] | None = None,
            local_here: bool = False) -> dict:
    """Every seat with its models: usable or not, and for one that is not, the one step that would enable it and
    the route where that step is taken. `codex`/`local` are the bridge's own status dicts (/cc/health's)."""
    seats = []
    # Claude
    if claude_list:
        cd = norm(claude_default)
        cm = [_m(r["id"], r["label"], default=(cd == r["id"] or (r.get("full") and cd == r["full"] and not r.get("older"))),
                 line=r.get("line", ""), full=r.get("full"), version=r.get("version"), older=r.get("older")) for r in claude_list]
    else:
        cm = [_m(a, n, default=(norm(claude_default) == a), line=FAMILY_LINE.get(a, "")) for a, n in CLAUDE_MODELS]
    if claude_default and not any(m["default"] for m in cm):
        cm.insert(0, _m(claude_default, claude_default, default=True))
    seats.append({"seat": "claude", "label": "Claude", "usable": bool(claude_in), "top": TOP_CLAUDE,
                  "mode": "gated", "default_model": claude_default or "",
                  **({} if claude_in else {"why": "not signed in", **STEP_CLAUDE}), "models": cm})
    # Codex
    cx = codex or {}
    usable = bool(cx.get("installed") and cx.get("signedIn"))
    cxm = [dict(r, default=(r["id"] == codex_default)) if isinstance(r, dict) else _m(r[0], r[1], default=(r[0] == codex_default))
           for r in codex_list]
    if codex_default and not any(m["default"] for m in cxm):
        cxm.insert(0, _m(codex_default, codex_default, default=True))
    seat = {"seat": "codex", "label": "Codex", "usable": usable, "mode": cx.get("mode") or "read-only",
            "default_model": codex_default or "", "models": cxm}
    if not usable:
        seat.update({"why": "not installed on this box" if not cx.get("installed") else "not signed in",
                     **(STEP_CODEX_INSTALL if not cx.get("installed") else STEP_CODEX_SIGNIN)})
    seats.append(seat)
    # The open model (the Local seat)
    lc = local or {}
    configured = bool(lc.get("configured"))
    lm = list(dict.fromkeys([m for m in local_list if MODEL_OK.match(m)]))
    ldef = lc.get("model") or ""
    installed = set(lm)
    models = [_m(m, m, default=(m == ldef), line=open_line(m, local_here)) for m in lm]
    if ldef and ldef not in installed:
        models.insert(0, _m(ldef, ldef, default=True, usable=not lm))   # listed by the endpoint or not known: shown faded
    seat = {"seat": "local", "label": "Any model", "usable": configured and lc.get("reachable") is not False,
            "mode": lc.get("mode") or "read-only", "default_model": ldef, "models": models,
            "host": lc.get("host"), "engine": lc.get("engine")}
    if not configured:
        here = [m for m in ollama_here if MODEL_OK.match(m)]
        seat["why"] = "no open model is set for this brain"
        seat["step"] = STEP_LOCAL_HERE.format(n=len(here), s="" if len(here) == 1 else "s") if here else STEP_LOCAL_NONE
        seat["route"] = "/terminal"
        if here:
            seat["models"] = [_m(m, m, usable=False, line=open_line(m, True)) for m in here]
    elif lc.get("reachable") is False:
        seat["why"] = lc.get("reason") or lc.get("line") or "the endpoint is not answering"
        seat["step"] = "start the endpoint (" + (lc.get("host") or "its host") + "), then press recheck"
        seat["route"] = "/terminal"
    seats.append(seat)
    return {"seats": seats}


def label(seat: str, model: str, cat: dict | None = None) -> str:
    """'Codex · GPT-6.1-Sol', 'Claude · Opus', 'Claude' (the seat's default)."""
    name = SEAT_LABEL.get(seat, seat)
    if not model:
        return name
    for s in (cat or {}).get("seats", []):
        if s["seat"] == seat:
            for m in s["models"]:
                if m["id"] == model:
                    return f"{name} · {m['label']}"
    return f"{name} · {model}"


def _options(cat: dict):
    for s in cat.get("seats", []):
        for m in s["models"]:
            yield s, m


def match(q: str, cat: dict, current_seat: str = "claude") -> dict:
    """`/model <q>` against the catalog. Returns {"pick": {"seat","model","label","usable","why","step","route"}}
    or {"pick": None, "nearest": [labels], "line": "..."}. Loose: a seat word ("codex", "open", "claude"), a model id,
    a label, a family ("opus", "gpt-6", "llama") or any part of a name; the first in the list's order wins a tie.
    "default" (or "") picks the current seat's default model. Never a silent miss: no match gives the nearest."""
    raw = (q or "").strip()
    n = norm(raw)
    seats = {s["seat"]: s for s in cat.get("seats", [])}

    def pick(seat: str, model: str) -> dict:
        s = seats.get(seat) or {"usable": False}
        m = next((x for x in s.get("models", []) if x["id"] == model), None)
        ok = bool(s.get("usable")) and (m is None or m.get("usable", True))
        out = {"seat": seat, "model": model, "label": label(seat, model, cat), "usable": ok}
        if not ok:
            out.update({k: s[k] for k in ("why", "step", "route") if s.get(k)})
            if s.get("usable") and m is not None and not m.get("usable", True):
                out["why"] = m.get("why") or f"{model} is not installed at the endpoint"
        return {"pick": out}

    if n in ("", "default"):
        return pick(current_seat if current_seat in seats else "claude", "")
    if n in SEAT_WORDS:
        return pick(SEAT_WORDS[n], "")
    # A family with its version, the way a person writes it (TG-FIX-1, 2026-12-22, hbar on the phone: "—model fable
    # 5-2"): "fable 5-2", "fable 5.2", "opus 4.1", "claude fable 5". The family's newest is its alias; an older version
    # is its own id. A version the list does not carry falls through to the nearest below, never a blind id.
    fv = FAMILY_VERSION.match(n)
    if fv and not any(m["id"].lower() == n for _s, m in _options(cat)):   # an id typed whole keeps its own pick
        want = f"claude-{fv.group(1)}-{int(fv.group(2))}" + (f"-{int(fv.group(3))}" if fv.group(3) and int(fv.group(3)) else "")
        for s, m in _options(cat):
            if s["seat"] != "claude":
                continue
            full = str(m.get("full") or m["id"])
            if full == want or (fv.group(3) is None and m.get("version") and m.get("id") == fv.group(1)
                                and str(m["version"]).split(".")[0] == str(int(fv.group(2)))):
                return pick("claude", m["id"])

    def find(n: str, only: str | None):
        opts = [(s, m) for s, m in _options(cat) if only is None or s["seat"] == only]

        def whole(name: str) -> bool:   # "gpt-6" is the gpt-6 family: gpt-6-astra before gpt-6.1-terra
            return name.startswith(n) and (len(name) == len(n) or name[len(n)] == "-")
        for test in (lambda m: m["id"].lower() == n or norm(m["label"]) == n,
                     lambda m: whole(m["id"].lower()) or whole(norm(m["label"])),
                     lambda m: m["id"].lower().startswith(n) or norm(m["label"]).startswith(n),
                     lambda m: n in m["id"].lower() or n in norm(m["label"]),
                     # every word somewhere in the name: "llama 1b" is llama3.2:1b
                     lambda m: all(w in m["id"].lower() or w in norm(m["label"]) for w in n.split("-") if w)):
            hit = [(s, m) for s, m in opts if test(m)]
            if hit:
                usable = [(s, m) for s, m in hit if s.get("usable") and m.get("usable", True)]
                return (usable or hit)[0]
        return None

    only, full = None, n
    got = find(n, None)
    if got is None:
        # "codex gpt-6-sol", "claude opus", "open llama": a seat word first narrows the rest to that seat
        first, _, rest = n.partition("-")
        if rest and first in SEAT_WORDS:
            only, n = SEAT_WORDS[first], rest
            got = find(n, only)
    if got is not None:
        return pick(got[0]["seat"], got[1]["id"])
    if CLAUDE_ID.match(full):   # a full Claude id the list does not carry: passed through
        return pick("claude", full)
    opts = [(s, m) for s, m in _options(cat) if only is None or s["seat"] == only]
    names = {}
    for s, m in opts:
        names[m["id"].lower()] = label(s["seat"], m["id"], cat)
        names[norm(m["label"])] = label(s["seat"], m["id"], cat)
    near = list(dict.fromkeys(names[k] for k in difflib.get_close_matches(n, list(names), n=4, cutoff=0.35)))[:3]
    if not near:
        near = [label(s["seat"], "", cat) for s in cat.get("seats", []) if s.get("usable")]
    return {"pick": None, "nearest": near, "line": f"No model called {raw!r} here. Nearest: {', '.join(near)}."}


def with_default(cat: dict, seat: str, model: str) -> dict:
    """A copy of the catalog where `seat` defaults to `model` (EFFICIENCY-2: a thread not started yet shows the model
    it will start on). Unknown models are listed first, as the catalog does for CC_MODEL."""
    out = dict(cat)
    seats = []
    for s in cat.get("seats") or []:
        if s.get("seat") == seat and model:
            s = dict(s, default_model=model, new_model=model)
            ms = [dict(m, default=(norm(model) == m.get("id"))) for m in s.get("models") or []]
            if not any(m["default"] for m in ms):
                ms.insert(0, _m(model, model, default=True))
            s["models"] = ms
        seats.append(s)
    out["seats"] = seats
    return out


def model_pick(requested, entry: dict | None, seat: str) -> str:
    """The model a turn runs on its seat: the one the turn asks for ("" = the seat's default), else the one the
    thread holds for that seat, else "" (the seat's default: CC_MODEL, CC_CODEX_MODEL, CC_LOCAL_MODEL)."""
    if isinstance(requested, str):
        r = requested.strip()
        return r if (r == "" or MODEL_OK.match(r)) else ""
    held = ((entry or {}).get("models") or {}).get(seat)
    return held if isinstance(held, str) and MODEL_OK.match(held) else ""


def hold(entry: dict, seat: str, model: str) -> dict:
    """Write the thread's seat and its model for that seat (models = {seat: model}); "" clears the model."""
    entry["reasoner"] = seat
    models = dict(entry.get("models") or {})
    if model:
        models[seat] = model
    else:
        models.pop(seat, None)
    if models:
        entry["models"] = models
    else:
        entry.pop("models", None)
    return entry
