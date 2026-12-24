#!/usr/bin/env python3
"""Read a shared agent source for ``generate_agents.py``, which reports errors itself."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "scripts"))

from skill_template_grammar import RENDER_ERRORS, read_shared_source


def expand_shared(shared_file: Path) -> str | None:
    """Expand a shared source, or print why it cannot be expanded.

    Returns:
        The text with its partials expanded, or None after a printed error.
    """
    try:
        return str(read_shared_source(shared_file))
    except RENDER_ERRORS as exc:
        print(f"  Error: cannot expand {shared_file}: {exc}", file=sys.stderr)
        return None
