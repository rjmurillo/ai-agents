"""Read the current PR body for the agent-skill discriminator (issue #7829).

Each body edit starts its own workflow run, and the runs overlap. The event
payload holds the body from the moment of the edit, so an older run could
finish last and report a result for text that is gone. A read at scoring time
gives every overlapping run the same answer.
"""

from __future__ import annotations

import re
import subprocess
import sys

_REPOSITORY = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
_TIMEOUT_SECONDS = 30


def _fetch_body(repository: str, number: str) -> str:
    """Return the body GitHub holds now. Raise on any failed read."""
    if not _REPOSITORY.fullmatch(repository) or not re.fullmatch(r"[0-9]+", number):
        raise ValueError(f"not a pull request: {repository!r} number {number!r}")
    result = subprocess.run(
        ["gh", "api", f"repos/{repository}/pulls/{number}", "--jq", '.body // ""'],
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=_TIMEOUT_SECONDS,
        check=False,
    )
    if result.returncode != 0:
        raise OSError(result.stderr.strip() or f"gh exited {result.returncode}")
    return result.stdout


def current_pr_body(event_body: str, repository: str, number: str) -> str:
    """Return the live PR body, or ``event_body`` when there is no PR or no answer."""
    if not number:
        return event_body
    try:
        return _fetch_body(repository, number)
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        print(
            f"WARNING: could not read the current PR body, scoring the event body instead: {exc}",
            file=sys.stderr,
        )
        return event_body
