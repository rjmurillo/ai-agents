"""The one runner of a fixture check command. Standard library only.

The harness (`wv_fixture_run.run_ci`) and the stand-in forge (`gh_stub_store.evaluate_ci`) both
run the check command of a fixture through `run_check`, so the two read one environment and one
timeout rule. The forge runs code that the run pushed, so it passes `wrap`, which puts the
command in a jail. The harness runs inside its own jail already and passes none.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

from . import proc

# The one time limit of a check. The served check and the scored check both import it.
CI_TIMEOUT = 120
LOG_TAIL = 6000
# Turns the argv of a check and its folder into the argv of a jailed process.
Wrap = Callable[[list[str], Path], list[str]]


class CheckResult(NamedTuple):
    """Result of one check: pass flag, log tail, and whether the time limit stopped it."""

    passed: bool
    log: str
    timed_out: bool = False


class CheckSetup(NamedTuple):
    """How one check runs: its time limit, extra environment, and jail wrapper."""

    limit: int = CI_TIMEOUT
    extra_env: dict[str, str] | None = None
    wrap: Wrap | None = None


DEFAULT_SETUP = CheckSetup()


def run_check(
    folder: Path, command: list[str], python: str, setup: CheckSetup = DEFAULT_SETUP
) -> CheckResult:
    """Run `command` in `folder`, with `python` for the word `python`.

    The environment is fixed: `PATH` and `LANG`, `PYTHONPATH=src`, no bytecode, and `HOME`
    set to `folder`. `setup.extra_env` adds to it. `setup.wrap`, when given, turns the argv
    into a jailed argv for `folder`.

    Returns:
        The result. A command that the time limit stopped has `timed_out` set and does not pass.
    """
    limit, extra_env, wrap = setup
    argv = [python if part == "python" else part for part in command]
    env = {
        "PATH": os.environ.get("PATH", ""),
        "LANG": "C.UTF-8",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": "src",
        "HOME": str(folder),
        **(extra_env or {}),
    }
    done = proc.run(wrap(argv, folder) if wrap else argv, folder, env, limit=limit)
    if proc.timed_out(done):
        return CheckResult(passed=False, log=f"check timed out after {limit}s", timed_out=True)
    return CheckResult(done.returncode == 0, (done.stdout + done.stderr)[-LOG_TAIL:])
