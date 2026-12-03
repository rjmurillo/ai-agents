"""One subprocess call site for tests that replay a command from a guide.

Tests that run a shell block from a guide, or a skill script from an install
layout, share this runner instead of each owning a ``subprocess.run`` call.
"""

from __future__ import annotations

import subprocess
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

CommandResult = subprocess.CompletedProcess[str]


def run_command(
    args: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    timeout: int = 60,
    stdin_text: str | None = None,
) -> CommandResult:
    """Run ``args`` with captured text output and optional stdin text.

    A non-zero exit does not raise.

    Returns:
        The completed process, with ``stdout`` and ``stderr`` as text.
    """
    return subprocess.run(
        args,
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        input=stdin_text,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )
