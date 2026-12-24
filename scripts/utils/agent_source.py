"""Read an agent prompt for the eval runners that take any agent name.

This stays out of ``scripts/eval/_eval_common.py``: the evidence check for skill
rewrites walks the imports of that module and refuses a dynamic one.
"""

from __future__ import annotations

import importlib
import re
import sys
from pathlib import Path


def read_agent_source(path: Path) -> str:
    """Read an agent's ``.shared.md`` as the generator renders it (issue #8117).

    A raw read of a file that includes its body would send the model a tag. The
    renderer needs ``chevron``, so it loads only for a text that holds a partial tag:
    the eval docs start these scripts with a plain ``python3``.

    Returns:
        The text with its partials expanded.

    Raises:
        ValueError: a partial cannot be expanded, or the renderer cannot be loaded.
    """
    text = path.read_text(encoding="utf-8")
    if re.search(r"\{\{\s*>", text) is None:
        return text
    build_scripts = str(Path(__file__).resolve().parents[2] / "build" / "scripts")
    if build_scripts not in sys.path:
        sys.path.insert(0, build_scripts)
    try:
        grammar = importlib.import_module("skill_template_grammar")
    except ImportError as exc:
        problem = f"cannot load the partial renderer for {path}: {exc}. Run with `uv run python`."
        raise ValueError(problem) from exc
    try:
        expanded: str = grammar.read_shared_source(path)
    except grammar.RENDER_ERRORS as exc:
        problem = f"cannot expand agent source {path}: {exc}"
        raise ValueError(problem) from exc
    return expanded
