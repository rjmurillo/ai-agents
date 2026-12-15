"""Process starts for the harness and the stand-in forge.

Every start goes through `tests/bash_runner.py`, the one command runner of the
repository. A sandbox gets a copy of that file, so the import below resolves
there too. The time limit comes from coreutils `timeout`, so a slow command
gives a result with its partial output, not an exception.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from tests.bash_runner import run_command

if TYPE_CHECKING:
    from pathlib import Path

    from tests.bash_runner import CommandResult

# Exit codes of coreutils `timeout`: 124 after the stop signal, 137 after the forced stop.
TIMEOUT_CODES = frozenset({124, 137})
GRACE_SECONDS = 10
BACKSTOP_SECONDS = 60


def run(
    argv: list[str], cwd: Path, env: dict[str, str], *, limit: int, stdin_text: str = ""
) -> CommandResult:
    """Run `argv` with captured text output and a time limit in seconds.

    The child reads `stdin_text` and then sees the end of its input. It never
    gets the terminal of the caller.

    Returns:
        The completed process. `timed_out` tells whether the limit stopped it.
    """
    wrapped = ["timeout", f"--kill-after={GRACE_SECONDS}", str(limit), *argv]
    backstop = limit + GRACE_SECONDS + BACKSTOP_SECONDS
    return run_command(wrapped, cwd=cwd, env=env, timeout=backstop, stdin_text=stdin_text)


def timed_out(done: CommandResult) -> bool:
    """Tell whether the time limit stopped the command.

    Returns:
        True when the exit code is one that coreutils `timeout` gives.
    """
    return done.returncode in TIMEOUT_CODES
