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

The limit is ``POOL_SECONDS``, and it grows once on a busy host. When it runs
out while a gate is unfinished, :func:`load_factor` reads the host load, and
the limit becomes ``POOL_SECONDS`` times that factor, counted from the same
start. The load is read then and not when the pool opens, because load that
arrives later slows the same gates, and because on an idle host the run's own
workers have ended by then and a stalled gate must still fail at the base.

Both limits fit the two budgets of the ``pre-pr-validation`` job in
``lefthook.yml``, and ``tests/validation/test_pre_pr_pool_lost.py`` checks them:

- On a host, lefthook kills the job at ``pre_pr_headroom.LEFTHOOK_TIMEOUT_SECONDS``.
  The slot wait takes at most ``SLOT_WAIT_SECONDS`` of that, and the rest holds
  ``POOL_SECONDS`` times ``MAX_LOAD_FACTOR``.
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
import sys
import time
from typing import TYPE_CHECKING, TypeVar

from scripts.validation import host_headroom, pre_pr_headroom

if TYPE_CHECKING:
    from collections.abc import Generator
    from concurrent.futures import Future
    from types import FrameType

# The job's declared run budget (240 s) less 30 s for cleanup and reporting.
POOL_SECONDS = 210.0
# The grown limit, 420 s, and its 30 s reserve fit in the 480 s that the slot
# wait leaves of the Lefthook timeout.
MAX_LOAD_FACTOR = 2.0
START_SECONDS = 30.0
_T = TypeVar("_T")


class PoolTimeoutError(TimeoutError):
    """A pool deadline expired without a gate completion time."""

    def __init__(self, phase: str) -> None:
        super().__init__(f"Worker pool deadline {phase}")


def load_factor() -> float:
    """How far the host load stretches the limit: 1.0 when idle, at most ``MAX_LOAD_FACTOR``.

    The factor is the 1-minute load average over the threshold that
    ``host_headroom`` calls busy, 1.0 per CPU. ``host_headroom`` prefers CPU
    pressure to admit a run, because tasks that wait on I/O raise the load
    average and would block a push. Here such a value only lengthens a limit
    that has a cap.

    Returns:
        1.0 outside the pre-push hook, in CI and in a container, where no time
        is left to give, and where the platform has no load average.
    """
    load = host_headroom.load_average()
    if load is None or pre_pr_headroom.wait_seconds() <= 0:
        return 1.0
    return min(MAX_LOAD_FACTOR, max(1.0, load / host_headroom.default_max_load()))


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

    def _grow(self, name: str) -> bool:
        """Move the deadline out for host load, at most once in a run.

        Returns:
            True when there is more time to wait for ``name``.
        """
        if self._load_read:
            return False
        self._load_read = True
        factor = load_factor()
        self._end += POOL_SECONDS * (factor - 1.0)
        if time.monotonic() >= self._end:
            return False
        print(
            f"NOTE: --jobs: {name} is unfinished after {POOL_SECONDS:.0f} s and the host is busy; "
            f"the limit of this run is now {POOL_SECONDS * factor:.0f} s "
            f"({factor:.2f} times, for the 1-minute load). No action is needed.",
            file=sys.stderr,
        )
        return True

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
            if grow and not self._expired and not future.done() and self._grow(name):
                return self.read(future, name)
            if self._expired:
                message = f"interrupted {name} before its result was available"
            else:
                message = f"exceeded while waiting for {name}"
            self._expired = True
            raise PoolTimeoutError(message) from exc
