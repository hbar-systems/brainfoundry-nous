"""The tailnet page door (scripts/cc/cc_tailnet_door.py, the bridge's /tailnet-door routes, the Settings
switch). Created 2026-11-29 (TAILNET-DOOR-1). Loopback sockets only; no tailnet needed (a test-only range
lets 127.0.0.1 stand in for the tailnet address; the bridge never passes one).

    pytest tests/test_cc_tailnet_door.py -v
"""
from __future__ import annotations

import http.client
import ipaddress
import json
import os
import pathlib
import socket
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "cc"))
import cc_tailnet_door as T  # noqa: E402

LOOP = (ipaddress.ip_network("127.0.0.0/8"),)


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


@pytest.fixture
def site(tmp_path):
    root = tmp_path / "rooms"
    (root / "game" / "js").mkdir(parents=True)
    (root / "game" / "index.html").write_text("<h1>game</h1>")
    (root / "game" / "js" / "main.js").write_text("console.log(1)")
    (root / "game" / "data.json").write_text("{}")
    (root / "game" / "pic.png").write_bytes(b"\x89PNG")
    (root / "game" / "weird.zzq").write_bytes(b"x")
    (root / "emptydir").mkdir()
    (root / ".hidden").write_text("no")
    (root / "game" / ".env").write_text("SECRET=1")
    (root / "game" / "secrets.json").write_text("{}")
    (root / "game" / "id_ed25519").write_text("key")
    (root / "game" / "server.pem").write_text("pem")
    outside = tmp_path / "outside.txt"
    outside.write_text("outside")
    (tmp_path / "outdir").mkdir()
    (tmp_path / "outdir" / "x.html").write_text("x")
    os.symlink(outside, root / "game" / "link.txt")
    os.symlink(tmp_path / "outdir", root / "linkdir")
    os.symlink(root / "game" / "index.html", root / "game" / "inside-link.html")
    return root


def _door(tmp_path, site, addr="127.0.0.1", ranges=LOOP, member="", peers=("127.0.0.1",)):
    d = T.Door(tmp_path / "state", site, port=_free_port(), address_fn=lambda: addr, ranges=ranges, member=member,
               names_fn=lambda: [], devices_fn=lambda: [])
    if peers:
        d.set_peers(list(peers))
    return d


def _req(door, method, path, addr="127.0.0.1"):
    c = http.client.HTTPConnection(addr, door.port, timeout=5)
    c.putrequest(method, path, skip_accept_encoding=True)  # path sent raw: no client-side normalising
    c.endheaders()
    r = c.getresponse()
    body = r.read()
    c.close()
    return r.status, dict(r.getheaders()), body


@pytest.fixture
def open_door(tmp_path, site):
    d = _door(tmp_path, site)
    d.set_on(True)
    assert d.running(), d.error
    yield d
    d.stop()


# ---- the address ----

def test_tailnet_ranges_only():
    assert T.tailnet_ok("100.97.177.63")
    assert T.tailnet_ok("100.64.0.1") and T.tailnet_ok("100.127.255.254")
    assert T.tailnet_ok("fd7a:115c:a1e0::1")
    for bad in ("0.0.0.0", "::", "127.0.0.1", "::1", "100.128.0.1", "100.63.255.255", "8.8.8.8",
                "62.238.40.248", "192.168.1.10", "", "100.97.177.0/24", "localhost"):
        assert not T.tailnet_ok(bad), bad
    assert not T.tailnet_ok("0.0.0.0", LOOP + (ipaddress.ip_network("0.0.0.0/8"),))


def test_detect_address_prefers_setting():
    assert T.detect_address({"CC_TAILNET_DOOR_ADDR": "100.97.177.63"}) == "100.97.177.63"


@pytest.mark.parametrize("addr", ["0.0.0.0", "8.8.8.8", "127.0.0.1", "", "not-an-ip"])
def test_refuses_to_start_off_the_tailnet(tmp_path, site, addr):
    d = T.Door(tmp_path / "state", site, port=_free_port(), address_fn=lambda: addr)  # real tailnet ranges
    v = d.set_on(True)
    assert not d.running() and v["running"] is False and v["error"]
    assert v["on"] is True  # the owner's wish is kept; the door says why it is not open


def test_refuses_when_tailnet_address_absent_from_box(tmp_path, site):
    # an address in the tailnet range that no interface here holds: bind fails, the door stays shut
    d = T.Door(tmp_path / "state", site, port=_free_port(), address_fn=lambda: "100.66.66.66",
               names_fn=lambda: [], devices_fn=lambda: [])
    d.set_peers(["100.116.0.1"])
    d.set_on(True)
    assert not d.running() and "cannot bind" in d.error


def test_binds_only_the_given_address(open_door):
    host, port = open_door.httpd.server_address[:2]
    assert host == "127.0.0.1" and port == open_door.port
    # nothing on another local address for this port (not a wildcard bind)
    s = socket.socket()
    s.settimeout(1)
    try:
        assert s.connect_ex(("127.0.0.2", open_door.port)) != 0
    finally:
        s.close()


def test_real_tailnet_bind_if_present(tmp_path, site):
    addr = T.detect_address()
    if not T.tailnet_ok(addr):
        pytest.skip("no tailnet address on this machine")
    d = T.Door(tmp_path / "state", site, port=_free_port(), address_fn=lambda: addr)
    d.set_peers([addr])   # the box's own address: a connection from here comes from it
    try:
        d.set_on(True)
        if not d.running():
            pytest.skip(f"tailnet address not bindable here: {d.error}")
        assert d.httpd.server_address[0] == addr
        st, _, body = _req(d, "GET", "/game/", addr)
        assert st == 200 and body == b"<h1>game</h1>"
    finally:
        d.stop()


# ---- off by default, the switch, stop ----

def test_off_by_default(tmp_path, site):
    d = _door(tmp_path, site)
    assert d.wanted() is False and not d.running()
    d.boot()
    assert not d.running()
    v = d.view()
    assert v["on"] is False and v["running"] is False and v["url"] == "" and v["requests"] == []


def test_switch_persists_and_boot_reopens(tmp_path, site):
    d = _door(tmp_path, site)
    d.set_on(True)
    port = d.port
    d.stop()  # the bridge went away
    assert not d.running()
    again = T.Door(tmp_path / "state", site, port=port, address_fn=lambda: "127.0.0.1", ranges=LOOP)
    again.boot()
    try:
        assert again.running()
    finally:
        again.stop()
    st = json.loads((tmp_path / "state" / "tailnet-door.json").read_text())
    assert st["on"] is True
    assert oct((tmp_path / "state" / "tailnet-door.json").stat().st_mode & 0o777) == "0o600"


def test_stop_takes_effect_at_once(open_door):
    assert _req(open_door, "GET", "/game/")[0] == 200
    v = open_door.set_on(False)
    assert v["on"] is False and v["running"] is False and not open_door.running()
    s = socket.socket()
    s.settimeout(1)
    try:
        assert s.connect_ex(("127.0.0.1", open_door.port)) != 0
    finally:
        s.close()


def test_switch_takes_only_booleans(tmp_path, site):
    d = _door(tmp_path, site)
    for bad in ("yes", 1, None, "true"):
        with pytest.raises(ValueError):
            d.set_on(bad)
    assert not d.running()


def test_member_brain_never_opens(tmp_path, site):
    d = _door(tmp_path, site, member="paul")
    with pytest.raises(ValueError):
        d.set_on(True)
    (tmp_path / "state").mkdir(exist_ok=True)
    (tmp_path / "state" / "tailnet-door.json").write_text('{"on": true}')
    d.boot()
    assert not d.running()


# ---- what it serves ----

def test_serves_files_with_types(open_door):
    st, h, body = _req(open_door, "GET", "/game/")
    assert st == 200 and body == b"<h1>game</h1>" and h["Content-Type"].startswith("text/html")
    assert _req(open_door, "GET", "/game/js/main.js")[1]["Content-Type"].startswith("text/javascript")
    assert _req(open_door, "GET", "/game/data.json")[1]["Content-Type"] == "application/json"
    assert _req(open_door, "GET", "/game/pic.png")[1]["Content-Type"] == "image/png"
    assert _req(open_door, "GET", "/game/weird.zzq")[1]["Content-Type"] == "application/octet-stream"
    assert _req(open_door, "GET", "/game/index.html?x=1#y")[0] == 200


def test_safe_headers_no_cors(open_door):
    _, h, _ = _req(open_door, "GET", "/game/index.html")
    assert h["X-Content-Type-Options"] == "nosniff" and h["Referrer-Policy"] == "no-referrer"
    assert not any(k.lower().startswith("access-control") for k in h)
    assert "Python" not in h.get("Server", "")


def test_no_directory_listing(open_door):
    assert _req(open_door, "GET", "/emptydir/")[0] == 404
    assert _req(open_door, "GET", "/emptydir")[0] == 404
    assert _req(open_door, "GET", "/")[0] == 404     # the folder itself has no index.html: no listing


@pytest.mark.parametrize("path", [
    "/../outside.txt", "/game/../../outside.txt", "/%2e%2e/outside.txt", "/%2E%2E%2Foutside.txt",
    "/game/%2e%2e/%2e%2e/outside.txt", "/%252e%252e/outside.txt", "/..%2foutside.txt", "/..%5coutside.txt",
    "/game\\..\\..\\outside.txt", "/game/%00index.html", "//etc/passwd", "/game//index.html",
    "/./game/index.html", "/%c0%ae%c0%ae/outside.txt", "/game/link.txt", "/linkdir/x.html", "/linkdir/",
    "/game/inside-link.html", "http://evil/../outside.txt",
])
def test_refuses_paths_out_of_the_folder(open_door, path):
    st, _, body = _req(open_door, "GET", path)
    assert st in (404, 421) and b"outside" not in body and b"root:" not in body, path


@pytest.mark.parametrize("path", ["/.hidden", "/game/.env", "/game/%2eenv", "/game/secrets.json", "/game/id_ed25519",
                                  "/game/server.pem", "/.git/config"])
def test_refuses_dotfiles_and_secret_names(open_door, path):
    assert _req(open_door, "GET", path)[0] == 404, path


@pytest.mark.parametrize("method", ["POST", "PUT", "DELETE", "PATCH", "OPTIONS", "TRACE"])
def test_get_and_head_only(open_door, site, method):
    st, h, _ = _req(open_door, method, "/game/index.html")
    assert st == 405 and h.get("Allow") == "GET, HEAD"
    assert (site / "game" / "index.html").read_text() == "<h1>game</h1>"


def test_head_has_no_body(open_door):
    st, h, body = _req(open_door, "HEAD", "/game/index.html")
    assert st == 200 and body == b"" and h["Content-Length"] == "13"


def test_request_log_keeps_twenty_paths_no_bodies(open_door):
    for i in range(25):
        _req(open_door, "GET", f"/game/?n={i}")
    _req(open_door, "POST", "/game/")
    reqs = open_door.view()["requests"]
    assert len(reqs) == 20
    assert reqs[0]["method"] == "POST" and reqs[0]["status"] == 405
    assert set(reqs[0]) == {"at", "method", "path", "status"}   # no client address, no headers, no body
    assert reqs[1]["path"] == "/game/?n=24"


def test_view_shape(open_door):
    v = open_door.view()
    assert v["on"] and v["running"] and v["address"] == "127.0.0.1"
    assert v["url"] == f"http://127.0.0.1:{open_door.port}/" and v["folder"].endswith("rooms") and v["error"] == ""


# ---- the bridge and the page ----

def test_bridge_routes_and_boot_are_wired():
    src = (ROOT / "scripts" / "cc" / "cc-bridge.py").read_text()
    assert "import cc_tailnet_door" in src
    assert 'route == "/tailnet-door"' in src and 'route == "/tailnet-door/switch"' in src
    assert "TAILNET_DOOR.boot()" in src
    assert "member=MEMBER" in src
    # the switch route sits after the operator-token check of do_POST, like /presses
    post = src[src.index("    def do_POST(self)"):]
    assert post.index("not self._operator_ok()") < post.index('route == "/tailnet-door/switch"')
    get = src[src.index("    def do_GET(self)"):src.index("    def do_POST(self)")]
    assert get.index("not self._operator_ok()") < get.index('route == "/tailnet-door"')


def test_bridge_door_off_by_default(monkeypatch, tmp_path):
    from tests.test_cc_bridge import _load
    monkeypatch.delenv("CC_TAILNET_DOOR_ADDR", raising=False)
    m = _load(monkeypatch, tmp_path, with_key=False)
    v = m.TAILNET_DOOR.view()
    assert v["on"] is False and v["running"] is False
    assert v["folder"] == str(m.OUT_DIR / "rooms") and v["port"] == T.DEFAULT_PORT


def test_settings_page_has_the_switch_and_stop():
    page = (ROOT / "ui" / "pages" / "settings.js").read_text()
    assert "function TailnetDoorPanel()" in page and "<TailnetDoorPanel />" in page
    assert "'/cc/tailnet-door/switch'" in page and ">Stop</button>" in page


def test_template_carries_no_instance_names():
    src = (ROOT / "scripts" / "cc" / "cc_tailnet_door.py").read_text()
    for word in ("hbar", "100.97.177.63", "/home/hands"):
        assert word not in src


# ---- TAILNET-PUSH-1 (2026-11-29): the adversarial review's fixes ----

def _raw(door, data: bytes, addr="127.0.0.1", wait=5.0) -> bytes:
    s = socket.create_connection((addr, door.port), timeout=wait)
    try:
        s.sendall(data)
        out = b""
        while True:
            try:
                b = s.recv(65536)
            except (socket.timeout, ConnectionResetError):
                break
            if not b:
                break
            out += b
        return out
    finally:
        s.close()


def test_no_device_picked_means_closed(tmp_path, site):
    d = _door(tmp_path, site, peers=())
    v = d.set_on(True)
    assert not d.running() and "no device picked" in v["error"]
    v = d.set_peers(["127.0.0.1"])          # picking a device opens the door the owner left on
    assert d.running() and v["peers"] == ["127.0.0.1"]
    d.stop()


def test_unpicked_device_is_closed_unread(tmp_path, site):
    d = _door(tmp_path, site, peers=("127.0.0.9",))   # a picked device, but not this one
    d.set_on(True)
    assert d.running()
    try:
        assert _raw(d, b"GET /game/index.html HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n") == b""
        assert d.view()["refused"] >= 1 and d.view()["requests"] == []
    finally:
        d.stop()


@pytest.mark.parametrize("bad", [["0.0.0.0"], ["8.8.8.8"], ["100.64.0.0/10"], [1], "127.0.0.1", ["x"] * 40])
def test_peers_take_single_tailnet_addresses_only(tmp_path, site, bad):
    d = T.Door(tmp_path / "state", site, port=_free_port(), names_fn=lambda: [], devices_fn=lambda: [])
    with pytest.raises(ValueError):
        d.set_peers(bad)


def test_hand_edited_peers_are_rechecked(tmp_path, site):
    d = _door(tmp_path, site)
    d.state_file.write_text(json.dumps({"on": True, "peers": ["0.0.0.0", "8.8.8.8", "127.0.0.1"]}))
    assert d.peers() == ["127.0.0.1"]


@pytest.mark.parametrize("host,ok", [
    ("100.97.1.2", True), ("100.97.1.2:8800", True), ("box.tail1.ts.net", True), ("box.tail1.ts.net.:8800", True),
    ("BOX", True), ("evil.example", False), ("100.97.1.2:9999", False), ("100.97.1.2.evil.example", False),
    ("", False), ("[fd7a::1]:8800", False), ("100.97.1.2:8800:1", False),
])
def test_host_check(host, ok):
    assert T.host_ok(host, "100.97.1.2", 8800, ["box.tail1.ts.net", "box"]) is ok


def test_dns_rebinding_host_refused(open_door):
    out = _raw(open_door, b"GET /game/index.html HTTP/1.1\r\nHost: rebind.evil.example\r\n\r\n")
    assert out.startswith(b"HTTP/1.1 421") and b"<h1>game</h1>" not in out
    out = _raw(open_door, b"GET /game/index.html HTTP/1.1\r\n\r\n")       # no Host at all
    assert out.startswith(b"HTTP/1.1 421")
    host = f"127.0.0.1:{open_door.port}".encode()
    assert b"<h1>game</h1>" in _raw(open_door, b"GET /game/index.html HTTP/1.1\r\nHost: " + host + b"\r\n\r\n")


def test_idle_connection_is_cut(open_door):
    import time as _t
    t0 = _t.time()
    s = socket.create_connection(("127.0.0.1", open_door.port), timeout=30)
    s.sendall(b"GET /game/index.html HTTP/1.1\r\n")   # never finishes the headers
    try:
        s.recv(10)
    except (ConnectionResetError, socket.timeout):
        pass
    s.close()
    assert _t.time() - t0 < T.SOCK_TIMEOUT + 5     # cut by the door's timeout, not held


def test_connection_cap(open_door, monkeypatch):
    held = [socket.create_connection(("127.0.0.1", open_door.port), timeout=5) for _ in range(T.MAX_CONN)]
    try:
        import time as _t
        _t.sleep(0.5)
        assert _raw(open_door, b"GET /game/index.html HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n", wait=3) == b""
    finally:
        for s in held:
            s.close()
    import time as _t
    _t.sleep(0.5)
    host = f"127.0.0.1:{open_door.port}".encode()
    assert b"<h1>game</h1>" in _raw(open_door, b"GET /game/index.html HTTP/1.1\r\nHost: " + host + b"\r\n\r\n")


def test_hardlink_refused(open_door, site, tmp_path):
    secret = tmp_path / "creds-outside"
    secret.write_text("outside-secret")
    os.link(secret, site / "game" / "copy.txt")
    st, _, body = _req(open_door, "GET", "/game/copy.txt")
    assert st == 404 and b"outside-secret" not in body


def test_open_inside_refuses_a_swap_after_the_check(site, tmp_path):
    real = T.resolve(site, "/game/data.json")
    assert real is not None
    os.unlink(real)
    os.symlink(tmp_path / "outside.txt", real)     # swapped between the check and the open
    assert T.open_inside(site, real) is None
    fifo_dir = site / "game" / "js"
    real2 = T.resolve(site, "/game/js/main.js")
    os.unlink(real2)
    os.mkfifo(real2)                               # a FIFO would block a plain open()
    assert T.open_inside(site, real2) is None
    os.rename(fifo_dir, site / "game" / "js-old")
    os.symlink(tmp_path / "outdir", fifo_dir)      # a folder on the way swapped for a link
    assert T.open_inside(site, fifo_dir / "x.html") is None


def test_bridge_has_the_peers_route():
    src = (ROOT / "scripts" / "cc" / "cc-bridge.py").read_text()
    i_tok = src.index('not self._operator_ok():\n            self._send(403, {"error": "operator token missing')
    assert src.index('route == "/tailnet-door/peers"') > i_tok


def test_settings_has_the_device_picker():
    js = (ROOT / "ui" / "pages" / "settings.js").read_text()
    assert "/cc/tailnet-door/peers" in js and "Who may open it" in js
