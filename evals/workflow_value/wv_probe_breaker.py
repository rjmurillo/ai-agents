"""Stop the probes of a harness after a run of failed probes."""

from __future__ import annotations

import sys
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING, Protocol, TypeVar

if TYPE_CHECKING:
    from collections.abc import Callable

    from . import wv_attempts
    from .wv_types import Doc


class Probe(Protocol):
    """What the guard reads of a probe job: a `wv_probes.Probe`."""

    @property
    def harness(self) -> str: ...

    @property
    def arm(self) -> str: ...

    @property
    def label(self) -> str: ...


P = TypeVar("P", bound=Probe)


def guarded(job: Probe, breaker: wv_attempts.Breaker, run: Callable[[], Doc]) -> Doc:
    """Run one probe unless the breaker stopped its harness, and count the result.

    A row with an `error` field counts as a failed probe. Any other row resets the count.

    Returns:
        The row of the probe, or an error row that starts with `skipped: `.
    """
    if breaker.tripped(job.harness):
        return {
            "label": job.label,
            "harness": job.harness,
            "arm": job.arm,
            "error": f"skipped: the breaker stopped {job.harness}",
        }
    row = run()
    breaker.note(job.harness, str(row["error"]) if "error" in row else None)
    return row


def run_all(
    jobs: list[P], breaker: wv_attempts.Breaker, workers: int, run: Callable[[P], Doc]
) -> list[Doc]:
    """Run every probe on a pool, guarded by the breaker, and print each stopped harness.

    Returns:
        One row per job, in job order.
    """
    with ThreadPoolExecutor(max_workers=workers) as pool:
        rows = list(pool.map(lambda job: guarded(job, breaker, lambda: run(job)), jobs))
    for line in breaker.lines():
        print(line, file=sys.stderr)
    return rows
