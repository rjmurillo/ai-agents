"""Read the current PR body for the agent-skill discriminator (issue #7829).

Each body edit starts its own workflow run, and the runs overlap. The event
payload holds the body from the moment of the edit, so an older run could
finish last and report a result for text that is gone. A read at scoring time
cuts that window to the scoring time. A failed read raises, because a result
for an old body can pass on an override that the author removed.

The retries are short on purpose: the job stops after 5 minutes.
"""

from __future__ import annotations

import re
import sys
import time

from scripts.github_core.api import gh_api_get

_REPOSITORY = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
_ATTEMPTS = 3
_RETRY_DELAY_SECONDS = 2.0


class BodyReadError(Exception):
    """GitHub did not supply the current PR body."""

    def __init__(self, repository: str, number: str, detail: str) -> None:
        super().__init__(f"{repository} PR {number}: {detail}")


def _read_once(repository: str, number: str) -> str:
    payload, error = gh_api_get(f"repos/{repository}/pulls/{number}")
    if isinstance(payload, dict) and "body" in payload:
        # GitHub sends null for an empty description.
        return payload["body"] or ""
    raise BodyReadError(repository, number, error or "the reply holds no pull request body")


def current_pr_body(repository: str, number: str) -> str:
    """Read the body GitHub holds now, with up to three attempts.

    Returns:
        The body, or an empty string when the PR has none.

    Raises:
        BodyReadError: The target is malformed, or every attempt failed.
    """
    if not _REPOSITORY.fullmatch(repository) or not re.fullmatch(r"[0-9]+", number):
        raise BodyReadError(repository, number, "not a pull request")
    for attempt in range(1, _ATTEMPTS):
        try:
            return _read_once(repository, number)
        except BodyReadError as exc:
            print(f"Body read {attempt} of {_ATTEMPTS} failed, {exc}", file=sys.stderr)
            time.sleep(_RETRY_DELAY_SECONDS)
    return _read_once(repository, number)
