"""Start one process for a test.

A direct ``subprocess`` call in each test file raises the count that the anti-slop
ratchet guards, so the tests share this one.
"""

from __future__ import annotations

import subprocess
import sys
from typing import TYPE_CHECKING, TypedDict, Unpack

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from pathlib import Path


class Options(TypedDict, total=False):
    """What a caller can set. The time limit is 60 seconds unless ``timeout`` is given."""

    stdin: str | None
    cwd: Path | None
    env: Mapping[str, str] | None
    timeout: float


def run_process(
    command: Sequence[str], **options: Unpack[Options]
) -> subprocess.CompletedProcess[str]:
    """Run one command and capture both streams as text. Undecodable bytes become U+FFFD.

    Returns:
        The finished process, whatever its exit code is.

    Raises:
        subprocess.TimeoutExpired: The command ran too long. A note shows the end of its stderr.
    """
    try:
        return subprocess.run(
            command,
            input=options.get("stdin"),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=options.get("cwd"),
            env=options.get("env"),
            timeout=options.get("timeout", 60),
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        error.add_note(f"stderr before the timeout: {(error.stderr or b'')[-4000:]!r}")
        raise


def run_python(*args: str, **options: Unpack[Options]) -> subprocess.CompletedProcess[str]:
    """Run isolated Python: ``-I`` keeps the script directory off ``sys.path``.

    Returns:
        The finished process, whatever its exit code is.
    """
    return run_process([sys.executable, "-I", *args], **options)


def output(result: subprocess.CompletedProcess[str]) -> str:
    """Join both streams, for a check that does not care which one holds the text.

    Returns:
        Standard output, then standard error.
    """
    return result.stdout + result.stderr
