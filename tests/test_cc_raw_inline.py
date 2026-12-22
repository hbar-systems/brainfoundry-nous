"""The raw door inlines a desk page's own files (NO-SIGNIN-1, 2026-12-22). No network.

hbar 2026-12-22 01:18: the browser's own "This site is asking you to sign in" box over the console while
the Files pane showed out/2026-12-22/sites/index.html (47 <img src="shots/*.png">). A sandboxed page's
sub-requests carry no login, so the front challenged them. The door now hands the page over with its own
folder's scripts, styles and images inside it, and the sandbox header stays.

    pytest tests/test_cc_raw_inline.py -q
"""
from __future__ import annotations

import base64
import importlib.util
import io
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("cc_extras_inline", ROOT / "scripts" / "cc" / "cc_extras.py")
X = importlib.util.module_from_spec(spec); sys.modules["cc_extras_inline"] = X; spec.loader.exec_module(X)

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")


class FakeHandler:
    def __init__(self, headers=None):
        self.headers = headers or {}
        self.status = None; self.hdrs = {}; self.wfile = io.BytesIO()
    def send_response(self, code): self.status = code
    def send_header(self, k, v): self.hdrs[k] = v
    def end_headers(self): pass


def desk(tmp_path):
    out = tmp_path / "out"; site = out / "2026-12-22" / "sites"; (site / "shots").mkdir(parents=True)
    (site / "shots" / "a b.png").write_bytes(PNG)
    (site / "shots" / "c.png").write_bytes(PNG)
    (site / "app.js").write_text("document.body.dataset.ran = 'yes'; var s = '</script>';")
    (site / "style.css").write_text("body { background: url('shots/c.png') } h1 { color: rgb(1, 2, 3) }")
    (site / "favicon.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg'/>")
    (site / "other.html").write_text("<p>other</p>")
    (site / "clip.mp4").write_bytes(b"\0" * 64)
    (out / "secret.png").write_bytes(PNG)                     # on the desk, but above the page's folder
    page = site / "index.html"
    page.write_text(
        "<!doctype html><html><head>"
        "<link rel='stylesheet' href='style.css'><link rel=icon href=\"favicon.svg\">"
        "<style>.x{background:url(shots/c.png)}</style></head><body>"
        "<h1>Every site</h1>"
        "<img src=\"shots/a%20b.png\" alt=a><img src='shots/c.png?v=2'>"
        "<img srcset=\"shots/c.png 1x, shots/a%20b.png 2x\">"
        "<div style=\"background-image:url('shots/c.png')\"></div>"
        "<img src=\"../secret.png\"><img src=\"/etc/passwd\"><img src=\"https://example.com/x.png\">"
        "<img src=\"data:image/png;base64,AAAA\"><img src=\"missing.png\">"
        "<video src=\"clip.mp4\" poster=\"shots/c.png\"></video>"
        "<a href=\"other.html\">other</a>"
        "<script src=\"app.js\" defer></script>"
        "<script>const keep = 'shots/c.png';</script>"
        "</body></html>")
    return out, site, page


def serve(f, p, headers=None):
    h = FakeHandler(headers)
    f.serve(h, str(p))
    return h, h.wfile.getvalue().decode()


def test_page_comes_with_its_own_files_and_the_sandbox(tmp_path):
    out, site, page = desk(tmp_path)
    f = X.Files({"out": str(out)})
    h, body = serve(f, page)
    assert h.status == 200 and h.hdrs["Content-Security-Policy"].startswith("sandbox allow-scripts")
    assert "allow-same-origin" not in h.hdrs["Content-Security-Policy"]
    assert int(h.hdrs["Content-Length"]) == len(body.encode())
    # images, srcset, style attribute, <style>, linked css and its url(), the icon, the poster: all data:
    for gone in ('src="shots/a%20b.png"', "src='shots/c.png?v=2'", "shots/c.png 1x", "url('shots/c.png')",
                 "url(shots/c.png)", "href='style.css'", 'href="favicon.svg"', 'poster="shots/c.png"', 'src="app.js"'):
        assert gone not in body, gone
    assert body.count("data:image/png;base64,") >= 8
    assert "data:image/svg+xml;base64," in body
    assert "h1 { color: rgb(1, 2, 3) }" in body                       # the stylesheet's text
    js = base64.b64encode((site / "app.js").read_bytes()).decode()
    assert f'<script src="data:text/javascript;base64,{js}" defer></script>' in body   # defer kept
    # left alone: above the folder, absolute, remote, data:, missing, video, links, script text
    for kept in ('src="../secret.png"', 'src="/etc/passwd"', 'src="https://example.com/x.png"',
                 'src="data:image/png;base64,AAAA"', 'src="missing.png"', 'src="clip.mp4"',
                 'href="other.html"', "const keep = 'shots/c.png';"):
        assert kept in body, kept


def test_page_without_local_files_is_byte_identical(tmp_path):
    out, site, page = desk(tmp_path)
    plain = site / "plain.html"; plain.write_bytes(b"<p>hi <img src='https://x.org/a.png'></p>")
    h, body = serve(X.Files({"out": str(out)}), plain)
    assert body == "<p>hi <img src='https://x.org/a.png'></p>"


def test_range_request_and_base_tag_stream_as_they_are(tmp_path):
    out, site, page = desk(tmp_path)
    f = X.Files({"out": str(out)})
    h, body = serve(f, page, {"Range": "bytes=0-"})
    assert h.status == 206 and 'src="shots/a%20b.png"' in body
    based = site / "based.html"; based.write_text("<base href='/x/'><img src='shots/c.png'>")
    assert serve(f, based)[1] == "<base href='/x/'><img src='shots/c.png'>"


def test_symlink_out_of_the_roots_is_not_inlined(tmp_path):
    out, site, page = desk(tmp_path)
    outside = tmp_path / "private.png"; outside.write_bytes(PNG)
    os.symlink(outside, site / "shots" / "link.png")
    leak = site / "leak.html"; leak.write_text("<img src='shots/link.png'>")
    assert serve(X.Files({"out": str(out)}), leak)[1] == "<img src='shots/link.png'>"


def test_size_caps(tmp_path, monkeypatch):
    out, site, page = desk(tmp_path)
    monkeypatch.setattr(X, "INLINE_ASSET_MAX", 10)
    h, body = serve(X.Files({"out": str(out)}), page)
    assert 'src="shots/a%20b.png"' in body                             # too big: left as a reference
    assert 'src="app.js"' in body and "dataset.ran" not in body


def test_only_a_folder_of_its_own_on_the_desk(tmp_path):
    """Security review 2026-12-22: inlining hands the page's script its folder. Only pages the reasoner or
    the owner wrote get it: <out>/<date>/<folder>/. Not an app's files.save (<out>/<date>/<name>), not in/
    (uploads), not the world."""
    out, site, page = desk(tmp_path)
    inbox = tmp_path / "in"; (inbox / "2026-12-22" / "x").mkdir(parents=True)
    world = tmp_path / "world"; (world / "ops" / "x").mkdir(parents=True)
    f = X.Files({"out": str(out), "in": str(inbox), "world": str(world)})
    for folder in (out / "2026-12-22", inbox / "2026-12-22" / "x", world / "ops" / "x", out / "2026-12-22" / ".hid" / "x"):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "a.png").write_bytes(PNG)
        pg = folder / "p.html"; pg.write_text("<img src='a.png'>")
        assert serve(f, pg)[1] == "<img src='a.png'>", folder
    assert "data:image/png" in serve(f, page)[1]


def test_in_nested_inside_the_desk_is_still_not_inlined(tmp_path):
    out, site, page = desk(tmp_path)
    inbox = out / "2026-12-22" / "inbox"; (inbox / "x").mkdir(parents=True)
    (inbox / "x" / "a.png").write_bytes(PNG)
    pg = inbox / "x" / "p.html"; pg.write_text("<img src='a.png'>")
    assert serve(X.Files({"out": str(out), "in": str(inbox)}), pg)[1] == "<img src='a.png'>"


def test_only_page_parts_never_notes_data_or_dot_files(tmp_path):
    out, site, page = desk(tmp_path)
    (site / "notes.json").write_text('{"k": 1}')
    (site / "keys.md").write_text("secret")
    (site / ".env.js").write_text("var k = 1")
    (site / ".hid").mkdir(); (site / ".hid" / "a.png").write_bytes(PNG)
    pg = site / "probe.html"
    src = ("<script src='notes.json'></script><link rel=stylesheet href='keys.md'><img src='keys.md'>"
           "<script src='.env.js'></script><img src='.hid/a.png'><img src='shots/c.png'>")
    pg.write_text(src)
    body = serve(X.Files({"out": str(out)}), pg)[1]
    assert body.replace(body[body.index("<img src=\"data:"):], "") == src.replace("<img src='shots/c.png'>", "")
    assert '{"k": 1}' not in body and "secret" not in body and "var k" not in body


def test_attribute_values_are_escaped(tmp_path):
    out, site, page = desk(tmp_path)
    pg = site / "esc.html"
    pg.write_text("<img srcset='shots/c.png 1x, x\"onerror=alert(1) 2x'>"
                  "<link rel=stylesheet media='x\"onload=y' href='style.css'>")
    body = serve(X.Files({"out": str(out)}), pg)[1]
    assert '"onerror' not in body and "&quot;onerror" in body
    assert '<style media="x&quot;onload=y">' in body
