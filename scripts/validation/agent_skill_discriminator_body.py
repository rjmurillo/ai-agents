"""Read the current PR body for the agent-skill discriminator (issue #7829).

Each body edit starts its own workflow run, and the runs overlap. The event
payload holds the body from the moment of the edit, so an older run could
finish last and report a result for text that is gone. A read at scoring time
cuts that window to the scoring time. A failed read raises, because a result
for an old body can pass on an override that the author removed.

The retries are short on purpose: the job stops after 5 minutes, and the shared
``gh`` helper waits 60 seconds or more between attempts.
"""

from __future__ import annotations

import re
import subprocess
import sys
import time

_REPOSITORY = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
_TIMEOUT_SECONDS = 30
_ATTEMPTS = 3
_RETRY_DELAY_SECONDS = 2.0


class BodyReadError(Exception):
    """GitHub did not supply the current PR body."""


def _read_once(repository: str, number: str) -> str:
    try:
        result = subprocess.run(
            ["gh", "api", f"repos/{repository}/pulls/{number}", "--jq", '.body // ""'],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise BodyReadError(str(exc)) from exc
    if result.returncode != 0:
        raise BodyReadError(result.stderr.strip() or f"gh exited {result.returncode}")
    return result.stdout


def current_pr_body(repository: str, number: str) -> str:
    """Return the body GitHub holds now, or raise ``BodyReadError``."""
    if not _REPOSITORY.fullmatch(repository) or not re.fullmatch(r"[0-9]+", number):
        raise BodyReadError(f"not a pull request: {repository!r} number {number!r}")
    for attempt in range(1, _ATTEMPTS):
        try:
            return _read_once(repository, number)
        except BodyReadError as exc:
            where = f"{repository} PR {number}"
            print(f"Body read {attempt} of {_ATTEMPTS} failed, {where}: {exc}", file=sys.stderr)
            time.sleep(_RETRY_DELAY_SECONDS)
    return _read_once(repository, number)
