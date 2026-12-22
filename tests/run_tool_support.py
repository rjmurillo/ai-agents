"""One bounded, UTF-8 process runner for tests that drive real command-line tools."""

from __future__ import annotations

import subprocess
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

Completed = subprocess.CompletedProcess[str]
_TIMEOUT_SECONDS = 60


def run_tool(
    *argv: str,
    cwd: Path | None = None,
    env: Mapping[str, str] | None = None,
    check: bool = False,
) -> Completed:
    """Run argv and capture its output.

    Args:
        argv: The program and its arguments.
        cwd: The working directory, or None for the current one.
        env: The whole child environment, or None to inherit.
        check: Raise when the exit code is not zero.

    Returns:
        The finished process with text stdout and stderr.
    """
    return subprocess.run(
        argv,
        cwd=cwd,
        env=env,
        check=check,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=_TIMEOUT_SECONDS,
    )
