"""The notes for gates that lost their worker result: one for each cause, and the counts.

``test_pre_pr_pool_no_pool.py`` covers gates that one cause cost their result.
This file covers what separates two causes, and the count note of a pool whose
shutdown raises.

Coverage:

- positive: two gates lost to one error type with one message share one note
  and one count.
- negative: two gates lost to one error type with two messages get a note
  each and no count; a pool whose ``close`` raises still prints its counts.
- edge: only the first line of a message is part of the cause; the file that
  an ``OSError`` names is in the note and not in the cause.
"""

from __future__ import annotations

import argparse
import errno
import os
from concurrent.futures import Future
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from scripts.validation import pre_pr_pool
from scripts.validation.pre_pr_pool_deadline import PoolTimeoutError
from scripts.validation.pre_pr_pooled_gate import LostResults, PooledGate
from tests.lib.expectations import expect, expect_equal
from tests.validation import pre_pr_pool_gates as gates
from tests.validation.pre_pr_pool_helpers import INLINE_VALUE as _INLINE_VALUE
from tests.validation.pre_pr_pool_helpers import inline as _inline

if TYPE_CHECKING:
    from scripts.validation import pre_pr_pool_worker

REPO_ROOT = Path(__file__).resolve().parents[2]

_ARGS = argparse.Namespace(quick=False)
_RUNS_HERE = "running the gate in this process.\n"


def _lose(lost: LostResults, name: str, error: Exception) -> None:
    """Run a gate named ``name`` whose worker result is ``error``, counted in ``lost``."""
    future: Future[pre_pr_pool_worker.GateRun] = Future()
    future.set_exception(error)
    gate = PooledGate(future, _inline, name)
    gate.count_in(lost)
    expect(gate() is _INLINE_VALUE, f"{name} did not run in the caller")


def test_one_type_with_two_messages_is_two_causes(capsys: pytest.CaptureFixture[str]) -> None:
    lost = LostResults()
    _lose(lost, "First", TypeError("cannot pickle 'Lock' object"))
    _lose(lost, "Second", TypeError("cannot pickle 'Socket' object"))
    lost.report()

    expect_equal(
        capsys.readouterr().err,
        "NOTE: First: no result from its worker (TypeError: cannot pickle 'Lock' object); "
        f"{_RUNS_HERE}"
        "NOTE: Second: no result from its worker (TypeError: cannot pickle 'Socket' object); "
        f"{_RUNS_HERE}",
    )


def test_one_type_with_one_message_is_one_cause(capsys: pytest.CaptureFixture[str]) -> None:
    lost = LostResults()
    # The lines after the first differ, and they are not part of the cause.
    _lose(lost, "First", OSError("no space left\nwhile writing result 1"))
    _lose(lost, "Second", OSError("no space left\nwhile writing result 2"))
    lost.report()

    expect_equal(
        capsys.readouterr().err,
        f"NOTE: First: no result from its worker (OSError: no space left); {_RUNS_HERE}"
        "NOTE: --jobs: 2 gates had no result from their worker (OSError: no space left); "
        "each ran in this process.\n",
    )


def test_one_full_disk_is_one_cause_for_gates_with_their_own_files(
    capsys: pytest.CaptureFixture[str],
) -> None:
    lost = LostResults()
    full = os.strerror(errno.ENOSPC)
    for number, name in enumerate(("First", "Second", "Third")):
        # The worker opens one file for each gate, so each error names its own file.
        _lose(lost, name, OSError(errno.ENOSPC, full, f"pool/{number}.stderr"))
    lost.report()

    cause = f"OSError: [Errno {errno.ENOSPC}] {full}"
    expect_equal(
        capsys.readouterr().err,
        f"NOTE: First: no result from its worker ({cause}: 'pool/0.stderr'); "
        f"{_RUNS_HERE}"
        f"NOTE: --jobs: 3 gates had no result from their worker ({cause}); "
        "each ran in this process.\n",
    )


@pytest.mark.skipif(os.name != "posix", reason="requires POSIX workers")
@pytest.mark.skipif(not Path("/proc/self/stat").exists(), reason="the pool needs /proc")
def test_a_pool_whose_close_raises_still_prints_its_counts(
    monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    close = pre_pr_pool.GatePool.close

    def close_then_time_out(pool: pre_pr_pool.GatePool, *, abort: bool = False) -> None:
        close(pool, abort=abort)
        phase = "exceeded during shutdown"
        raise PoolTimeoutError(phase)

    monkeypatch.setattr(pre_pr_pool.GatePool, "close", close_then_time_out)

    def lose_three_gates_then_close() -> None:
        with pre_pr_pool.open_gate_pool(gates.REGISTRY, REPO_ROOT, _ARGS, 2) as pool:
            if pool is None:
                pytest.fail("Expected a value for pool, got None")
            for _gate in range(3):
                pool.lost.first("BrokenProcessPool")

    with pytest.raises(PoolTimeoutError, match="exceeded during shutdown"):
        lose_three_gates_then_close()

    expect_equal(
        capfd.readouterr().err,
        "NOTE: --jobs: 3 gates had no result from their worker (BrokenProcessPool); "
        "each ran in this process.\n",
    )
