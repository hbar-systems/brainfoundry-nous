"""FOUNDRY-1 (2026-11-29): update_brain.sh and revert_brain.sh copied .env with plain cp, so a
backup took the caller's umask (664 and 644 copies on a member box were readable by the
brain's reasoner user). Every .env copy in the lifecycle scripts is install -m 600 now."""
import os
import re
import stat
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ["scripts/update_brain.sh", "scripts/revert_brain.sh"]


def test_no_plain_cp_of_env():
    for rel in SCRIPTS:
        for n, line in enumerate((ROOT / rel).read_text().splitlines(), 1):
            code = line.split("#", 1)[0]
            if re.search(r"\bcp\b[^|;&]*\.env(\.bak|\s|\"|$)", code) and ".env.example" not in code:
                raise AssertionError(f"{rel}:{n} copies .env with cp: {line.strip()}")


def test_backup_lines_are_owner_only(tmp_path):
    lines = []
    for rel in SCRIPTS:
        lines += [l.strip() for l in (ROOT / rel).read_text().splitlines()
                  if l.strip().startswith("install -m 600") and ".env" in l]
    assert len(lines) == 3, lines
    (tmp_path / ".env").write_text("BRAIN_API_KEY=x\n")
    os.chmod(tmp_path / ".env", 0o664)
    for l in lines:
        cmd = l.split("#", 1)[0]
        if cmd.rstrip().endswith(" .env"):  # the restore line: run it from a backup
            continue
        r = subprocess.run(["bash", "-c", f"umask 002; TS=t; {cmd}"], cwd=tmp_path,
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
    baks = list(tmp_path.glob(".env.bak*"))
    assert len(baks) == 2
    for b in baks:
        assert stat.S_IMODE(b.stat().st_mode) == 0o600, b
