"""The summary JSON records what the worker pool did: ``worker_pool``.

A run that fell back from the workers to the calling process prints a note on
standard error and is only slower on the console. A timing record keeps the
summary JSON, so the summary must show the worker count and each gate that was
offered to a worker and ran in the caller (``pre_pr_jobs.PoolUse``).

Coverage:

- positive: ``main`` writes the pool's use under ``worker_pool``; a gate
  whose worker had a result is counted and not named.
- negative: a gate whose worker had no result, and a gate the pool refused,
  are named in ``gates_run_in_caller``.
- edge: a serial run writes 0 workers and no gates; a pool that refuses its
  first gate writes 0 workers and names every gate; the key is absent when the
  caller of ``write_summary_json`` gives no pool use.
"""

from __future__ import annotations

import contextlib
import json
import os
from concurrent.futures import Future
from concurrent.futures.process import BrokenProcessPool
from typing import TYPE_CHECKING
from unittest.mock import Mock

import pytest

from scripts.validation import pre_pr, pre_pr_pool, pre_pr_report
from scripts.validation.evidence import CheckOutcome, aggregate, pre_pr_policy
from scripts.validation.pre_pr_pool_worker import GateRun
from scripts.validation.pre_pr_pooled_gate import PooledGate
from tests.lib.expectations import expect, expect_equal
from tests.validation import pre_pr_jobs_drive
from tests.validation.pre_pr_jobs_drive import REPO_ROOT, pre_pr_jobs, pre_pr_sequence
from tests.validation.pre_pr_pool_helpers import INLINE_VALUE, inline

if TYPE_CHECKING:
    import argparse
    from collections.abc import Callable, Generator
    from pathlib import Path

    from scripts.validation.evidence import GateResult
    from scripts.validation.pre_pr_pool_worker import Registry
    from scripts.validation.pre_pr_state import ValidationState

_SERIAL = {"workers": 0, "gates_offered": 0, "gates_run_in_caller": []}
no_rewriters = pre_pr_jobs_drive.no_rewriters


def _offered() -> dict[str, Callable[[], GateResult]]:
    """Build one gate with a worker result, one with a lost worker, one the pool refused.

    Returns:
        The three callables by gate name, as the pool returns them.
    """
    done: Future[GateRun] = Future()
    done.set_result(GateRun(value=INLINE_VALUE))
    lost: Future[GateRun] = Future()
    lost.set_exception(BrokenProcessPool("a worker died"))
    return {
        "Done": PooledGate(done, inline, "Done"),
        "Lost": PooledGate(lost, inline, "Lost"),
        "Refused": inline,
    }


def test_the_summary_names_each_offered_gate_that_ran_in_the_caller(
    capsys: pytest.CaptureFixture[str],
) -> None:
    use = pre_pr_jobs.PoolUse()
    use.workers = 2
    use.offered.update(_offered())
    before = use.summary()

    for gate in use.offered.values():
        expect(gate() is INLINE_VALUE, "gate() is INLINE_VALUE")

    # Before the read, a gate with a worker is not yet known to be lost.
    expect_equal(before["gates_run_in_caller"], ["Refused"])
    expect_equal(
        use.summary(),
        {"workers": 2, "gates_offered": 3, "gates_run_in_caller": ["Lost", "Refused"]},
    )
    expect("NOTE: Lost: no result from its worker" in capsys.readouterr().err, "No note")


def test_a_serial_run_has_no_workers_and_no_offered_gate() -> None:
    use = pre_pr_jobs.PoolUse()
    args = pre_pr.build_parser().parse_args(["--quick"])

    with pre_pr_jobs.started_gates(REPO_ROOT, args, use=use) as started:
        expect_equal(started, {})

    expect_equal(use.summary(), _SERIAL)


@pytest.mark.skipif(os.name != "posix", reason="worker startup requires POSIX")
@pytest.mark.usefixtures("no_rewriters")
def test_a_pool_that_refuses_its_first_gate_has_no_workers_and_names_every_gate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    executor = Mock()
    executor.submit.side_effect = RuntimeError("cannot start a worker")

    @contextlib.contextmanager
    def opened(
        registry: Registry,
        root: Path,
        args: argparse.Namespace,
        _jobs: int,
        _state: Callable[[], pre_pr_pool.WorkerState],
    ) -> Generator[pre_pr_pool.GatePool, None, None]:
        yield pre_pr_pool.GatePool(executor, registry, root, args, tmp_path)

    monkeypatch.setattr(pre_pr_jobs, "open_gate_pool", opened)
    monkeypatch.setattr(os, "process_cpu_count", lambda: 8)
    monkeypatch.setenv("SKIP_AUTOFIX", "1")
    monkeypatch.delenv(pre_pr_sequence.FAST_STAGE_RAN_ENV, raising=False)
    use = pre_pr_jobs.PoolUse()
    two_jobs = pre_pr.build_parser().parse_args(["--jobs", "2"])

    with pre_pr_jobs.started_gates(REPO_ROOT, two_jobs, use=use) as started:
        offered = list(started)

    executor.submit.assert_called_once()
    expect(len(offered) > 1, f"Expected several offered gates, got {offered}")
    expect_equal(
        use.summary(), {"workers": 0, "gates_offered": len(offered), "gates_run_in_caller": offered}
    )


def _main_with(
    monkeypatch: pytest.MonkeyPatch,
    summary: Path,
    offered: dict[str, Callable[[], GateResult]],
) -> dict[str, int | list[str]]:
    """Run ``main`` over a pool that offered ``offered`` to 2 workers.

    Returns:
        The ``worker_pool`` object of the summary that ``main`` wrote.
    """

    @contextlib.contextmanager
    def started(
        _root: Path, _args: argparse.Namespace, *, use: pre_pr_jobs.PoolUse
    ) -> Generator[dict[str, Callable[[], GateResult]], None, None]:
        if offered:
            use.workers = 2
        use.offered.update(offered)
        yield dict(offered)

    def sequence(
        _root: Path, _args: argparse.Namespace, state: ValidationState, run: Callable[..., bool]
    ) -> None:
        for name in offered or {"Loop Gate": inline}:
            run(name, state, inline)

    monkeypatch.setattr(pre_pr, "started_gates", started)
    monkeypatch.setattr(pre_pr, "run_all_validations", sequence)

    expect_equal(pre_pr.main(["--jobs", "2", "--summary-json", str(summary)]), 0)

    document = json.loads(summary.read_text(encoding="utf-8"))
    expect_equal(len(document["results"]), len(offered) or 1)
    pool: dict[str, int | list[str]] = document["worker_pool"]
    return pool


def test_main_writes_the_gates_that_ran_in_the_caller(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pool = _main_with(monkeypatch, tmp_path / "summary.json", _offered())

    expect_equal(
        pool, {"workers": 2, "gates_offered": 3, "gates_run_in_caller": ["Lost", "Refused"]}
    )


def test_main_writes_no_workers_for_a_run_that_started_no_gate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    expect_equal(_main_with(monkeypatch, tmp_path / "summary.json", {}), _SERIAL)


def test_the_key_is_absent_when_the_writer_gets_no_pool_use(tmp_path: Path) -> None:
    summary = aggregate(
        "pre_pr", [CheckOutcome.passed("v", revision="HEAD", scope="tree")], pre_pr_policy(), 0.0
    )
    destination = tmp_path / "summary.json"

    pre_pr_report.write_summary_json(summary, str(destination))

    expect("worker_pool" not in json.loads(destination.read_text(encoding="utf-8")), "Key present")
