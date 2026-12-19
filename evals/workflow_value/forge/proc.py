"""Process starts for the harness and the stand-in forge.

Every start goes through `runner.py`, the one command runner of the forge package and
the tests. A sandbox gets a copy of the forge package, so the relative import
below resolves there too. The time limit comes from coreutils `timeout`, so a
slow command gives a result with its partial output, not an exception. The
backstop limit of the runner gives the same kind of result.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .runner import CommandResult, RunTimeout, run_command, run_start

if TYPE_CHECKING:
    from pathlib import Path

    from .runner import Start

# Exit codes of coreutils `timeout`: 124 after the stop signal, 137 after the forced stop.
TIMEOUT_CODES = frozenset({124, 137})
TIMEOUT_EXIT = 124
GRACE_SECONDS = 10
BACKSTOP_SECONDS = 60

__all__ = ["CommandResult", "run", "run_live", "timed_out"]


def _text(part: str | bytes | None) -> str:
    """Return a partial output of a stopped command as text.

    Returns:
        The text, empty when the command wrote nothing.
    """
    if part is None:
        return ""
    if isinstance(part, bytes):
        return part.decode("utf-8", errors="replace")
    return part


def _wrapped(argv: list[str], limit: int) -> list[str]:
    return ["timeout", f"--kill-after={GRACE_SECONDS}", str(limit), *argv]


def _backstop(limit: int) -> int:
    return limit + GRACE_SECONDS + BACKSTOP_SECONDS


def _late(wrapped: list[str], late: RunTimeout) -> CommandResult:
    return CommandResult(wrapped, TIMEOUT_EXIT, _text(late.stdout), _text(late.stderr))


def run(
    argv: list[str], cwd: Path, env: dict[str, str], *, limit: int, stdin_text: str = ""
) -> CommandResult:
    """Run `argv` with captured text output and a time limit in seconds.

    The child reads `stdin_text` and then sees the end of its input. It never
    gets the terminal of the caller. This function never raises a timeout:
    when the backstop of the runner passes, it returns exit code 124 with the
    partial output.

    Returns:
        The completed process. `timed_out` tells whether the limit stopped it.
    """
    wrapped = _wrapped(argv, limit)
    try:
        return run_command(
            wrapped, cwd=cwd, env=env, timeout=_backstop(limit), stdin_text=stdin_text
        )
    except RunTimeout as late:
        return _late(wrapped, late)


def run_live(argv: list[str], start: Start, *, limit: int) -> CommandResult:
    """Run `argv` like `run`, as `start` says, with `start.live` tracking the process.

    `start.timeout` is ignored: the limit and the backstop are set from `limit`. `start.live`
    can kill the process, and a start after its close raises `RunClosedError`.

    Returns:
        The completed process. `timed_out` tells whether the limit stopped it.
    """
    wrapped = _wrapped(argv, limit)
    try:
        return run_start(wrapped, start._replace(timeout=_backstop(limit)))
    except RunTimeout as late:
        return _late(wrapped, late)


def timed_out(done: CommandResult) -> bool:
    """Tell whether the time limit stopped the command.

    Returns:
        True when the exit code is one that coreutils `timeout` gives.
    """
    return done.returncode in TIMEOUT_CODES
