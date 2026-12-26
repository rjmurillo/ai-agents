"""``pre_pr.py --jobs``: start the gates in worker processes, read them in order.

``pre_pr.main`` opens :func:`started_gates` around the sequence loop and hands the loop a runner
wrapped by :func:`reading_started`. The loop in ``pre_pr_sequence.run_all_validations`` does not
change: it still decides, in table order, which gate is skipped and which is run and recorded. A
gate it runs returns the result its worker already has.

Gates may overlap only when none of them changes what another reads. The decisions that keep that
true live here:

- how many workers the run may use. ``--jobs`` above 1 needs ``SKIP_AUTOFIX=1``: without it
  Markdown Linting rewrites files (``markdownlint-cli2 --fix``,
  ``checks_tooling.validate_markdown_lint``) while other gates read them. A gate in
  ``REWRITES_THE_TREE`` that will run has the same effect. In both cases the run stays serial and
  says so. The count is also held to the CPUs this process may use.
- which gates start. Only a gate the loop will run: not one the pre-push hook defers
  (``already_run_by``, ``ci_owned_by``) and not one ``--quick`` skips. That rule is
  ``pre_pr_sequence.skip_reason``, the function the loop reads for every row. A started gate the
  loop never reads would run for nothing, and a gate that was not started runs in the loop, so a
  wrong answer there costs time and never a verdict. ``test_pre_pr_jobs.py`` runs the loop and
  fails when the started rows differ from the rows it runs.
- what a worker adopts from the caller. A worker starts with an empty base-ref cache, so each one
  would repeat the ``gh pr view`` query and print the ``[base-ref] selected`` note again. The
  caller resolves the base ref once and every worker adopts the answer: one query and one note per
  run, as in the serial run (``checks_common._reset_gh_base_cache`` scopes both to a run). One
  difference stays: when the caller's query fails and a later one in a worker succeeds, each such
  worker prints the note, where the serial run prints it once. Each worker also adopts the results
  of the refreshes that the caller retried (``base_refresh.retried_snapshot``), so it does not ask
  the remote again after a timeout that the caller met before the pool opened.

The pool puts one shared write in turn: several gates run ``git fetch`` on the base ref
(``checks_common._refresh_remote_base``). ``fetches_in_turn`` gives the caller and each worker the
lock from ``base_fetch_lock``, unless the lock times out. The caller sets its lock before the pool
opens. A run selected as serial takes no lock. Each other path that two gates write has the lock or
the atomic write of its tool: ``.project-toolkit/metrics/gate-latency-w8-shared-writes.md``.

One order stays: the first fetch ends before a gate reads the base ref. One at a time, the first
gate that fetches ends before the next gate starts. Workers have no such order, so the caller
fetches once before the pool opens (``base_ref_worker_state``).
"""

from __future__ import annotations

import contextlib
import importlib
import os
from collections import Counter
from collections.abc import Callable, Generator
from functools import partial
from typing import TYPE_CHECKING

# Bare names, as ``pre_pr.py`` imports them: one module object each, so the
# caches below are the ones the gates read.
import checks_ci_parity
import checks_common
import pre_pr_console
import pre_pr_sequence
from base_fetch_lock import one_fetch_at_a_time

# By package name, as ``pre_pr_pool`` imports its worker modules: a worker
# process finds ``run_gate`` and ``start_worker`` under that name. The module
# holds no state that a gate reads, so a second module object does no harm.
from scripts.validation.evidence import REASON_TIMEOUT, CheckOutcome
from scripts.validation.pre_pr_pool import open_gate_pool
from scripts.validation.pre_pr_pool_deadline import PoolTimeoutError
from scripts.validation.pre_pr_pool_debug import logger
from scripts.validation.pre_pr_pooled_gate import PooledGate, note

if TYPE_CHECKING:
    import argparse
    from pathlib import Path

    from pre_pr_sequence import Gate

    from scripts.validation import base_refresh
    from scripts.validation.evidence import GateResult
    from scripts.validation.pre_pr_pool import WorkerState
    from scripts.validation.pre_pr_pool_worker import Registry
    from scripts.validation.pre_pr_state import ValidationState
else:
    import base_refresh  # by bare name at run time, as its docstring asks: one module, one class

_BaseRefCache = dict[tuple[str, str, str], str | None]
_Started = dict[str, Callable[[], "GateResult"]]

#: Where a worker finds the gate table.
SEQUENCE_REGISTRY: Registry = ("pre_pr_sequence", "_SEQUENCE")

#: The summary row of a pool timeout that no gate row holds.
POOL_ROW = "Gate Worker Pool"

#: Gates that rewrite tracked files while they run, so no other gate may read
#: the tree at the same time. ``build_all.py --check`` regenerates the generated
#: trees and restores them when it ends (``check_generated_staleness.py``).
#: The pre-push hook defers that gate to CI, so the hook still uses workers.
REWRITES_THE_TREE = frozenset({"Generated Artifact Staleness"})


class PoolUse:
    """What the worker pool did in one run, for the summary JSON.

    On the console, a run that fell back from the workers to this process is
    only slower, and the notes that say why go to standard error. The summary
    is the output that a timing record keeps. So it holds the worker count
    and each gate that was offered to a worker and ran in this process.
    """

    def __init__(self) -> None:
        #: The worker limit of the pool that opened; 0 when none did.
        self.workers = 0
        #: By gate name, what the pool returned for each gate offered to it.
        self.offered: _Started = {}

    def summary(self) -> dict[str, int | list[str]]:
        """Return the ``worker_pool`` object of the summary JSON.

        Returns:
            The worker count, 0 when every offered gate runs in this process;
            the count of gates offered to the pool; and the names of the
            offered gates that this process runs: the pool refused the gate,
            or its worker had no result.
        """
        in_caller = [
            name
            for name, gate in self.offered.items()
            if not isinstance(gate, PooledGate) or gate.ran_in_caller
        ]
        return {
            "workers": self.workers if len(in_caller) < len(self.offered) else 0,
            "gates_offered": len(self.offered),
            "gates_run_in_caller": in_caller,
        }


def requested_jobs(args: argparse.Namespace) -> int:
    """Worker processes to run gates in; 1 keeps every gate in this process.

    Returns:
        The requested count limited by available CPUs and the autofix policy.
    """
    jobs = int(getattr(args, "jobs", 1) or 1)
    if jobs > 1 and os.environ.get("SKIP_AUTOFIX") != "1":
        note(
            "--jobs needs SKIP_AUTOFIX=1 (autofix rewrites files that other "
            "gates read); running the gates one at a time."
        )
        return 1
    return min(jobs, os.process_cpu_count() or 1)


def fetches_in_turn(repo_root: Path) -> None:
    """Serialize base refreshes in this clone while workers run."""
    checks_common.fetch_lock = partial(one_fetch_at_a_time, repo_root)


def gates(registry: Registry = SEQUENCE_REGISTRY) -> tuple[Gate, ...]:
    """Read the live registry by the same name each worker imports.

    Returns:
        Gate rows in reporting order.
    """
    table: tuple[Gate, ...] = getattr(importlib.import_module(registry[0]), registry[1])
    return table


def adopt_base_ref_state(
    repo_root: Path,
    cache: _BaseRefCache,
    failures: frozenset[tuple[str, str, str]],
    printed: frozenset[str],
    retried: base_refresh.Retried = (),
) -> None:
    """Worker side: fetch in turn; take the caller's base-ref answer and what it printed."""
    fetches_in_turn(repo_root)
    checks_common.adopt_base_ref_state(cache, failures)
    pre_pr_console.reset_noted(printed)
    base_refresh.reset_refresh_timeouts(retried)


def base_ref_worker_state(repo_root: Path) -> WorkerState:
    """Caller side: resolve and fetch the base ref now; return what each worker adopts.

    The return value is the ``worker_state`` shape ``open_gate_pool`` takes: an importable function
    and its arguments. The arguments are copies, so a worker never shares a mutable object with the
    caller. An error from the resolver or the fetch is noted and does not stop the state.

    Returns:
        The initializer and its snapshot of the parent process.
    """
    try:
        checks_common.resolve_branch_base_ref(repo_root)
        # Warm the same ref the first gate will require. Each gate then reports its own result.
        checks_ci_parity.require_base_ref(repo_root, "The gate workers")
    except (checks_ci_parity.BaseRefUnavailable, checks_common.BaseRefreshTimeoutError):
        logger.debug("The first base refresh failed", exc_info=True)
        note("initial base refresh failed (PRE_PR_POOL_DEBUG=1 shows the cause). Gates still run.")
    except (OSError, RuntimeError, ValueError) as failed:
        # The workers still need the rest of the state: with none, a worker
        # sets no fetch lock (``pre_pr_pool._computed``).
        logger.debug("The base ref was not resolved before the workers started", exc_info=True)
        note(
            f"--jobs: the base ref was not resolved before the workers started "
            f"({type(failed).__name__}: {failed}); each gate resolves it."
        )
    answers, logged = checks_common.base_ref_state()
    seen = (answers, frozenset(logged), pre_pr_console.noted(), base_refresh.retried_snapshot())
    return adopt_base_ref_state, (repo_root, *seen)


@contextlib.contextmanager
def started_gates(
    repo_root: Path,
    args: argparse.Namespace,
    registry: Registry = SEQUENCE_REGISTRY,
    use: PoolUse | None = None,
) -> Generator[_Started, None, None]:
    """Start each gate the sequence will run; yield the started gates by name.

    Yields an empty mapping when the run is serial (see ``requested_jobs``,
    ``REWRITES_THE_TREE`` and ``pre_pr_pool.open_gate_pool``), so every
    gate runs in the loop. ``registry`` is the table the loop reads.
    ``use`` receives what the pool did, for the summary JSON.

    Yields:
        Callbacks indexed by gate name, empty for a serial run.
    """
    use = use or PoolUse()
    table = gates(registry)
    fast_stage_ran = os.environ.get(pre_pr_sequence.FAST_STAGE_RAN_ENV) == "1"
    will_run = {
        index: gate
        for index, gate in enumerate(table)
        if not pre_pr_sequence.skip_reason(gate, args, fast_stage_ran=fast_stage_ran)
    }
    jobs = requested_jobs(args)
    rewriters = sorted({gate.name for gate in will_run.values()} & REWRITES_THE_TREE)
    if jobs > 1 and rewriters:
        note(
            f"--jobs: {', '.join(rewriters)} rewrites files while it runs; "
            "running the gates one at a time."
        )
        jobs = 1
    # The loop reads a result by gate name, so a name that two rows share
    # never starts: both rows run in the loop.
    rows = Counter(gate.name for gate in table)
    worker_state = partial(base_ref_worker_state, repo_root)
    lock_before = checks_common.fetch_lock
    try:
        if jobs > 1:
            # Before the pool opens: the pool calls ``worker_state``, which runs
            # the first fetch of this process, and the loop runs some gates in
            # this process while workers fetch.
            fetches_in_turn(repo_root)
        with open_gate_pool(registry, repo_root, args, jobs, worker_state) as pool:
            started: _Started = {}
            if pool is None:
                # Serial gates need no lock after setup.
                checks_common.fetch_lock = lock_before
            else:
                use.workers = jobs
                for index, gate in will_run.items():
                    if rows[gate.name] == 1:
                        inline = partial(gate.run, repo_root, args)
                        started[gate.name] = pool.submit(index, inline, gate.name)
                        use.offered[gate.name] = started[gate.name]
            yield started
    finally:
        checks_common.fetch_lock = lock_before


@contextlib.contextmanager
def recording_pool_timeout(state: ValidationState) -> Generator[None, None, None]:
    """Record a pool timeout that no gate row holds, so the run still ends with a summary.

    A pool that runs out of time while a gate waits is that gate's row
    (``pre_pr.run_validation``). One that runs out while the workers start, or
    while they end with a gate still unfinished, raises outside every gate.
    This puts it in ``state`` as a failed row of its own. The row blocks.
    """
    try:
        yield
    except PoolTimeoutError as stalled:
        detail = f"Validation error: {stalled}"
        state.record(POOL_ROW, CheckOutcome.failed(POOL_ROW, reason=REASON_TIMEOUT, detail=detail))
        print(f"[FAIL] {POOL_ROW}: {stalled}")


def reading_started(run_validation: Callable[..., bool], started: _Started) -> Callable[..., bool]:
    """Wrap the runner: a started gate returns its worker's result, not a second run.

    Returns:
        A runner that uses a worker result when the gate has one.
    """

    def run(
        name: str, state: ValidationState, callback: Callable[[], GateResult], *, skip: bool = False
    ) -> bool:
        return run_validation(name, state, started.pop(name, callback), skip=skip)

    return run
