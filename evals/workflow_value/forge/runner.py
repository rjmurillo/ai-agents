"""The one subprocess call site of the repository.

Tests and the workflow-value harness start every command through `run_command`
or `run_attached`. `tests/bash_runner.py` re-exports them, so a test imports
them from there. This module imports nothing from `tests`, so a sandbox copy of
the forge package works alone.
"""

from __future__ import annotations

import subprocess
from typing import TYPE_CHECKING, NamedTuple

if TYPE_CHECKING:
    from pathlib import Path

CommandResult = subprocess.CompletedProcess[str]
RunTimeout = subprocess.TimeoutExpired


class _Start(NamedTuple):
    """Where and how one command starts."""

    cwd: Path | None
    env: dict[str, str] | None
    timeout: int | None
    stdin_text: str | None


def _run(args: list[str], start: _Start, *, capture: bool) -> CommandResult:
    """Start `args` once. This is the only `subprocess.run` call of the repository.

    Returns:
        The completed process. `stdout` and `stderr` are `None` when `capture` is False.
    """
    return subprocess.run(
        args,
        cwd=start.cwd,
        env=start.env,
        capture_output=capture,
        text=True,
        input=start.stdin_text,
        encoding="utf-8",
        errors="replace",
        timeout=start.timeout,
        check=False,
    )


def run_command(
    args: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    timeout: int | None = 60,
    stdin_text: str | None = None,
) -> CommandResult:
    """Run `args` with captured text output and optional stdin text.

    A non-zero exit does not raise. `timeout=None` sets no limit. A command that runs past
    the limit makes `subprocess.run` raise `RunTimeout`, and the error passes up unchanged.

    Returns:
        The completed process, with `stdout` and `stderr` as text.
    """
    return _run(args, _Start(cwd, env, timeout, stdin_text), capture=True)


def run_attached(
    args: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    timeout: int | None = None,
) -> CommandResult:
    """Run `args` with the stdin, stdout, and stderr of the caller.

    A non-zero exit does not raise. With no `timeout` there is no time limit. A command that
    runs past the limit makes `subprocess.run` raise `RunTimeout`, and the error passes up
    unchanged.

    Returns:
        The completed process. `stdout` and `stderr` are `None`.
    """
    return _run(args, _Start(cwd, env, timeout, None), capture=False)
