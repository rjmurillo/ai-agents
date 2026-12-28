"""The two outside commands a recheck uses, and the errors that stop it (issue #8520)."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from scripts.redact_secrets import redact_ci_sink

TIMEOUT_SECONDS = 180
ERROR_CHARS = 300
TOKENS = ("GH_TOKEN", "GITHUB_TOKEN")


class RecheckError(ValueError):
    """The recheck cannot run: a definition or an argument is not usable."""


class OutsideError(RecheckError):
    """``git`` or ``gh`` did not answer, so the result is unknown."""


def redacted(text: str) -> str:
    """Return text without tokens: each known shape, and the token of this process."""
    own = [value for name in TOKENS if (value := os.environ.get(name))]
    return redact_ci_sink(text, secret_values=own).text


def tail(text: str) -> str:
    """Return the end of an error text. It redacts first, because a cut token has no shape."""
    return redacted(text.strip())[-ERROR_CHARS:]


def call(*command: str) -> str:
    """Return the output of a command.

    Raises:
        OutsideError: The command failed or took too long.
    """
    shown = " ".join(command[:4])
    try:
        done = subprocess.run(
            command,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        message = f"{shown} did not run: {exc}"
        raise OutsideError(message) from exc
    if done.returncode:
        message = f"{shown} failed: {tail(done.stderr)}"
        raise OutsideError(message)
    return done.stdout


def git(repo: Path, *args: str) -> str:
    """Return the output of a git command in a repository."""
    return call("git", "-C", str(repo), *args)


def gh(*args: str) -> str:
    """Return the output of a GitHub command."""
    return call("gh", *args)
