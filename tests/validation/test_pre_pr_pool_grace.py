"""The time limits of a stop in the gate pool, against the limit they depend on.

A gate's child process gets ``subprocess_runner._TERM_GRACE`` between SIGTERM
and SIGKILL. Two limits of the pool are stated relative to it, in comments
that name this file:

- ``pre_pr_pool_children.TERM_GRACE_SECONDS`` is the same grace, for a child
  of a lost worker that the caller stops.
- ``pre_pr_pool_stop.STOP_GRACE_SECONDS`` is longer, so a worker that unwinds
  its gate has time to stop the gate's child before the hard exit.

Coverage:

- positive: the two limits hold those relations to the runner's value.
- negative and edge: none. A constant has no input to vary.
"""

from __future__ import annotations

from scripts.validation import pre_pr_pool_children, pre_pr_pool_stop, subprocess_runner
from tests.lib.expectations import expect, expect_equal

# The runner keeps its grace private. Read it by name, once.
_TERM_GRACE: float = vars(subprocess_runner)["_TERM_GRACE"]


def test_a_child_of_a_lost_worker_gets_the_grace_of_the_runner() -> None:
    expect_equal(pre_pr_pool_children.TERM_GRACE_SECONDS, _TERM_GRACE)


def test_a_stopping_worker_outlasts_the_stop_of_its_gate_child() -> None:
    expect(
        pre_pr_pool_stop.STOP_GRACE_SECONDS > _TERM_GRACE,
        f"The worker stop limit {pre_pr_pool_stop.STOP_GRACE_SECONDS} s does not exceed "
        f"the child grace {_TERM_GRACE} s",
    )
