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

#: The command and result of each retry of a run, as ``retried_snapshot`` returns them.
Retried = tuple[tuple[tuple[str, ...], _Result], ...]

# Retry results this run, good or bad, by command. About ten gates refresh the same
# base, and up to a minute for each would outlast the pre-push job's 9m limit.
_retried: dict[tuple[str, ...], _Result] = {}


class BaseRefreshTimeoutError(Exception):
    """The remote did not answer a base refresh within the retry limit."""

    def __init__(self, base_ref: str, detail: str) -> None:
        self.base_ref = base_ref
        self.detail = detail
        super().__init__(
            f"could not refresh {base_ref} after {len(REFRESH_TIMEOUTS_SECONDS)} attempts "
            f"({detail.strip()}). The remote or this host is slow, so this gate gave no "
            "verdict on the diff. Re-run when the load drops."
        )

    def __reduce__(self) -> tuple[type[BaseRefreshTimeoutError], tuple[str, str]]:
        """Rebuild from the two arguments, not from the one formatted message in ``args``.

        A gate that raises in a pool worker sends this exception to the caller
        through a pickle, which needs ``__init__`` to accept what it is given.

        Returns:
            The class and the ``base_ref`` and ``detail`` it was built with.
        """
        return type(self), (self.base_ref, self.detail)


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


def retried_snapshot() -> Retried:
    """Copy the remembered results, to hand to the gate workers with the other base-ref state.

    A worker starts empty. With these results a gate in a worker raises
    :class:`BaseRefreshTimeoutError` for a command that timed out in the caller, as
    a gate in a serial run does. One difference stays: a timeout that a worker meets
    after the pool started is remembered in that worker only, so another worker can
    ask the remote once more, where a serial run would not.

    Returns:
        The command and result of each remembered retry, as a tuple that pickles.
    """
    return tuple(_retried.items())


def adopt_retried(snapshot: Retried) -> None:
    """Worker side of :func:`retried_snapshot`: remember what the caller remembered."""
    _retried.update(snapshot)
