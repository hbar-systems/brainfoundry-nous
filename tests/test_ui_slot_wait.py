"""LABEL-1 (2026-12-04, thread b18d651a): a thread with messages queued while every slot on the box answers
read "idle" next to "queued". The bridge's /cc/state now carries `slot_wait` (tested in
test_cc_bridge.test_box_full_waits_in_line_and_starts_itself); the console's status line shows it instead of idle,
also with the quiet footer, and links the conversations holding the slots."""
from __future__ import annotations

from pathlib import Path

CC = (Path(__file__).resolve().parents[1] / "ui" / "pages" / "cc.js").read_text()


def test_status_line_reads_slot_wait_before_idle():
    i_wait = CC.index("waiting for a free slot ({sw.answering} of {sw.max_runs} answering)")
    i_idle = CC.index("<span>idle{last ?")
    assert i_wait < i_idle                       # the wait branch is checked before the idle one
    assert "srv.thread === cur && srv.slot_wait" in CC   # only this thread's own state
    assert "(active || !footQuiet || (srv && srv.slot_wait))" in CC   # shown with the quiet footer too


def test_answering_threads_are_links():
    seg = CC[CC.index("data-slot-wait"):CC.index("<span>idle{last ?")]
    assert "switchThread({ brain: t.thread, running: true })" in seg
