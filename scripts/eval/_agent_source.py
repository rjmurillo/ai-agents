"""Read an agent's shared source as the generator renders it.

An eval must send the model the text the agent ships. A ``templates/agents/<name>.shared.md``
file may include partials, so the raw file can hold a tag where the body belongs (issue #8117).

The renderer needs ``chevron``. Import it only for a text that holds ``{{``, so the eval
runners still start under a plain ``python3`` for an agent with a verbatim body.
"""

from __future__ import annotations

import sys
from pathlib import Path

_BUILD_SCRIPTS = Path(__file__).resolve().parents[2] / "build" / "scripts"


def _use_build_scripts() -> None:
    if str(_BUILD_SCRIPTS) not in sys.path:
        sys.path.insert(0, str(_BUILD_SCRIPTS))


def read_agent_source(path: Path) -> str:
    """Return the shared source at ``path`` with its partials expanded.

    Raises ``ValueError`` when a partial cannot be expanded, so a run stops instead
    of scoring a prompt that holds an unexpanded tag.
    """
    text = path.read_text(encoding="utf-8")
    if "{{" not in text:
        return text
    _use_build_scripts()
    from agent_templates import RENDER_ERRORS, read_shared_source

    try:
        return str(read_shared_source(path))
    except RENDER_ERRORS as exc:
        raise ValueError(f"cannot expand agent source {path}: {exc}") from exc


def require_no_partial(text: str, source: str) -> str:
    """Return ``text`` read at a git ref, or raise ``ValueError`` when it includes a partial.

    The partials at that ref are not on disk, so the text cannot be expanded.
    """
    if "{{" in text:
        _use_build_scripts()
        from agent_templates import PARTIAL_TAG_START

        if PARTIAL_TAG_START.search(text):
            raise ValueError(f"{source} includes a partial, which a git ref read cannot expand")
    return text
