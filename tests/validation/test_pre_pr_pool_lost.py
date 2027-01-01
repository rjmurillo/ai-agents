"""``pre_pr.py --jobs`` when a worker is lost or the pool runs out of time.

``test_pre_pr_pool_fallback.py`` covers that a gate with no worker result runs
in the caller. This file covers what the caller does around that run, and how a
pool timeout is recorded.

Coverage:

- positive: a pool whose gates all have results closes without a raise after
  its deadline, with a worker result and with an inline run; the pool deadline
  leaves the cleanup reserve inside the job's declared run budget and inside
  the lefthook timeout after the slot wait.
- negative: a worker killed with ``SIGKILL`` leaves no gate child beside the
  inline run; a pool timeout is a ``timeout`` row that blocks, in a gate and
  outside one, and the summary is still written.
- edge: what the dead worker wrote to standard error is replayed, with a note,
  before the inline run.

The process tests start real workers, because the claims are about processes
that die.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import multiprocessing
import os
import signal
import tempfile
import time
from concurrent.futures import Future
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
import yaml

from scripts.validation import pre_pr, pre_pr_headroom, pre_pr_pool, pre_pr_pool_deadline
from scripts.validation.evidence import REASON_TIMEOUT, EvidenceState, aggregate, pre_pr_policy
from scripts.validation.pre_pr_pooled_gate import PooledGate
from tests.lib.expectations import expect, expect_equal
from tests.validation import pre_pr_pool_gates as gates
from tests.validation.lefthook_jobs import each_job
from tests.validation.pre_pr_pool_helpers import (
    INLINE_VALUE,
    POOL_STARTS,
    has_ended,
    inline,
    wait_until,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Generator

    from scripts.validation.pre_pr_state import ValidationState

REPO_ROOT = Path(__file__).resolve().parents[2]
_ARGS = argparse.Namespace(quick=False)
_WORKERS = pytest.mark.skipif(not POOL_STARTS, reason="the pool starts no worker here")
# The reserve that the comment on ``pre_pr_pool_deadline.POOL_SECONDS`` names.
_CLEANUP_RESERVE_SECONDS = 30.0


@_WORKERS
@pytest.mark.parametrize("index", [gates.PASSES, gates.DIES])
def test_a_pool_whose_gates_all_have_results_closes_after_its_deadline(
    monkeypatch: pytest.MonkeyPatch, index: int
) -> None:
    limit = 3.0
    monkeypatch.setattr(pre_pr_pool_deadline, "POOL_SECONDS", limit)
    began = time.monotonic()

    with pre_pr_pool.open_gate_pool(gates.REGISTRY, REPO_ROOT, _ARGS, 2) as pool:
        if pool is None:
            pytest.fail("Expected a worker pool")
        result = pool.submit(index, inline, "Gate")()
        # The caller's own work can use up the deadline: an inline run, or the
        # gates that run only in the caller.
        time.sleep(max(0.0, limit + 0.3 - (time.monotonic() - began)))

    expect_equal(result, INLINE_VALUE if index == gates.DIES else True)
    expect(
        wait_until(lambda: not multiprocessing.active_children(), 10),
        "A worker outlived the closed pool",
    )


@_WORKERS
def test_a_killed_worker_leaves_no_gate_child_beside_the_inline_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pids = tmp_path / "pids"
    pool_home = tmp_path / "pool"
    pids.mkdir()
    pool_home.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(pool_home))
    args = argparse.Namespace(quick=False, pid_dir=str(pids))
    children: list[int] = []

    def recorded() -> bool:
        return any(path.read_text(encoding="utf-8") for path in pool_home.glob("*/*.children"))

    try:
        with pre_pr_pool.open_gate_pool(gates.REGISTRY, REPO_ROOT, args, 2) as pool:
            if pool is None:
                pytest.fail("Expected a worker pool")
            waiting = pool.submit(gates.WAITS_WITH_A_CHILD, inline, "Waiting Gate")
            expect(wait_until(lambda: bool(list(pids.glob("*.child"))), 30), "No gate child")
            children = [int(path.stem) for path in pids.glob("*.child")]
            # The worker records a child within one watch interval.
            wait_until(recorded, 3)
            os.kill(int(next(pids.glob("*.pid")).stem), signal.SIGKILL)

            expect(waiting() is INLINE_VALUE, "waiting() is INLINE_VALUE")
            # The inline run just ended, so the child of the dead worker must
            # be stopped already: the two never overlap.
            expect(all(has_ended(child) for child in children), "A gate child ran beside inline")
    finally:
        for child in children:
            with contextlib.suppress(OSError):
                os.killpg(child, signal.SIGKILL)


@_WORKERS
def test_the_stderr_of_a_dead_worker_is_replayed_before_the_inline_run(
    capfd: pytest.CaptureFixture[str],
) -> None:
    with pre_pr_pool.open_gate_pool(gates.REGISTRY, REPO_ROOT, _ARGS, 2) as pool:
        if pool is None:
            pytest.fail("Expected a worker pool")
        dying = pool.submit(gates.COMPLAINS_THEN_DIES, inline, "Dying Gate")

        expect(dying() is INLINE_VALUE, "dying() is INLINE_VALUE")

    errors = capfd.readouterr().err
    label = "NOTE: Dying Gate: standard error of the lost worker follows."
    expect(label in errors, f"No label for the lost stderr in {errors!r}")
    expect(gates.LAST_WORDS in errors, "The dead worker's stderr was lost")
    rerun = "running the gate in this process"
    expect(
        errors.index(label) < errors.index(gates.LAST_WORDS) < errors.index(rerun),
        "The lost stderr must come first, under its label",
    )


def test_a_pool_timeout_in_a_gate_is_a_timeout_row_that_blocks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(pre_pr_pool_deadline, "POOL_SECONDS", 0.0)
    state = pre_pr.ValidationState(compact=True)
    stalled = PooledGate(Future(), lambda: True, "stalled", pre_pr_pool_deadline.PoolDeadline())

    expect(not pre_pr.run_validation("stalled", state, stalled), "A pool timeout was accepted")

    outcome = state.outcomes()[-1]
    expect_equal((outcome.state, outcome.reason), (EvidenceState.FAIL, REASON_TIMEOUT))
    expect(aggregate("pre_pr", state.outcomes(), pre_pr_policy(), 0.0).blocking, "Did not block")


def test_the_stderr_of_a_stalled_worker_is_replayed_under_the_gate_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv(pre_pr_headroom.FAST_STAGE_RAN_ENV, raising=False)
    monkeypatch.setattr(pre_pr_pool_deadline, "POOL_SECONDS", 0.0)
    stderr = tmp_path / "0.stderr"
    stderr.write_text("still fetching\n", encoding="utf-8")
    deadline = pre_pr_pool_deadline.PoolDeadline()
    stalled = PooledGate(Future(), lambda: True, "Stalled Gate", deadline, stderr)

    with pytest.raises(pre_pr_pool_deadline.PoolTimeoutError):
        stalled()

    expect_equal(
        capsys.readouterr().err,
        "NOTE: Stalled Gate: standard error of the stalled worker follows.\nstill fetching\n",
    )


@pytest.mark.parametrize("phase", ["startup", "shutdown"])
def test_a_pool_timeout_outside_a_gate_still_leaves_a_summary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, phase: str
) -> None:
    @contextlib.contextmanager
    def stalled(
        _root: Path, _args: argparse.Namespace, **_use: pre_pr.PoolUse
    ) -> Generator[dict[str, Callable[[], bool]], None, None]:
        if phase == "startup":
            raise pre_pr_pool_deadline.PoolTimeoutError(phase)
        try:
            yield {}
        finally:
            raise pre_pr_pool_deadline.PoolTimeoutError(phase)

    def sequence(
        _root: Path, _args: argparse.Namespace, state: ValidationState, run: Callable[..., bool]
    ) -> None:
        run("Loop Gate", state, lambda: True)

    monkeypatch.setattr(pre_pr, "started_gates", stalled)
    monkeypatch.setattr(pre_pr, "run_all_validations", sequence)
    summary = tmp_path / "summary.json"

    expect_equal(pre_pr.main(["--jobs", "8", "--summary-json", str(summary)]), 1)

    rows = json.loads(summary.read_text(encoding="utf-8"))["results"]
    failed = [(row["validator"], row["reason"]) for row in rows if row["state"] == "FAIL"]
    expect_equal(failed, [("Gate Worker Pool", REASON_TIMEOUT)])
    # A startup timeout comes before the loop, so the loop's gate has no row.
    expect_equal(len(rows), 1 if phase == "startup" else 2)


def test_the_pool_deadline_leaves_the_cleanup_reserve_in_the_hook_budget() -> None:
    document = yaml.safe_load((REPO_ROOT / "lefthook.yml").read_text(encoding="utf-8"))
    budgets: list[float] = []
    for job in each_job(document["pre-push"]["jobs"]):
        env = job.get("env")
        cap = env.get("PRE_PR_OUTER_CAP_SECONDS") if isinstance(env, dict) else None
        if job.get("name") == "pre-pr-validation" and isinstance(cap, str):
            budgets.append(float(cap))

    expect_equal(len(budgets), 1)
    needed = pre_pr_pool_deadline.POOL_SECONDS + _CLEANUP_RESERVE_SECONDS
    # The declared run budget, which is the whole budget in a container.
    expect(
        budgets[0] >= needed,
        f"POOL_SECONDS {pre_pr_pool_deadline.POOL_SECONDS} leaves under "
        f"{_CLEANUP_RESERVE_SECONDS} s of the {budgets[0]} s budget",
    )
    # On a host the pool clock starts after the slot wait, and lefthook kills
    # the job at its timeout. Only there does the limit grow with the load.
    grown = pre_pr_pool_deadline.POOL_SECONDS * pre_pr_headroom.MAX_LOAD_FACTOR
    host = pre_pr_headroom.SLOT_WAIT_SECONDS + grown + _CLEANUP_RESERVE_SECONDS
    expect(
        host <= pre_pr_headroom.LEFTHOOK_TIMEOUT_SECONDS,
        f"the slot wait and the grown pool limit need {host} s of the "
        f"{pre_pr_headroom.LEFTHOOK_TIMEOUT_SECONDS} s lefthook timeout",
    )
