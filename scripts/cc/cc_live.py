"""cc_live: the console's door into Ableton Live for a room page (LIVE-SURFACE-1, 2026-12-15).

Imported by cc-bridge.py (same directory). Standard library only.

A room page (the studio-control surface) cannot reach the Mac's loopback, where the SystemsLive remote script
answers HTTP. The hands keep an SSH forward on this box (box 127.0.0.1:<port> -> Mac 127.0.0.1:3013, opened by
the ableton.systems plugin's live_bridge/live.py). This module forwards to it:

  GET  /cc/live/state             the open set, trimmed (tracks, returns, mixer, devices, dialogs), the switcher's sets
                                  and the last open press; read only, cached ~0.4 s so several tabs poll as one
  POST /cc/live/do {actions}      writes from the owner's press: only mixer flags and levels and device parameters
                                  (WRITE_VERBS) plus reads; play, record, fire, build and delete verbs are refused here
  POST /cc/live/open {id}         one of the registered sets (by id, never a path) opens in Live through live.py open,
                                  in a background thread; its progress shows in /cc/live/state "opening"
  POST /cc/live/answer {button}   Live's save question while a set opens; SystemsLive itself refuses it unless the
                                  set that is open is one the door wrote (the owner's own sets are answered in Live)

Configuration lives in the world, not here: <world>/registry/live-door.json
  {"bridge": "<path of live_bridge/live.py>", "port": 13013, "sets": [{"id","name","key","tempo","signature",
   "path","newest": true, "tracks": [...], "note"}]}
No file: every route answers {"ok": false, "error": "no Live door on this brain"}.
Calls that need the Mac itself (opening the tunnel, opening a set) run as the hands user, who holds the Mac key;
the bridge only talks HTTP to the loopback port.
"""
from __future__ import annotations

import http.client
import json
import os
import subprocess
import threading
import time
from pathlib import Path

# The verbs a press on the surface may send. Everything here is a mixer or parameter change Live undoes with Cmd+Z;
# transport (play, stop, record), clip launches and the door's build verbs are not in it on purpose.
WRITE_VERBS = {"set_mute", "set_solo", "set_arm", "set_volume", "set_pan", "set_send", "set_param", "set_macro",
               "set_tempo"}
READ_VERBS = {"list_params", "mixer"}
MAX_ACTIONS = 400
STATE_TTL = 0.4
TUNNEL_RETRY_S = 10.0
OPEN_WAIT_S = 150


class Door:
    def __init__(self, world_dir, state_dir, as_hands, now=time.time):
        self.world = Path(world_dir) if world_dir else None
        self.state_dir = Path(state_dir)
        self.as_hands = as_hands
        self.now = now
        self._lock = threading.Lock()
        self._cache = (0.0, None)
        self._tunnel_tried = 0.0
        self.opening = None  # {"id","name","started","done","result"}

    # ------------------------------------------------------------------ config
    def config(self) -> dict | None:
        if not self.world:
            return None
        p = self.world / "registry" / "live-door.json"
        try:
            c = json.loads(p.read_text())
        except (OSError, ValueError):
            return None
        return c if isinstance(c, dict) and c.get("bridge") else None

    def _port(self, c) -> int:
        try:
            return int(c.get("port") or 13013)
        except (TypeError, ValueError):
            return 13013

    # ------------------------------------------------------------------ http to the forward
    def _http(self, c, method, path, payload=None, timeout=8.0) -> dict:
        conn = http.client.HTTPConnection("127.0.0.1", self._port(c), timeout=timeout)
        try:
            body = json.dumps(payload).encode() if payload is not None else None
            conn.request(method, path, body=body, headers={"Content-Type": "application/json"})
            r = conn.getresponse()
            return json.loads(r.read().decode() or "{}")
        finally:
            conn.close()

    def _call(self, c, method, path, payload=None, timeout=8.0) -> dict:
        try:
            return self._http(c, method, path, payload, timeout)
        except (ConnectionRefusedError, OSError, http.client.HTTPException, ValueError) as e:
            first = str(e)
        # the forward is down: the hands open it again (live.py ping), at most once per TUNNEL_RETRY_S
        if self.now() - self._tunnel_tried > TUNNEL_RETRY_S:
            self._tunnel_tried = self.now()
            try:
                subprocess.run(self.as_hands(["python3", str(c["bridge"]), "ping"]), capture_output=True, text=True,
                               timeout=20)
            except (OSError, subprocess.SubprocessError):
                pass
            try:
                return self._http(c, method, path, payload, timeout)
            except (OSError, http.client.HTTPException, ValueError) as e:
                first = str(e)
        return {"ok": False, "error": "Live does not answer (Mac asleep, Live closed, or SystemsLive not picked as a "
                                      "Control Surface): %s" % first}

    # ------------------------------------------------------------------ routes
    def state(self) -> tuple[int, dict]:
        c = self.config()
        if not c:
            return 404, {"ok": False, "error": "no Live door on this brain"}
        with self._lock:
            t, cached = self._cache
            if cached is None or self.now() - t > STATE_TTL:
                cached = self._call(c, "GET", "/state", timeout=6.0)
                self._cache = (self.now(), cached)
        out = {"ok": bool(cached.get("ok")), "sets": public_sets(c), "opening": self.opening, "at": self.now()}
        if cached.get("ok"):
            out["state"] = trim(cached.get("state") or {})
        else:
            out["error"] = cached.get("error") or "no state"
        return 200, out

    def do(self, body) -> tuple[int, dict]:
        c = self.config()
        if not c:
            return 404, {"ok": False, "error": "no Live door on this brain"}
        acts = (body or {}).get("actions")
        bad = check_actions(acts)
        if bad:
            return 400, {"ok": False, "error": bad}
        out = self._call(c, "POST", "/do", {"actions": acts}, timeout=20.0)
        with self._lock:
            self._cache = (0.0, None)
        self._log("do", [a.get("action") for a in acts], out)
        return 200, out

    def answer(self, body) -> tuple[int, dict]:
        c = self.config()
        if not c:
            return 404, {"ok": False, "error": "no Live door on this brain"}
        b = (body or {}).get("button")
        if b not in (0, 1, 2):
            return 400, {"ok": False, "error": "button is 0 (Don't Save), 1 (Cancel) or 2 (Save)"}
        out = self._call(c, "POST", "/do", {"actions": [{"action": "answer_dialog", "button": b}]})
        self._log("answer", [b], out)
        return 200, out

    def open(self, body) -> tuple[int, dict]:
        c = self.config()
        if not c:
            return 404, {"ok": False, "error": "no Live door on this brain"}
        sid = str((body or {}).get("id") or "")
        s = next((x for x in c.get("sets") or [] if x.get("id") == sid), None)
        if not s or not str(s.get("path") or "").endswith(".als"):
            return 400, {"ok": False, "error": "which set? (not in registry/live-door.json)"}
        with self._lock:
            if self.opening and not self.opening.get("done"):
                return 409, {"ok": False, "error": "a set is already opening", "opening": self.opening}
            self.opening = {"id": sid, "name": s.get("name"), "started": self.now(), "done": False, "result": None}
        threading.Thread(target=self._open_run, args=(c, s), daemon=True).start()
        self._log("open", [sid], {"ok": True})
        return 202, {"ok": True, "opening": self.opening}

    def _open_run(self, c, s) -> None:
        cmd = ["python3", str(c["bridge"]), "open", s["path"], "--wait", str(OPEN_WAIT_S)]
        if s.get("newest"):
            cmd.append("--newest")
        try:
            r = subprocess.run(self.as_hands(cmd), capture_output=True, text=True, timeout=OPEN_WAIT_S + 40)
            try:
                res = json.loads(r.stdout or "{}")
            except ValueError:
                res = {"ok": False, "error": (r.stderr or r.stdout or "no answer").strip()[-400:]}
        except (OSError, subprocess.SubprocessError) as e:
            res = {"ok": False, "error": str(e)}
        with self._lock:
            self.opening = dict(self.opening or {}, done=True, result=res, ended=self.now())
            self._cache = (0.0, None)

    def _log(self, kind, what, out) -> None:
        """Counts and verb names only: never values or names of tracks."""
        try:
            self.state_dir.mkdir(parents=True, exist_ok=True)
            with (self.state_dir / "live-presses.jsonl").open("a") as f:
                f.write(json.dumps({"t": int(self.now()), "kind": kind, "what": what[:40], "n": len(what),
                                    "ok": bool(out.get("ok"))}) + "\n")
        except OSError:
            pass


def check_actions(acts) -> str | None:
    if not isinstance(acts, list) or not acts:
        return "actions must be a non-empty list"
    if len(acts) > MAX_ACTIONS:
        return "at most %d actions per press" % MAX_ACTIONS
    for a in acts:
        if not isinstance(a, dict):
            return "each action is an object"
        v = a.get("action")
        if v not in WRITE_VERBS and v not in READ_VERBS:
            return ("%r is not a surface verb: transport, clip launches, recording and building stay on Push, the "
                    "keyboard or the thread (allowed: %s)" % (v, ", ".join(sorted(WRITE_VERBS | READ_VERBS))))
        if len(json.dumps(a)) > 600:
            return "an action is too long"
    return None


def public_sets(c) -> list:
    keep = ("id", "name", "key", "tempo", "signature", "tracks", "note", "date", "hue")
    return [{k: s.get(k) for k in keep if k in s} | {"file": os.path.basename(str(s.get("path") or ""))}
            for s in c.get("sets") or []]


def trim(st: dict) -> dict:
    def track(t, ret=False):
        out = {k: t.get(k) for k in ("index", "name", "mute", "solo", "volume", "pan", "sends")}
        if not ret:
            out.update(arm=t.get("arm"), playing=t.get("playing_slot_index", -1) >= 0)
        out["devices"] = [{"index": d.get("index"), "name": d.get("name"), "class": d.get("class")}
                          for d in t.get("devices") or []]
        return out
    return {"tempo": st.get("tempo"), "signature": st.get("signature"), "is_playing": st.get("is_playing"),
            "file": os.path.basename(str(st.get("file_path") or "")), "file_path": st.get("file_path"),
            "door_set": st.get("door_set"), "dialogs": st.get("dialogs"),
            "tracks": [track(t) for t in st.get("tracks") or []],
            "returns": [track(t, True) for t in st.get("returns") or []]}
