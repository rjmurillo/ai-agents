"""Guards of `evals/agents/run.py`: input checks, the paid-pass tree guard, and option peek.

`run.py` loads this file by path. It holds no state and starts no process.
"""

from __future__ import annotations

import argparse
import importlib
import re
import sys
from pathlib import Path

VALIDATION = Path(__file__).resolve().parents[2] / "scripts" / "validation"
AGENT_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")
# The runner options that `main` reads before it calls the runner.
PEEKED = ("--out", "--dry-run", "--skill")


def require_regular_inputs(repo: Path, root: Path) -> None:
    """Require ordinary input directories and files below the trusted repository root.

    Raises:
        ValueError: The input tree is outside the repo or contains non-regular paths.
    """
    parents = [root, *(p for p in root.parents if p.is_relative_to(repo))]
    if (
        not root.is_relative_to(repo)
        or any(p.is_symlink() or not p.is_dir() for p in reversed(parents))
        or any(p.is_symlink() or not (p.is_file() or p.is_dir()) for p in root.rglob("*"))
    ):
        msg = f"{root} has non-regular inputs"
        raise ValueError(msg)


def owner_read_refusal(repo: Path, agent: str | None, *, trust: bool) -> str:
    """The reason to refuse a paid pass, or an empty string.

    A paid pass is any pass that is not a dry run. The mechanical tree and staging checks live in
    `scripts/validation/skill_rewrite_owner_read.py`, `refusal`, which this function loads.

    Returns:
        The reasons joined by `; `, or an empty string.
    """
    if agent is not None and not AGENT_NAME.fullmatch(agent):
        return f"bad agent name {agent!r}"
    # The guard imports PyYAML and the repository `scripts` package. Where either fails to load,
    # the pass is refused with a reason (exit 2), not stopped with a traceback.
    if str(VALIDATION) not in sys.path:
        sys.path.insert(0, str(VALIDATION))
    try:
        guard = importlib.import_module("skill_rewrite_owner_read")
    except ImportError as exc:
        return f"the rewrite gate cannot load ({exc}); run the runner with `uv run python`"
    return str(guard.refusal(repo, agent, trust=trust))


def peek(rest: list[str]) -> argparse.Namespace:
    """Read the `PEEKED` options. Flags after `--` go to the host and are not read here.

    Returns:
        The namespace with `out`, `dry_run`, and `skill`.
    """
    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--skill")
    return parser.parse_known_args(rest)[0]
