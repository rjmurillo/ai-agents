"""The one time limit of a ``pre_pr_pool`` run: startup, result waits and shutdown.

A gate worker can stall: in startup, inside a gate, or in shutdown. The hook
that runs ``pre_pr.py`` has a time limit of its own, and a run that the hook
kills reports nothing. So one :class:`PoolDeadline` covers the whole pool, and
a wait that passes it raises :class:`PoolTimeoutError`, which fails validation
while the run can still report.

The clock starts when ``pre_pr_pool.open_gate_pool`` begins (``count_from``),
after the wait for a heavy-stage slot (``pre_pr_headroom``). So it covers the
caller's work for the workers, which can wait on the base-ref fetch, and not
the slot wait.

When the limit runs out with a gate unfinished, it grows once for the host load
(``pre_pr_headroom.load_allowance``). The load is read then, not at the start:
load that arrives later slows the same gates, and on an idle host the run's own
workers have ended by then, so a stalled gate still fails at ``POOL_SECONDS``.

Both limits fit the two budgets of the ``pre-pr-validation`` job in
``lefthook.yml``, and ``tests/validation/test_pre_pr_pool_lost.py`` checks them:

- On a host, lefthook kills the job at ``pre_pr_headroom.LEFTHOOK_TIMEOUT_SECONDS``.
  The slot wait takes at most ``SLOT_WAIT_SECONDS`` of that, and the rest holds
  ``POOL_SECONDS`` times ``pre_pr_headroom.MAX_LOAD_FACTOR``.
- In a container the slot wait is zero, and the job's declared run budget is
  ``PRE_PR_OUTER_CAP_SECONDS`` (``tests/ci/test_lefthook_container_bound.py``
  reads it). That budget is the smaller one, and ``POOL_SECONDS`` comes from it,
  so the limit does not grow there.

The cost: a run with workers that needs more than the limit fails with a
timeout row, and a run without workers has no such limit. The measured times of
both are in ``.project-toolkit/metrics/gate-latency-w8-proofs.md``.
"""

from __future__ import annotations

import contextlib
import signal
import time
from typing import TYPE_CHECKING, TypeVar

from scripts.validation import pre_pr_headroom

if TYPE_CHECKING:
    from collections.abc import Generator
    from concurrent.futures import Future
    from types import FrameType

# The job's declared run budget (240 s) less 30 s for cleanup and reporting.
POOL_SECONDS = 210.0
START_SECONDS = 30.0
_T = TypeVar("_T")


class PoolTimeoutError(TimeoutError):
    """A pool deadline expired without a gate completion time."""

    def __init__(self, phase: str) -> None:
        super().__init__(f"Worker pool deadline {phase}")


class PoolDeadline:
    """One deadline for startup, result waits and shutdown."""

    def __init__(self) -> None:
        self._end = time.monotonic() + POOL_SECONDS
        self._expired = False
        self._load_read = False

    @property
    def expired(self) -> bool:
        """Whether a wait has already exceeded this pool's deadline."""
        return self._expired

    def count_from(self, began: float) -> None:
        """Count the limit from ``began``, a monotonic time before this deadline existed."""
        self._end = began + POOL_SECONDS

    @contextlib.contextmanager
    def startup(self) -> Generator[None, None, None]:
        """Interrupt submit in the caller so it unwinds the executor lock.

        A thread waiting to terminate the executor needs the same lock as
        submit. Only the main thread can install the temporary alarm. Leave
        periodic and earlier alarms alone and refuse that submission.

        Yields:
            One bounded call to the executor.

        Raises:
            RuntimeError: The caller cannot lend the startup alarm.
        """

        def interrupt(_signum: int, _frame: FrameType | None) -> None:
            self._expired = True
            message = "exceeded during startup"
            raise PoolTimeoutError(message)

        start = time.monotonic()
        limit = min(START_SECONDS, self._end - start)
        if limit <= 0:
            interrupt(0, None)
        if signal.SIGALRM in signal.pthread_sigmask(signal.SIG_BLOCK, []):
            message = "Worker startup alarm is blocked"
            raise RuntimeError(message)
        prior = signal.getsignal(signal.SIGALRM)
        remaining, interval = signal.getitimer(signal.ITIMER_REAL)
        if prior is None or interval or 0 < remaining <= limit:
            message = "Caller alarm conflicts with worker startup"
            raise RuntimeError(message)
        signal.signal(signal.SIGALRM, interrupt)
        try:
            signal.setitimer(signal.ITIMER_REAL, limit)
            yield
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, prior)
            if remaining:
                signal.setitimer(
                    signal.ITIMER_REAL, max(1e-6, remaining - (time.monotonic() - start))
                )

    def read(self, future: Future[_T], name: str, *, grow: bool = True) -> _T:
        """Wait only for the remaining time, even when the runner catches failures.

        ``grow`` is false for a wait that no gate needs: it gets no time for load.

        Returns:
            The completed result.

        Raises:
            PoolTimeoutError: The pool ran out of time.
        """
        # The runner records the timeout and continues in sequence order.
        # Later results may already hold diagnostics from completed gates.
        remaining = 0.0 if self._expired else max(0.0, self._end - time.monotonic())
        try:
            return future.result(timeout=remaining)
        except TimeoutError as exc:
            if grow and not (self._load_read or self._expired or future.done()):
                self._load_read = True
                self._end += pre_pr_headroom.load_allowance(POOL_SECONDS, name)
                return self.read(future, name)
            if self._expired:
                message = f"interrupted {name} before its result was available"
            else:
                message = f"exceeded while waiting for {name}"
            self._expired = True
            raise PoolTimeoutError(message) from exc
