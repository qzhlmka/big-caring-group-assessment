"""Read settings such as ANTHROPIC_API_KEY from a .env file at the repo root.

Lines are KEY=value (optionally quoted, optionally starting with `export `);
blank lines and lines starting with # are skipped. A variable already set in
the real environment wins over the file. Values are never printed.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import List


def load_env(path: Path) -> List[str]:
    """Set variables from `path` that aren't set yet. Returns their names."""
    if not path.is_file():
        return []
    loaded = []
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export "):].lstrip()
        name, value = (part.strip() for part in line.split("=", 1))
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        elif " #" in value:
            value = value.split(" #", 1)[0].rstrip()  # trailing comment
        if not name.isidentifier() or not value or name in os.environ:
            continue
        os.environ[name] = value
        loaded.append(name)
    return loaded
