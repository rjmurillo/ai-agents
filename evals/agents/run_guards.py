"""Guards of `evals/agents/run.py`: input checks, owner-read and probe refusals, the option peek.

`run.py` loads this file by path. It holds no state and starts no process.
"""

from __future__ import annotations

import argparse
import importlib
import json
import re
import sys
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Callable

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

    A paid pass is any pass that is not a dry run. The checks live in
    `scripts/validation/skill_rewrite_owner_read.py`, `refusal`, which this function loads.

    Returns:
        The reasons joined by `; `, or an empty string.
    """
    if agent is not None and not AGENT_NAME.fullmatch(agent):
        return f"bad agent name {agent!r}"
    # The guard module imports PyYAML through the rewrite gate. Under an interpreter without it,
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


def probe_refusal(repo: Path, data: dict[str, Any], agent: str) -> str:
    """Why a probe result must not become an aggregate, or "".

    `mechanism_probe` scores only the cases present in the probe, so a probe that ran fewer cases
    could pass on them. The result must say `partial: false` and hold one case for each case of
    the agent, named `<agent>.<case-dir>` for each directory with a `prompt.md` (the name every
    case file carries), with no other row.

    Returns:
        The reason, or an empty string.
    """
    # Only the JSON value `false` is complete: not a missing field, `0`, or `"false"`.
    if json.dumps(data.get("partial")) != "false":
        return "is partial or does not say"
    source = repo / "evals" / "agents" / agent
    expected = {f"{agent}.{p.parent.name}" for p in source.glob("*/prompt.md")}
    cases = data.get("cases")
    rows = cases if isinstance(cases, list) else []
    # A row that is not an object, or whose name is not a string, names no case of the agent.
    names = [c.get("name") if isinstance(c, dict) else None for c in rows]
    found = {n for n in names if isinstance(n, str)}
    if found == expected and len(names) == len(expected):
        return ""
    return (
        f"names {len(found & expected)} of the {len(expected)} cases of {agent} "
        f"in {len(names)} rows"
    )


def _same(data: dict[str, Any], _path: Path) -> dict[str, Any] | None:
    """*data*, ignoring *_path*: the reader that hands the writer an object read once.

    Returns:
        *data*.
    """
    return data


def probe_reader(
    repo: Path,
    result_path: Path,
    agent: str,
    *,
    read_result: Callable[[Path], dict[str, Any] | None],
) -> Callable[[Path], dict[str, Any] | None] | None:
    """Read a probe result once and check it with `probe_refusal`.

    Returns:
        A reader that gives the checked object to the aggregate writer, or None when the result
        is unusable or refused.
    """
    data = read_result(result_path)
    if data is None:
        return None
    problem = probe_refusal(repo, data, agent)
    if problem:
        print(f"probe: {result_path} {problem}; no aggregate", file=sys.stderr)
        return None
    return partial(_same, data)
