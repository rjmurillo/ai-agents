"""Process starts for the harness and the stand-in forge.

Every start goes through `runner.py`, the one command runner of the
repository. A sandbox gets a copy of the forge package, so the relative import
below resolves there too. The time limit comes from coreutils `timeout`, so a
slow command gives a result with its partial output, not an exception. The
backstop limit of the runner gives the same kind of result.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .runner import CommandResult, RunTimeout, run_command

if TYPE_CHECKING:
    from pathlib import Path

# Exit codes of coreutils `timeout`: 124 after the stop signal, 137 after the forced stop.
TIMEOUT_CODES = frozenset({124, 137})
TIMEOUT_EXIT = 124
GRACE_SECONDS = 10
BACKSTOP_SECONDS = 60

__all__ = ["CommandResult", "run", "timed_out"]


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
    wrapped = ["timeout", f"--kill-after={GRACE_SECONDS}", str(limit), *argv]
    backstop = limit + GRACE_SECONDS + BACKSTOP_SECONDS
    try:
        return run_command(wrapped, cwd=cwd, env=env, timeout=backstop, stdin_text=stdin_text)
    except RunTimeout as late:
        return CommandResult(wrapped, TIMEOUT_EXIT, _text(late.stdout), _text(late.stderr))


def timed_out(done: CommandResult) -> bool:
    """Tell whether the time limit stopped the command.

    Returns:
        True when the exit code is one that coreutils `timeout` gives.
    """
    return done.returncode in TIMEOUT_CODES
