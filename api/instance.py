"""instance.py: the one folder an instance keeps its own configuration in (EXTEND-1, 2026-12-19).

hbar 2026-12-19: one canonical core; forks are the exit right; variation goes through apps, packs, extensions
and config. Before this, a brain that needed its own federation peers carried a docker-compose.override.yml line
that bind-mounted one file over the image's code tree (elena, university, nous), and an instance's own pack had
to be written into the tracked brain-apps/packs/ folder.

The folder is `instance/` in the checkout, mounted read-only into the api at /app/instance (docker-compose.yml).
Git ignores everything in it except README.md and examples/, so an Update never touches it and a pull never
conflicts with it. The admin (the checkout's owner) writes it; the api only reads it.

  instance/known_peers.toml   federation peers this brain pins (api/identity/peers.py reads it when present)
  instance/packs/<name>.json  packs of this instance, beside the shipped ones (api/apps.py); a shipped pack's
                              name always wins, so an instance can add packs but never replace base or another
                              shipped pack

Only regular files directly at those paths are read; a symlink is refused (it could point anywhere the api can
read). Nothing here can change code, routes, permissions or the sandbox.
"""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Optional

INSTANCE_ENV = "BRAIN_INSTANCE_DIR"
_DEFAULT = "/app/instance"
NAME_RE = re.compile(r"^[a-z][a-z0-9-]{0,63}$")


def instance_dir() -> Path:
    return Path(os.getenv(INSTANCE_ENV, "").strip() or _DEFAULT)


def _regular(p: Path) -> Optional[Path]:
    try:
        if p.is_symlink() or not p.is_file():
            return None
    except OSError:
        return None
    return p


def instance_file(name: str) -> Optional[Path]:
    """instance/<name> when it is a regular file (no folders, no symlinks), else None."""
    if not name or "/" in name or name.startswith("."):
        return None
    return _regular(instance_dir() / name)


def instance_packs_dir() -> Path:
    return instance_dir() / "packs"


def instance_pack_path(name: str) -> Optional[Path]:
    """instance/packs/<name>.json when the name is a plain pack name and the file is regular."""
    if not NAME_RE.match(name or ""):
        return None
    d = instance_packs_dir()
    try:
        if d.is_symlink():
            return None
    except OSError:
        return None
    return _regular(d / f"{name}.json")


def instance_pack_names() -> list[str]:
    d = instance_packs_dir()
    try:
        if d.is_symlink() or not d.is_dir():
            return []
        return sorted(p.stem for p in d.glob("*.json") if NAME_RE.match(p.stem) and _regular(p))
    except OSError:
        return []
