"""Read an agent's shared source as the generator renders it.

An eval must send the model the text the agent ships. A ``templates/agents/<name>.shared.md``
file may include partials, so the raw file can hold a tag where the body belongs (issue #8117).
"""

from __future__ import annotations

import sys
from pathlib import Path

_BUILD_SCRIPTS = Path(__file__).resolve().parents[2] / "build" / "scripts"
if str(_BUILD_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_BUILD_SCRIPTS))

from agent_templates import RENDER_ERRORS, read_shared_source  # noqa: E402

__all__ = ["read_agent_source"]


def read_agent_source(path: Path) -> str:
    """Return the shared source at ``path`` with its partials expanded.

    Raises ``ValueError`` when a partial cannot be expanded, so a run stops instead
    of scoring a prompt that holds an unexpanded tag.
    """
    try:
        return str(read_shared_source(path))
    except RENDER_ERRORS as exc:
        raise ValueError(f"cannot expand agent source {path}: {exc}") from exc
