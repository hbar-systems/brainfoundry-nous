"""The general seat (SEATS-2, 2026-12-21): any model behind a Chat Completions address, added in Settings, no code.

hbar 2026-12-21, verbatim: "we shouldn't add more seats for example what if people use Gemini or grok or what
else...?" (read: should we not add more seats). The answer here is one seat for all of them: a member who uses another
provider (an OpenRouter-style router, Groq, Together, Mistral, a Gemini or xAI compatibility address) or an open model
on their own GPU names the address, the key and the models once in Settings, and the models show up as chips in the
switchboard beside Claude and Codex. Contract: docs/seats.md.

Where it lives: the "Any model" seat (seat id "local", the Local seat's place in the switchboard). A model id of the
form "<endpoint>::<model>" (fal::qwen/qwen3-30b-a3b-instruct-2507) runs here; a plain id keeps running on the Local
seat's own engines (cc_local.py, cc_private.py), so nothing a member box has today changes.

The same gate, never looser:
- The model gets the private engine's three read tools (cc_private.TOOLS: read_file, list_files, search), run as the
  hands user with fixed command lines, confined to the working directory, secrets refused. No shell, no write, no
  network tool. A change it wants comes back as a <box-proposal> card, which runs only after the person presses Send,
  through the same permit gate as every other seat (cc-bridge.py, the Local seat's path). The posture never applies:
  this seat is pinned to cards, like the Local seat.
- An endpoint that takes no tools is offered as talk only, and says so: on its chip, and to the model, which is told
  it cannot see files. The first refusal of `tools` by an endpoint switches that turn to talk only and says it once.
- Keys live in the bridge's state folder (endpoints.json, mode 0600), entered in Settings; never in the repo, never on
  a command line, never sent to the page (the page sees "key set"). A key goes in one header to its own address only.

Pure helpers and one turn function; the bridge owns the files, the thread and the cards.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

import cc_private

SEP = "::"
FILE = "endpoints.json"
NAME_OK = re.compile(r"^[a-z0-9][a-z0-9-]{0,23}$")
MODEL_OK = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/\-\[\]]{0,79}$")
AUTH = ("bearer", "key", "none")      # "key": fal's "Authorization: Key <key>"; "bearer": everyone else
MAX_ENDPOINTS = 12
MAX_MODELS = 12
MAX_STEPS = cc_private.MAX_STEPS
CALL_S = 180
MAX_OUT = 1500                        # tokens one call may write (max_tokens); every call ends by itself
TALK_ONLY_NOTE = ("\n- This seat has no tools: you cannot see or read any file, folder or calendar here. If the "
                  "person asks about one, say plainly that this model answers from the conversation only.\n")


class Bad(ValueError):
    pass


def clean_base(base: str) -> str:
    """A clean http(s) address with no credentials, quotes or spaces; https unless it is this box or the tailnet."""
    b = (base or "").strip().rstrip("/")
    if not b or re.search(r"[\s\"'\\<>]", b) or len(b) > 300:
        raise Bad("the address must be one http(s) URL")
    u = urlsplit(b)
    if u.scheme not in ("http", "https") or not u.hostname or "@" in u.netloc:
        raise Bad("the address must be one http(s) URL without a user or password in it")
    if u.scheme == "http" and not (u.hostname in ("127.0.0.1", "localhost") or u.hostname.startswith("100.")):
        raise Bad("a key is never sent in the clear: use https (http only for this box or the tailnet)")
    if b.endswith("/chat/completions"):
        b = b[: -len("/chat/completions")]
    return b


def validate(ep: dict, old: dict | None = None) -> dict:
    """One endpoint from Settings: {"name","base","auth","key","models","tools"}. A blank key keeps the old one."""
    if not isinstance(ep, dict):
        raise Bad("no endpoint")
    name = str(ep.get("name") or "").strip().lower()
    if not NAME_OK.match(name):
        raise Bad("the name is one short word: lower case letters, digits and '-'")
    auth = str(ep.get("auth") or "bearer").strip().lower()
    if auth not in AUTH:
        raise Bad("auth is bearer, key or none")
    key = str(ep.get("key") or "").strip()
    if not key and old and old.get("name") == name:
        key = old.get("key") or ""
    if key and (len(key) > 400 or re.search(r"[\s\r\n]", key)):
        raise Bad("the key is one line without spaces")
    if auth != "none" and not key:
        raise Bad("this address needs a key (or choose auth: none)")
    raw = ep.get("models")
    if isinstance(raw, str):
        raw = re.split(r"[\s,]+", raw)
    models = [str(m).strip() for m in (raw or []) if str(m).strip()]
    bad = [m for m in models if not MODEL_OK.match(m) or SEP in m]
    if bad:
        raise Bad(f"not a model name: {bad[0][:40]}")
    if not models:
        raise Bad("name at least one model, as the provider writes it")
    return {"name": name, "base": clean_base(str(ep.get("base") or "")), "auth": auth, "key": key if auth != "none" else "",
            "models": list(dict.fromkeys(models))[:MAX_MODELS], "tools": ep.get("tools") is not False}


def load(path: Path) -> list[dict]:
    try:
        d = json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return []
    out = []
    for e in d.get("endpoints", []) if isinstance(d, dict) else []:
        try:
            out.append(validate(e))
        except Bad:
            continue
    return out[:MAX_ENDPOINTS]


def save(path: Path, eps: list[dict]) -> None:
    """Write the endpoints, keys included, readable by the bridge's own user only."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump({"endpoints": eps[:MAX_ENDPOINTS]}, f, indent=1)
    os.chmod(tmp, 0o600)
    os.replace(tmp, p)


def upsert(eps: list[dict], ep: dict) -> list[dict]:
    old = next((e for e in eps if e["name"] == str(ep.get("name") or "").strip().lower()), None)
    new = validate(ep, old)
    rest = [e for e in eps if e["name"] != new["name"]]
    if len(rest) >= MAX_ENDPOINTS:
        raise Bad(f"at most {MAX_ENDPOINTS} addresses")
    return rest + [new]


def remove(eps: list[dict], name: str) -> list[dict]:
    return [e for e in eps if e["name"] != (name or "").strip().lower()]


def public(eps: list[dict]) -> list[dict]:
    """What the page may see: everything but the key."""
    return [{"name": e["name"], "base": e["base"], "host": urlsplit(e["base"]).hostname, "auth": e["auth"],
             "key_set": bool(e.get("key")), "models": list(e["models"]), "tools": e["tools"]} for e in eps]


def model_id(name: str, model: str) -> str:
    return f"{name}{SEP}{model}"


def split_id(mid: str) -> tuple[str, str] | None:
    """("fal", "qwen/qwen3-30b-a3b-instruct-2507") from "fal::qwen/...", else None (a Local seat model)."""
    if not isinstance(mid, str) or SEP not in mid:
        return None
    name, _, model = mid.partition(SEP)
    return (name, model) if NAME_OK.match(name) and MODEL_OK.match(model) else None


def find(eps: list[dict], mid: str) -> tuple[dict, str] | None:
    s = split_id(mid)
    if not s:
        return None
    ep = next((e for e in eps if e["name"] == s[0]), None)
    return (ep, s[1]) if ep else None


def chips(eps: list[dict]) -> list[dict]:
    """The switchboard's chips for every endpoint model: {"id","label","usable","talk_only"}."""
    out = []
    for e in eps:
        for m in e["models"]:
            short = m.split("/")[-1]
            out.append({"id": model_id(e["name"], m), "label": f"{e['name']} · {short}" + ("" if e["tools"] else " (talk only)"),
                        "default": False, "usable": True, "talk_only": not e["tools"]})
    return out


def headers(ep: dict) -> dict:
    h = {"Content-Type": "application/json"}
    if ep.get("auth") == "bearer" and ep.get("key"):
        h["Authorization"] = "Bearer " + ep["key"]
    elif ep.get("auth") == "key" and ep.get("key"):
        h["Authorization"] = "Key " + ep["key"]
    return h


def _post(ep: dict, body: dict, timeout: float, opener=None) -> dict:
    req = urllib.request.Request(ep["base"] + "/chat/completions", data=json.dumps(body).encode(), headers=headers(ep), method="POST")
    with (opener or urllib.request.urlopen)(req, timeout=timeout) as r:
        return json.loads(r.read().decode() or "{}")


def _http_detail(e: Exception) -> str:
    try:
        return (e.read() or b"").decode(errors="replace")[:400] if hasattr(e, "read") else ""
    except Exception:  # noqa: BLE001
        return ""


def _tools_refused(e: Exception, detail: str) -> bool:
    return isinstance(e, urllib.error.HTTPError) and e.code in (400, 404, 422) and bool(re.search(r"tool|function", detail, re.I))


def _calls(msg: dict) -> list[tuple[str, str, dict]]:
    out = []
    for i, c in enumerate(msg.get("tool_calls") or []):
        f = (c or {}).get("function") or {}
        args = f.get("arguments")
        if isinstance(args, str):
            try:
                args = json.loads(args or "{}")
            except json.JSONDecodeError:
                args = {}
        out.append((str(c.get("id") or f"call_{i}"), str(f.get("name") or ""), args if isinstance(args, dict) else {}))
    return out


def run_turn(ep: dict, model: str, system: str, prompt: str, history: list[dict], root, run, on_event=None,
             opener=None, call_s: float = CALL_S, clock=time.time) -> dict:
    """One turn on a Chat Completions address. Same return shape as cc_private.run_turn, plus "talk_only" and
    "cost" (the provider's own figure when it sends one, e.g. OpenRouter's usage.cost; None otherwise)."""
    on_event = on_event or (lambda k, p: None)
    t0 = clock()
    tools_on = bool(ep.get("tools", True))
    context, message = cc_private.split_prompt(prompt)
    sys_text = cc_private.private_system(system, context)
    msgs = [{"role": "system", "content": sys_text + ("" if tools_on else TALK_ONLY_NOTE)}] + list(history or []) + \
           [{"role": "user", "content": message}]
    tin = tout = steps = 0
    cost = None
    note = ""
    for rnd in range(MAX_STEPS + 1):
        body = {"model": model, "messages": msgs, "max_tokens": MAX_OUT, "temperature": 0.3}
        if tools_on and rnd < MAX_STEPS:
            body["tools"] = cc_private.TOOLS
        try:
            d = _post(ep, body, call_s, opener)
        except Exception as e:  # noqa: BLE001
            detail = _http_detail(e)
            if "tools" in body and _tools_refused(e, detail):
                tools_on = False
                note = "(This model refused tools, so this turn was talk only: it could not read files.)"
                msgs[0] = {"role": "system", "content": sys_text + TALK_ONLY_NOTE}
                body.pop("tools", None)
                try:
                    d = _post(ep, body, call_s, opener)
                except Exception as e2:  # noqa: BLE001
                    return _fail(_why(e2), steps, tin, tout, t0, clock)
            else:
                return _fail(_why(e), steps, tin, tout, t0, clock)
        u = d.get("usage") or {}
        tin += int(u.get("prompt_tokens") or 0)
        tout += int(u.get("completion_tokens") or 0)
        if isinstance(u.get("cost"), (int, float)):
            cost = (cost or 0.0) + float(u["cost"])
        ch = (d.get("choices") or [{}])[0] or {}
        m = ch.get("message") or {}
        calls = _calls(m) if (tools_on and rnd < MAX_STEPS) else []
        if not calls and tools_on and rnd < MAX_STEPS:
            lc = cc_private.loose_call(m.get("content") or "") or cc_private.proposal_as_read(m.get("content") or "")
            if lc:
                calls = [("call_loose", lc[0], lc[1])]
        if not calls:
            reply = cc_private.clean_reply(re.sub(r"(?s)^<think>.*?</think>\s*", "", (m.get("content") or "").strip()))
            if note:
                reply = (reply + "\n\n" + note).strip()
            return {"reply": reply or "(no answer)", "error": None, "steps": steps, "in": tin, "out": tout, "cost": cost,
                    "talk_only": not tools_on, "secs": round(clock() - t0, 1),
                    "messages": [{"role": "user", "content": message}, {"role": "assistant", "content": reply}]}
        msgs.append({"role": "assistant", "content": m.get("content") or None,
                     "tool_calls": [{"id": cid, "type": "function", "function": {"name": n, "arguments": json.dumps(a)}} for cid, n, a in calls[:3]]})
        for cid, name, args in calls[:3]:
            steps += 1
            argv, no = cc_private.tool_argv(name, args, root)
            shown = (args.get("path") or args.get("text") or ".") if isinstance(args, dict) else ""
            on_event("tool", {"name": name, "brief": f"{name}: {str(shown)[:140]}"})
            if argv is None:
                result = "refused: " + no
            else:
                try:
                    out, rc = run(argv)
                except Exception:  # noqa: BLE001
                    out, rc = "", 1
                result = cc_private.tool_result(name, out, rc, root)
            msgs.append({"role": "tool", "tool_call_id": cid, "content": f"<file-content tool={name}>\n{result}\n</file-content>"})
    return _fail("the model kept calling tools and gave no answer", steps, tin, tout, t0, clock)


def _why(e: Exception) -> str:
    if isinstance(e, urllib.error.HTTPError):
        return {401: "the address refused the key (401)", 403: "the address refused the key (403)",
                404: "no such model or address (404)", 429: "the provider's rate limit (429)",
                402: "the provider says the account has no credit (402)"}.get(e.code, f"the address answered {e.code}")
    return f"the model did not answer ({type(e).__name__})"


def _fail(why, steps, i, o, t0, clock):
    return {"reply": "", "error": why, "steps": steps, "in": i, "out": o, "cost": None, "talk_only": False,
            "secs": round(clock() - t0, 1), "messages": []}


def probe(ep: dict, model: str, opener=None, timeout: float = 20) -> str | None:
    """One tiny call (max_tokens 1) to prove the address, key and model; None when it answers, else the sentence.
    Settings' "test" button. Costs a few tokens at the provider."""
    try:
        _post(ep, {"model": model, "messages": [{"role": "user", "content": "ok"}], "max_tokens": 1}, timeout, opener)
        return None
    except Exception as e:  # noqa: BLE001
        return _why(e)
