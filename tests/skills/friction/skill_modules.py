"""Load the friction skill scripts without leaving anything on ``sys.path``.

The scripts import their siblings by bare name (``from gh_runner import ...``).
This loader runs each file under a unique module name. While one loads, the bare
sibling names point at the modules loaded so far, so no directory has to be on
``sys.path``. Afterwards the bare names go back to what they were, so another
skill's ``gh_runner`` is never shadowed.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from types import ModuleType

SCRIPTS_DIR = (
    Path(__file__).resolve().parents[3] / "src" / "claude" / "skills" / "friction" / "scripts"
)
# Dependencies first: file_issue and read_state import gh_runner, file_issue imports
# validate_issue, and validate_issue imports friction_schema.
STEMS = ("gh_runner", "friction_schema", "validate_issue", "read_state", "file_issue")
UNIQUE_PREFIX = "friction_skill_"


def load_modules() -> dict[str, ModuleType]:
    """Execute each friction script as a fresh module.

    Returns:
        The modules by script stem. ``sys.path`` and the bare names in
        ``sys.modules`` are as they were before the call.

    Raises:
        ImportError: A script file cannot be loaded.
    """
    saved = {stem: sys.modules.get(stem) for stem in STEMS}
    loaded: dict[str, ModuleType] = {}
    try:
        for stem in STEMS:
            spec = importlib.util.spec_from_file_location(
                UNIQUE_PREFIX + stem, SCRIPTS_DIR / f"{stem}.py"
            )
            if spec is None:
                message = f"cannot load {stem} from {SCRIPTS_DIR}"
                raise ImportError(message)
            loader = spec.loader
            if loader is None:
                message = f"{stem} has no loader"
                raise ImportError(message)
            module = importlib.util.module_from_spec(spec)
            sys.modules[UNIQUE_PREFIX + stem] = module
            sys.modules[stem] = module
            loader.exec_module(module)
            loaded[stem] = module
    finally:
        for stem, earlier in saved.items():
            if earlier is None:
                sys.modules.pop(stem, None)
            else:
                sys.modules[stem] = earlier
    return loaded


if TYPE_CHECKING:
    import file_issue
    import friction_schema
    import gh_runner
    import read_state
    import validate_issue
else:
    _MODULES = load_modules()
    file_issue = _MODULES["file_issue"]
    friction_schema = _MODULES["friction_schema"]
    gh_runner = _MODULES["gh_runner"]
    read_state = _MODULES["read_state"]
    validate_issue = _MODULES["validate_issue"]

__all__ = [
    "file_issue",
    "friction_schema",
    "gh_runner",
    "load_modules",
    "read_state",
    "validate_issue",
]
