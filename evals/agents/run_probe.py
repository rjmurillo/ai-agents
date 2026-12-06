"""The probe guard of `evals/agents/run.py`: which `--probe` results become an aggregate.

`run.py` loads this file by path. It holds no state and starts no process.
"""

from __future__ import annotations

import json
import sys
from functools import partial
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

# A host result object, as `read_result` of `evals/skills/run.py` returns it.
Result = dict[str, Any]


def probe_refusal(repo: Path, data: Result, agent: str) -> str:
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
    if not expected:
        return f"has no case of {agent} to compare"
    cases = data.get("cases")
    rows = cases if isinstance(cases, list) else []
    # A row that is not an object, or whose name is not a string, names no case of the agent.
    names = [c.get("name") if isinstance(c, dict) else None for c in rows]
    found = {n for n in names if isinstance(n, str)}
    if found == expected and len(names) == len(expected):
        # A case row with no with-arm run is present but was not scored.
        idle = sum(1 for c in rows if not _with_runs(c))
        return f"has {idle} cases with no with-arm run" if idle else ""
    return (
        f"names {len(found & expected)} of the {len(expected)} cases of {agent} "
        f"in {len(names)} rows"
    )


def _with_runs(row: Result) -> bool:
    """Whether a case row holds at least one with-arm run.

    Returns:
        True when `arms.with` is a non-empty list.
    """
    arms = row.get("arms")
    runs = arms.get("with") if isinstance(arms, dict) else None
    return isinstance(runs, list) and bool(runs)


def _same(data: Result, _path: Path) -> Result | None:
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
    read_result: Callable[[Path], Result | None],
) -> Callable[[Path], Result | None] | None:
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
