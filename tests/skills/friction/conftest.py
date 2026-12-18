"""Put the friction scripts and shared bodies on sys.path for module-name imports."""

from __future__ import annotations

import sys
from pathlib import Path

SCRIPTS_DIR = (
    Path(__file__).resolve().parents[3] / "src" / "claude" / "skills" / "friction" / "scripts"
)

for path in (SCRIPTS_DIR, Path(__file__).resolve().parent):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))
