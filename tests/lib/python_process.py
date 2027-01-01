"""Start one Python process for a test.

A direct ``subprocess`` call in each test file raises the count that the anti-slop
ratchet guards, so the tests share this one.
"""

from __future__ import annotations

import subprocess
import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path


def run_python(
    *args: str,
    stdin: str | None = None,
    cwd: Path | None = None,
    env: Mapping[str, str] | None = None,
    errors: str = "strict",
    timeout: float = 60,
) -> subprocess.CompletedProcess[str]:
    """Run isolated Python: ``-I`` keeps the script directory off ``sys.path``.

    Returns:
        The finished process, whatever its exit code is.
    """
    return subprocess.run(
        [sys.executable, "-I", *args],
        input=stdin,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors=errors,
        cwd=cwd,
        env=env,
        timeout=timeout,
        check=False,
    )


def output(result: subprocess.CompletedProcess[str]) -> str:
    """Join both streams, for a check that does not care which one holds the text.

    Returns:
        Standard output, then standard error.
    """
    return result.stdout + result.stderr
