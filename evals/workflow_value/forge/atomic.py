"""One atomic file write, shared by the harness and the stand-in forge. Standard library only."""

from __future__ import annotations

import os
import threading
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path


def atomic_write(path: Path, text: str) -> None:
    """Write `text` to `path` through a temp file in the same folder, then rename it.

    A reader sees the old file or the new file, never a torn one. The temp name carries the
    process and thread ids, so two writers never share one.
    """
    tmp = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)
