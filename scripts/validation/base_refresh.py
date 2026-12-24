"""One contract for a base-ref refresh that times out (issue #7863).

A slow remote says nothing about the diff. The pre-PR gates used to answer the
same timeout in different ways: FAIL, warn and judge the stale local ref, or say
nothing and judge it. The base refreshes those gates make now go through
:func:`run_with_timeout_retry`:

1. Retry once with a longer limit. Only a timeout is retried, because a refused
   or missing remote gives the same answer again.
2. If the retry times out too, raise :class:`BaseRefreshTimeoutError`. The runner
   records that as BLOCKED with reason ``timeout``. BLOCKED still stops the push
   (exit 3), so a timeout never leads to a verdict on a stale base (issue #6506).

A failure that is not a timeout goes back to the caller, which keeps its own handling.

Import this module by its bare name only, or through ``checks_common``. The runner
catches the exception by class, and a second import path would create a second class.
"""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

from scripts.validation.evidence import REASON_TIMEOUT
from scripts.validation.subprocess_runner import classify_subprocess_failure

if TYPE_CHECKING:
    from collections.abc import Callable

#: Seconds allowed for the first attempt and for the one retry.
REFRESH_TIMEOUTS_SECONDS = (15, 45)

_Result = tuple[int, str, str]

# Retry results this run, good or bad, by command. About ten gates refresh the same
# base, and up to a minute for each would outlast the pre-push job's 9m limit.
_retried: dict[tuple[str, ...], _Result] = {}


class BaseRefreshTimeoutError(Exception):
    """The remote did not answer a base refresh within the retry limit."""

    def __init__(self, base_ref: str, detail: str) -> None:
        super().__init__(
            f"could not refresh {base_ref} after {len(REFRESH_TIMEOUTS_SECONDS)} attempts "
            f"({detail.strip()}). The remote or this host is slow, so this gate gave no "
            "verdict on the diff. Re-run when the load drops."
        )


def _timed_out(result: _Result) -> bool:
    exit_code, _, stderr = result
    return classify_subprocess_failure(exit_code, stderr, default="") == REASON_TIMEOUT


def run_with_timeout_retry(
    run: Callable[..., _Result],
    command: list[str],
    base_ref: str,
    env: dict[str, str] | None = None,
) -> _Result:
    """Run a remote git ``command``, and retry once with a longer limit on a timeout.

    ``run`` has the signature of ``_run_subprocess``. The result of a retry is
    remembered until :func:`reset_refresh_timeouts`, so later gates in the same run do
    not wait for the slow remote again.

    Returns:
        The exit code, stdout, and stderr of the last attempt.

    Raises:
        BaseRefreshTimeoutError: when the retry times out too.
    """
    key = tuple(command)
    if key in _retried:
        result = _retried[key]
    else:
        first_limit, retry_limit = REFRESH_TIMEOUTS_SECONDS
        result = run(command, env=env, timeout=first_limit)
        if not _timed_out(result):
            return result
        print(
            f"[WARN] refresh of {base_ref} timed out after {first_limit}s; "
            f"retrying once with {retry_limit}s",
            file=sys.stderr,
        )
        result = run(command, env=env, timeout=retry_limit)
        _retried[key] = result
    if _timed_out(result):
        raise BaseRefreshTimeoutError(base_ref, result[2])
    return result


def reset_refresh_timeouts() -> None:
    """Forget remembered results so the next run asks the remote again."""
    _retried.clear()
