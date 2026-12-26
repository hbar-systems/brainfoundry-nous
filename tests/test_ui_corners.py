"""tests/test_ui_corners.py: every fixed element of the console is either a corner member or a known full layer
(CORNERS-1, 2026-12-03).

hbar 2026-12-03: "these issues in corners should never happen across the system". A small fixed element placed
with its own left/right/top/bottom is how the "1 answer ready" chip came to sit on the wall/columns switch. So:
  - every file under ui/ that writes position: fixed is listed here with how many of those are full layers (veils,
    side panels, full pages, a parked player off screen, decoration that takes no press); every other fixed element
    in it must be a corner member (a useCorner(...) call in the same file);
  - corner members carry no left/right/top/bottom of their own (the registry writes those);
  - ui/lib/corners.js keeps its rules (stacking, safe-area insets, the climb over page controls, the other corner).
A new fixed element fails here until it joins ui/lib/corners.js or is listed as a layer with its reason.
The browser half is tests/browser/test_corners.py.
"""
from __future__ import annotations

import re
from pathlib import Path

UI = Path(__file__).resolve().parents[1] / "ui"
FIXED = re.compile(r"position:\s*['\"]?fixed")
USE = re.compile(r"\buseCorner\(\s*")

# file -> (full layers, why); members are counted from useCorner calls
LAYERS = {
    "components/Nav.js": (1, "the nav bar across the top"),
    "components/Spiders.js": (1, "a canvas over the page that takes no press"),
    "components/WallEnter.js": (1, "the phone's veil for a system's door"),
    "components/WallRead.js": (1, "the veil under an answer card on the wall"),
    "lib/listen.js": (1, "the YouTube player's host, laid over the radio strip's square or parked off screen"),
    "lib/tape/tape.js": (2, "the tape page's background light and grain, no press"),
    "pages/apps/[id].js": (1, "an app's full page under the nav"),
    "pages/cc.js": (6, "two veils, the full-screen and the under-nav thread page; the terminal dock full screen and parked off screen while hidden (TERM-PANE-1)"),
    "pages/chat.js": (5, "side drawer, its scrim, three veils"),
    "pages/files.js": (3, "the full-screen viewer, the full-screen picture and its close inside it"),
    "pages/settings.js": (1, "a veil"),
    "pages/sing.js": (1, "the drop veil"),
    "pages/take.js": (1, "the drop veil"),
    "pages/systems/index.js": (3, "the phone's full-screen pane (three rules of one panel)"),
    "pages/systems/v1.js": (1, "the phone's full-screen pane (archived look)"),
    "pages/systems/v2.js": (2, "the phone's full-screen pane (archived look)"),
    "pages/wall.js": (1, "the phone's full-screen thread"),
    "pages/welcome.js": (1, "the welcome film, full screen"),
}
MEMBERS = {
    "components/SidesFooter.js": ["'bl'"],
    "components/HelpButton.js": ["'br'", "'br'"],
    "components/YoursDock.js": ["bottom != null ? 'br' : 'tr'"],
    "components/ListenStrip.js": ["corner"],
    "pages/_app.js": ["'bl'"],
    "pages/chat.js": ["'tr'", "'tr'"],
}


def _files():
    for p in sorted(UI.rglob("*.js")):
        rel = p.relative_to(UI).as_posix()
        if rel.startswith(("node_modules/", ".next/")) or rel == "lib/corners.js":
            continue
        yield rel, p.read_text(encoding="utf-8")


def test_every_fixed_element_is_a_member_or_a_known_layer():
    seen = {}
    for rel, src in _files():
        n = len(FIXED.findall(src))
        if not n:
            continue
        members = len(USE.findall(src))
        layers = LAYERS.get(rel, (0, ""))[0]
        seen[rel] = (n, members, layers)
        assert n == members + layers, (
            f"{rel}: {n} position:fixed, {members} corner member(s), {layers} listed layer(s). A small fixed element "
            "joins a corner stack (ui/lib/corners.js useCorner); a full layer is listed in LAYERS with its reason.")
    for rel in LAYERS:
        assert rel in seen, f"{rel} is listed as having fixed layers but has none now: drop it from LAYERS"


def test_members_are_where_they_should_be():
    for rel, corners in MEMBERS.items():
        src = (UI / rel).read_text(encoding="utf-8")
        calls = re.findall(r"\buseCorner\(([^,]+),", src)
        assert [c.strip() for c in calls] == corners, (rel, calls)


def test_members_place_nothing_themselves():
    """The registry writes left/right/top/bottom; a member's own style must not fight it."""
    side = re.compile(r"\b(left|right|top|bottom):\s*['\"`]?(calc|\d|env)")
    for rel in ["components/SidesFooter.js", "pages/_app.js"]:
        src = (UI / rel).read_text(encoding="utf-8")
        i = src.index("useCorner(")
        block = src[i:i + 1500]
        style = block[block.index("style={{"):block.index("}}", block.index("style={{"))]
        assert not side.search(style), (rel, style)
    help_src = (UI / "components/HelpButton.js").read_text(encoding="utf-8")
    assert "[side]" not in help_src and "clearSpot" not in help_src
    dock = (UI / "components/YoursDock.js").read_text(encoding="utf-8")
    assert ".yd{position:fixed;z-index" in dock and "right:14px" not in dock and "top: top + 'px'" not in dock
    strip = (UI / "components/ListenStrip.js").read_text(encoding="utf-8")
    assert "cornerStyle" not in strip and "active: !moving" in strip


def test_registry_rules():
    src = (UI / "lib/corners.js").read_text(encoding="utf-8")
    for need in ("env(safe-area-inset-", "controlRects", "CLIMB = 0.6", "GROW_MIN = 120", "MIRROR", "--corner-room",
                 "placed.filter(r => overlaps(pad(me), r))", "ResizeObserver", "'cc-corners'", "nav.bf-nav"):
        assert need in src, need
    # the growing members read their room
    assert "var(--corner-room" in (UI / "components/YoursDock.js").read_text(encoding="utf-8")
    assert "var(--corner-room" in (UI / "components/HelpButton.js").read_text(encoding="utf-8")
    assert "after: 'ask-hbar'" in (UI / "components/HelpButton.js").read_text(encoding="utf-8")


# CORNERS-2 (hbar 2026-12-04, the "1 answer ready" chip on the text he was typing on /talk: "i thought we would take
# care of corner items?"): every bottom bar where he types is an obstacle of the corner stacks.
OBSTACLES = {
    "pages/cc.js": "the /talk composer row",
    "pages/chat.js": "the old /chat input bar",
    "pages/wall.js": "a wall tile's line",
    "components/WallOrbit.js": "the orbit's type-to-the-brain line",
    "components/WallEnter.js": "a system door's own message box",
}


def test_bottom_bars_are_obstacles():
    for rel, what in OBSTACLES.items():
        assert "data-corner-obstacle=" in (UI / rel).read_text(encoding="utf-8"), f"{rel}: {what} lost data-corner-obstacle"


def test_obstacle_rules():
    src = (UI / "lib/corners.js").read_text(encoding="utf-8")
    assert "[data-corner-obstacle]" in src
    assert "const placed = obstacleRects()" in src, "obstacles must be hard from the start of the pass"
    assert "hits.every(r => r.ob)" in src, "a climb over an obstacle must not count against CLIMB"
    assert "cornerCrowded" in src, "a member with no place clear of the bars is hidden, never put on one"
    assert "ro.observe(e)" in src, "an obstacle's size is watched (a composer that grows lifts the stack at once)"
    cc = (UI / "pages/cc.js").read_text(encoding="utf-8")
    assert 'data-corner-obstacle="composer-foot"' in cc, "the links under the /talk composer belong to the bar"
    assert "maxHeight: paneMode ? '132px' : '50vh'" in cc, "the /talk composer stops at half the window"
