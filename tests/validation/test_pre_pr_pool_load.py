"""The pool limit grows with the host load, and stays at its base on an idle host.

Coverage:

- positive: on a busy host a gate that needs more than the base limit gets its
  result, and the limit is the base times the load per CPU, with a cap.
- negative: on an idle host the same gate times out at the base; a stalled gate
  on a busy host times out at the grown limit; a direct run, CI and a container
  never grow.
- edge: load equal to the CPU count, a platform with no load average, one load
  read in a run, a load that changes after the read, a gate that ends as its
  wait does, and a pool that closes with and without an unfinished gate.

The clock, the load and the gate are fakes: no test waits, and none depends on
the load of the host that runs it.
"""

from __future__ import annotations

import argparse
import os
from concurrent.futures import Future
from typing import TYPE_CHECKING
from unittest.mock import Mock

import pytest

from scripts.validation import host_headroom, pre_pr_headroom, pre_pr_pool, pre_pr_pool_deadline
from scripts.validation.pre_pr_pool_deadline import POOL_SECONDS, PoolDeadline, PoolTimeoutError
from tests.lib.expectations import expect, expect_equal
from tests.validation import pre_pr_pool_gates as gates

if TYPE_CHECKING:
    from pathlib import Path

_CPUS = 8
_IDLE = 2.0
_BUSY = 12.0  # 1.5 per CPU
_RESULT = "gate result"


class _Host:
    """A clock that only a wait moves, and a load that the test sets."""

    def __init__(self) -> None:
        self.now = 1000.0
        self.load: float | None = _IDLE
        self.load_reads = 0

    def monotonic(self) -> float:
        return self.now

    def load_average(self) -> float | None:
        self.load_reads += 1
        return self.load


class _Gate(Future[str]):
    """A gate that ends ``seconds`` after the clock's start; waiting for it moves the clock."""

    def __init__(self, host: _Host, seconds: float) -> None:
        super().__init__()
        self._host = host
        self._ends = host.now + seconds

    def result(self, timeout: float | None = None) -> str:
        limit = self._host.now + (timeout or 0.0)
        self._host.now = max(self._host.now, min(limit, self._ends))
        if self._ends <= limit and not self.done():
            self.set_result(_RESULT)
        return super().result(timeout=0)


@pytest.fixture
def host(monkeypatch: pytest.MonkeyPatch) -> _Host:
    # The pre-push hook on a host with 8 CPUs.
    fake = _Host()
    monkeypatch.setattr(pre_pr_pool_deadline, "time", fake)
    monkeypatch.setattr(host_headroom, "load_average", fake.load_average)
    monkeypatch.setattr(os, "cpu_count", lambda: _CPUS)
    monkeypatch.setenv(pre_pr_headroom.FAST_STAGE_RAN_ENV, "1")
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.setattr(pre_pr_headroom, "_in_container", lambda: False)
    return fake


@pytest.mark.parametrize(
    ("load", "factor"),
    [(0.0, 1.0), (_IDLE, 1.0), (8.0, 1.0), (_BUSY, 1.5), (16.0, 2.0), (200.0, 2.0), (None, 1.0)],
)
def test_the_allowance_follows_the_load_per_cpu(
    host: _Host, load: float | None, factor: float
) -> None:
    host.load = load

    expect_equal(pre_pr_headroom.load_allowance(100.0, "Gate"), 100.0 * (factor - 1.0))


@pytest.mark.parametrize("place", ["direct run", "CI", "container"])
def test_the_limit_does_not_grow_outside_the_hook_on_a_host(
    host: _Host, monkeypatch: pytest.MonkeyPatch, place: str
) -> None:
    if place == "direct run":
        monkeypatch.delenv(pre_pr_headroom.FAST_STAGE_RAN_ENV)
    elif place == "CI":
        monkeypatch.setenv("CI", "true")
    else:
        monkeypatch.setattr(pre_pr_headroom, "_in_container", lambda: True)
    host.load = 200.0
    began = host.now

    with pytest.raises(PoolTimeoutError, match="exceeded while waiting for Slow Gate"):
        PoolDeadline().read(_Gate(host, POOL_SECONDS + 1), "Slow Gate")

    expect_equal(host.now - began, POOL_SECONDS)


def test_a_gate_past_the_base_limit_passes_on_a_busy_host(
    host: _Host, capsys: pytest.CaptureFixture[str]
) -> None:
    host.load = _BUSY
    deadline = PoolDeadline()

    expect_equal(deadline.read(_Gate(host, POOL_SECONDS + 100), "Slow Gate"), _RESULT)

    expect(not deadline.expired, "The grown limit expired")
    expect_equal(
        capsys.readouterr().err,
        "NOTE: --jobs: the 210 s limit ran out in the wait for Slow Gate; 1-minute load 12.0, "
        "busy above 8; the limit is now 315 s.\n",
    )


@pytest.mark.parametrize(("load", "shown"), [(_IDLE, "2.0"), (None, "unavailable")])
def test_a_gate_past_the_base_limit_times_out_on_an_idle_host(
    host: _Host, capsys: pytest.CaptureFixture[str], load: float | None, shown: str
) -> None:
    host.load = load
    began = host.now
    deadline = PoolDeadline()

    with pytest.raises(PoolTimeoutError, match="exceeded while waiting for Slow Gate"):
        deadline.read(_Gate(host, POOL_SECONDS + 100), "Slow Gate")

    expect_equal((host.now - began, deadline.expired), (POOL_SECONDS, True))
    expect_equal(
        capsys.readouterr().err,
        f"NOTE: --jobs: the 210 s limit ran out in the wait for Slow Gate; 1-minute load {shown}, "
        "busy above 8; the limit is now 210 s.\n",
    )


@pytest.mark.parametrize("load", [_IDLE, _BUSY])
def test_a_gate_that_ends_as_its_wait_runs_out_keeps_its_result(host: _Host, load: float) -> None:
    host.load = load
    gate: Future[str] = Future()

    def wait(timeout: float | None = None) -> str:
        # Time out once, with the result set just after the wait gave up.
        if gate.done():
            return _RESULT
        host.now += timeout or 0.0
        gate.set_result(_RESULT)
        raise TimeoutError

    deadline = PoolDeadline()

    expect_equal(deadline.read(Mock(result=wait), "Gate"), _RESULT)
    expect(not deadline.expired, "A finished gate expired the limit")


def test_load_that_arrives_after_the_start_counts(host: _Host) -> None:
    deadline = PoolDeadline()
    expect_equal(deadline.read(_Gate(host, 50), "First Gate"), _RESULT)
    host.load = _BUSY

    expect_equal(deadline.read(_Gate(host, POOL_SECONDS), "Slow Gate"), _RESULT)


def test_a_stalled_gate_times_out_at_the_grown_limit_after_one_load_read(
    host: _Host, capsys: pytest.CaptureFixture[str]
) -> None:
    host.load = _BUSY
    began = host.now - 10.0
    deadline = PoolDeadline()
    deadline.count_from(began)
    expect_equal(deadline.read(_Gate(host, POOL_SECONDS), "Slow Gate"), _RESULT)
    host.load = 200.0  # A later load does not move the limit again.

    for phase in ("exceeded while waiting for", "interrupted"):
        with pytest.raises(PoolTimeoutError, match=f"{phase} Stalled Gate"):
            deadline.read(_Gate(host, 10_000), "Stalled Gate")

    expect_equal(host.now - began, POOL_SECONDS * 1.5)
    expect_equal(host.load_reads, 1)
    expect_equal(capsys.readouterr().err.count("NOTE:"), 1)


def test_a_run_inside_the_base_limit_never_reads_the_load(host: _Host) -> None:
    host.load = _BUSY

    expect_equal(PoolDeadline().read(_Gate(host, POOL_SECONDS - 1), "Gate"), _RESULT)

    expect_equal(host.load_reads, 0)


def test_a_wait_that_may_not_grow_times_out_at_the_base_on_a_busy_host(host: _Host) -> None:
    host.load = _BUSY
    began = host.now

    deadline = PoolDeadline()

    with pytest.raises(PoolTimeoutError, match="exceeded while waiting for worker shutdown"):
        deadline.read(_Gate(host, POOL_SECONDS + 1), "worker shutdown", grow=False)
    with pytest.raises(PoolTimeoutError, match="interrupted Slow Gate"):  # Expired stays expired.
        deadline.read(_Gate(host, POOL_SECONDS + 1), "Slow Gate")

    expect_equal((host.now - began, host.load_reads), (POOL_SECONDS, 0))


@pytest.mark.skipif(os.name != "posix", reason="worker startup requires POSIX")
@pytest.mark.parametrize("settled", [True, False])
def test_closing_the_pool_grows_the_limit_only_for_an_unfinished_gate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, settled: bool
) -> None:
    gate: Future[str] = Future()
    if settled:
        gate.set_result(_RESULT)
    executor = Mock(submit=Mock(return_value=gate))
    read = Mock()
    monkeypatch.setattr(PoolDeadline, "read", read)
    pool = pre_pr_pool.GatePool(
        executor, gates.REGISTRY, tmp_path, argparse.Namespace(quick=False), tmp_path
    )
    pool.submit(gates.PASSES, Mock(), "Gate")

    pool.close()

    expect_equal(read.call_args.kwargs, {"grow": not settled})
