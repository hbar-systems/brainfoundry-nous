"""tests/test_ui_palette_keys.py: every C.<key> a console page uses is a key of its palette C (SEQ-1124-779e89, 2026-11-29).

The thread list's search box drew white on every dark skin: cc.js set `background: C.surface`, but the palette C had
no `surface` key, so React dropped the undefined background and the browser painted its own white field (seen in the
SKIN-4 shots, 2026-11-24). A missing key fails silently in the browser, so this reads each page's `const C = {...}`
and the C.<key> it uses. `C.x || fallback` counts as used too: the fallback is the bug's hiding place.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

UI = Path(__file__).resolve().parents[1] / "ui"
PAGES = sorted(p for p in (UI / "pages").rglob("*.js") if "const C = {" in p.read_text(encoding="utf-8"))


def palette(src: str) -> tuple[set[str], str]:
    start = src.index("const C = {") + len("const C = ")
    depth = 0
    for i, ch in enumerate(src[start:], start):
        depth += ch == "{"
        depth -= ch == "}"
        if depth == 0:
            block = src[start + 1:i]
            break
    keys = set(re.findall(r"(?:^|[,{\s])([A-Za-z_]\w*)\s*:", block))
    return keys, src[:start] + src[i + 1:]


def test_pages_found():
    assert any(p.name == "cc.js" for p in PAGES)


@pytest.mark.parametrize("page", PAGES, ids=lambda p: str(p.relative_to(UI)))
def test_every_palette_key_used_exists(page):
    keys, rest = palette(page.read_text(encoding="utf-8"))
    used = set(re.findall(r"(?<![\w.$])C\.([A-Za-z_]\w*)", rest))
    assert not used - keys, f"{page.name}: C has no {sorted(used - keys)} (keys: {sorted(keys)})"


def test_thread_search_box_wears_the_skin():
    src = (UI / "pages" / "cc.js").read_text(encoding="utf-8")
    box = src[src.index('aria-label="Search threads"'):][:900]
    m = re.search(r"background:\s*C\.(\w+)", box)
    keys, _ = palette(src)
    assert m and m.group(1) in keys, "the thread search box needs a palette background"
