"""tests/test_cc_upload_502.py: attachments survive a busy box (UPLOAD-502-1, 2026-12-05).

hbar 2026-12-05 ~21:20Z, two days before the defense: screenshots attached in the console answered 502 while jobs held
the box at load 11 to 15. Cause: the bridge listened with the stdlib queue of 5; bursts overflowed it and Caddy's 3 s
dial limit turned the dropped connections into 502s. Checks: the server class queues 512 and is used; the page tries
an upload again on 502/503/504 or a dropped connection, and not on a real refusal.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_bridge_server_queues_many_waiting_connections():
    s = (ROOT / "scripts/cc/cc-bridge.py").read_text()
    m = re.search(r"class BridgeServer\(ThreadingHTTPServer\):.*?request_queue_size = (\d+)", s, re.S)
    assert m and int(m.group(1)) >= 128
    assert "httpd = BridgeServer((BIND, PORT), Handler)" in s
    assert "httpd = ThreadingHTTPServer(" not in s


def test_page_retries_an_upload_on_a_proxy_hiccup_only():
    s = (ROOT / "ui/lib/bigUpload.js").read_text()
    assert "for (let i = 0; i < 4; i++)" in s
    assert "[502, 503, 504].includes(r.status)" in s
    assert "if (![502, 503, 504].includes(r.status)) return { ok: false, error: last }" in s
