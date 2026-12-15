"""The Live door for room pages (LIVE-SURFACE-1, 2026-12-15): scripts/cc/cc_live.py.
Reads pass through, only mixer and parameter writes go out, transport/launch/build verbs are refused before the Mac
is asked, sets open by registry id only (never a path), and no registry file means no door."""
import http.server
import importlib.util
import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "cc"))
spec = importlib.util.spec_from_file_location("cc_live", ROOT / "scripts" / "cc" / "cc_live.py")
cc_live = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cc_live)

SEEN = []
STATE = {"tempo": 96.0, "signature": "4/4", "is_playing": False, "file_path": "/U/x/Improv 2.als", "door_set": True,
         "dialogs": {"open": 0}, "tracks": [{"index": 0, "name": "Guitar", "mute": False, "solo": False, "arm": True,
                                             "volume": 0.85, "pan": 0, "sends": [0.1, 0], "playing_slot_index": -1,
                                             "clips": [{"slot": 0}], "devices": [{"index": 0, "name": "Amp", "class": "Amp",
                                                                                  "extra": 1}]}],
         "returns": [{"index": 0, "name": "A", "mute": False, "solo": False, "volume": 0.85, "pan": 0, "sends": [0, 0],
                      "devices": []}]}


class Fake(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, d):
        b = json.dumps(d).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        SEEN.append(("GET", self.path, None))
        self._send({"ok": True, "state": STATE})

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(n) or b"{}")
        SEEN.append(("POST", self.path, body))
        self._send({"ok": True, "results": [{"ok": True, "action": a["action"]} for a in body["actions"]]})


class LiveDoor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        SEEN.clear()
        self.tmp = tempfile.TemporaryDirectory()
        w = Path(self.tmp.name)
        (w / "registry").mkdir()
        self.calls = []
        (w / "registry" / "live-door.json").write_text(json.dumps({
            "bridge": "/nowhere/live.py", "port": self.srv.server_address[1],
            "sets": [{"id": "improv-2", "name": "Improv 2", "key": "A Phrygian dominant", "tempo": 96,
                      "path": "/Users/h/Music/Improv 2.als", "tracks": ["Guitar"]}]}))
        self.door = cc_live.Door(w, w / "state", lambda cmd: self.calls.append(cmd) or ["true"])

    def tearDown(self):
        self.tmp.cleanup()

    def test_no_registry_no_door(self):
        d = cc_live.Door(Path(self.tmp.name) / "none", Path(self.tmp.name), lambda c: c)
        self.assertEqual(d.state()[0], 404)
        self.assertEqual(d.do({"actions": [{"action": "set_mute"}]})[0], 404)

    def test_state_is_trimmed_and_has_sets(self):
        code, out = self.door.state()
        self.assertEqual(code, 200)
        self.assertTrue(out["ok"])
        t = out["state"]["tracks"][0]
        self.assertNotIn("clips", t)
        self.assertEqual(t["devices"], [{"index": 0, "name": "Amp", "class": "Amp"}])
        self.assertEqual(out["sets"][0]["file"], "Improv 2.als")
        self.assertNotIn("path", out["sets"][0])

    def test_state_cached(self):
        self.door.state()
        self.door.state()
        self.assertEqual(len([s for s in SEEN if s[0] == "GET"]), 1)

    def test_mixer_writes_pass(self):
        acts = [{"action": "set_mute", "track": 0, "value": True}, {"action": "set_send", "track": 0, "send": 0, "value": 0.3},
                {"action": "set_param", "track": 0, "device": 0, "param": "Gain", "value": 0.5},
                {"action": "list_params", "track": 0, "device": 0}]
        code, out = self.door.do({"actions": acts})
        self.assertEqual(code, 200)
        self.assertEqual(SEEN[-1][2]["actions"], acts)

    def test_transport_and_build_refused_before_the_mac(self):
        for v in ("play", "stop", "fire_clip", "fire_scene", "record", "create_track", "delete_track", "answer_dialog",
                  "load_clip", "insert_device", "stop_all"):
            code, out = self.door.do({"actions": [{"action": "set_mute", "track": 0, "value": 1}, {"action": v}]})
            self.assertEqual(code, 400, v)
        self.assertEqual(SEEN, [])

    def test_bad_shapes(self):
        for b in ({}, {"actions": []}, {"actions": "x"}, {"actions": [1]},
                  {"actions": [{"action": "set_mute"}] * (cc_live.MAX_ACTIONS + 1)}):
            self.assertEqual(self.door.do(b)[0], 400)

    def test_open_by_id_only(self):
        self.assertEqual(self.door.open({"id": "/Users/h/Music/Improv 2.als"})[0], 400)
        code, out = self.door.open({"id": "improv-2"})
        self.assertEqual(code, 202)
        for _ in range(50):
            if self.door.opening.get("done"):
                break
            time.sleep(0.02)
        self.assertTrue(self.door.opening["done"])
        self.assertEqual(self.calls[-1][1:4], ["/nowhere/live.py", "open", "/Users/h/Music/Improv 2.als"])

    def test_answer_buttons(self):
        self.assertEqual(self.door.answer({"button": 5})[0], 400)
        code, _ = self.door.answer({"button": 0})
        self.assertEqual(code, 200)
        self.assertEqual(SEEN[-1][2]["actions"], [{"action": "answer_dialog", "button": 0}])

    def test_log_has_no_names(self):
        self.door.do({"actions": [{"action": "set_mute", "track": "Secret name", "value": True}]})
        log = (Path(self.tmp.name) / "state" / "live-presses.jsonl").read_text()
        self.assertNotIn("Secret", log)


if __name__ == "__main__":
    unittest.main()
