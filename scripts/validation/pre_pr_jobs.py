#!/usr/bin/env python3
"""``pre_pr.py --jobs``: start the gates in worker processes, read them in order.

``pre_pr.main`` opens :func:`started_gates` around the sequence loop and hands
the loop a runner wrapped by :func:`reading_started`. The loop in
``pre_pr_sequence.run_all_validations`` does not change: it still decides, in
table order, which gate is skipped and which is run and recorded. A gate it runs
returns the result its worker already has.

Gates may overlap only when none of them changes what another reads. The
decisions that keep that true live here:

- how many workers the run may use. ``--jobs`` above 1 needs
  ``SKIP_AUTOFIX=1``: without it Markdown Linting rewrites files
  (``markdownlint-cli2 --fix``, ``checks_tooling.validate_markdown_lint``)
  while other gates read them. A gate in ``_REWRITES_THE_TREE`` that will run
  has the same effect. In both cases the run stays serial and says so. The
  count is also held to the CPUs this process may use.
- which gates start. Only a gate the loop will run: not one the pre-push hook
  defers (``already_run_by``, ``ci_owned_by``) and not one ``--quick`` skips.
  That rule is ``pre_pr_sequence.rows_the_loop_runs``, which reads the two
  skip rules the loop reads. A started gate the loop never reads would run for
  nothing, and a gate that was not started runs in the loop, so a wrong answer
  there costs time and never a verdict. ``test_pre_pr_jobs.py`` checks it
  against the loop.
- what a worker adopts from the caller. A worker starts with an empty base-ref
  cache, so each one would repeat the ``gh pr view`` query and print the
  ``[base-ref] selected`` note again. The caller resolves the base ref once
  and every worker adopts the answer: one query and one note per run, as in
  the serial run (``checks_common._reset_gh_base_cache`` scopes both to a run).
  One difference stays: when the caller's query fails and a later one in a
  worker succeeds, each such worker prints the note, where the serial run
  prints it once.

One write stays shared: several gates run ``git fetch`` on the base ref
(``checks_common._refresh_remote_base``). ``fetches_in_turn`` gives the caller
and each worker a fetch runner that holds the lock of ``base_fetch_lock``, so
two processes of a run never update the same ref together. The caller sets its
runner before the pool opens, so its first fetch holds the lock too. A run in
one process sets no runner and takes no lock.

One order stays: the first fetch ends before a gate reads the base ref. One
at a time, the first gate that fetches ends before the next gate starts.
Workers have no such order, so the caller fetches once before the pool opens
(``_fetch_before_the_workers``).
"""

from __future__ import annotations

import contextlib
import importlib
import os
import sys
from collections import Counter
from collections.abc import Callable, Iterator
from functools import partial
from typing import TYPE_CHECKING

# Bare names, as ``pre_pr.py`` imports them: one module object each, so the
# caches below are the ones the gates read.
import checks_ci_parity
import checks_common
import pre_pr_console
import pre_pr_sequence
from base_fetch_lock import one_fetch_at_a_time

# By package name, as ``pre_pr_pool`` imports its worker module: a worker
# process finds ``run_gate`` and ``start_worker`` under that name. The module
# holds no state that a gate reads, so a second module object does no harm.
from scripts.validation.pre_pr_pool import open_gate_pool

if TYPE_CHECKING:
    import argparse
    from pathlib import Path

    from pre_pr_sequence import _Gate

    from scripts.validation.evidence import GateResult
    from scripts.validation.pre_pr_pool import WorkerState
    from scripts.validation.pre_pr_pool_worker import Registry

_BaseRefCache = dict[tuple[str, str, str], str | None]
_Started = dict[str, Callable[[], "GateResult"]]

#: Where a worker finds the gate table.
SEQUENCE_REGISTRY: Registry = ("pre_pr_sequence", "_SEQUENCE")

#: Gates that rewrite tracked files while they run, so no other gate may read
#: the tree at the same time. ``build_all.py --check`` regenerates the generated
#: trees and restores them when it ends (``check_generated_staleness.py``).
#: The pre-push hook defers that gate to CI, so the hook still uses workers.
_REWRITES_THE_TREE = frozenset({"Generated Artifact Staleness"})


def _note(message: str) -> None:
    print(f"NOTE: {message}", file=sys.stderr)


def requested_jobs(args: argparse.Namespace) -> int:
    """Worker processes to run gates in; 1 keeps every gate in this process."""
    jobs = int(getattr(args, "jobs", 1) or 1)
    if jobs > 1 and os.environ.get("SKIP_AUTOFIX") != "1":
        _note(
            "--jobs needs SKIP_AUTOFIX=1 (autofix rewrites files that other "
            "gates read); running the gates one at a time."
        )
        return 1
    return min(jobs, os.process_cpu_count() or 1)


def fetches_in_turn(repo_root: Path) -> None:
    """Make each ``git fetch`` of this process wait for its turn in this clone.

    Sets ``checks_common.fetch_runner``. The runner calls
    ``checks_common._run_subprocess`` under ``one_fetch_at_a_time``.
    """

    def in_turn(command: list[str], *, env: dict[str, str], timeout: int) -> tuple[int, str, str]:
        with one_fetch_at_a_time(repo_root):
            return checks_common._run_subprocess(command, env=env, timeout=timeout)

    checks_common.fetch_runner = in_turn


def adopt_base_ref_state(
    repo_root: Path,
    cache: _BaseRefCache,
    failures: frozenset[tuple[str, str, str]],
    printed: frozenset[str],
) -> None:
    """Worker side: fetch in turn; take the caller's base-ref answer and what it printed."""
    fetches_in_turn(repo_root)
    answers, logged = checks_common.base_ref_state()
    answers.update(cache)
    logged.update(failures)
    pre_pr_console.noted().update(printed)


def _fetch_before_the_workers(repo_root: Path) -> None:
    """Refresh the base ref once, before a worker can read it.

    ``checks_ci_parity._require_base_ref`` is the function the first fetching
    gate calls, so this is that gate's fetch, moved ahead of the pool. A
    failure is not reported here: each gate that needs a fresh ref calls the
    function again and fails with its own message.
    """
    with contextlib.suppress(checks_ci_parity.BaseRefUnavailable):
        checks_ci_parity._require_base_ref(repo_root, "The gate workers")


def base_ref_worker_state(repo_root: Path) -> WorkerState:
    """Caller side: resolve and fetch the base ref now; return what each worker adopts.

    The return value is the ``worker_state`` shape ``open_gate_pool`` takes: an
    importable function and its arguments. The arguments are copies, so a
    worker never shares a mutable object with the caller. An error from the
    resolver or the fetch is noted and does not stop the state.
    """
    try:
        checks_common._resolve_branch_base_ref(repo_root)
        _fetch_before_the_workers(repo_root)
    except Exception as failed:
        # The workers still need the rest of the state: with none, a worker
        # sets no fetch runner (``pre_pr_pool._computed``).
        _note(
            f"--jobs: the base ref was not resolved before the workers started "
            f"({type(failed).__name__}: {failed}); each gate resolves it."
        )
    answers, logged = checks_common.base_ref_state()
    return adopt_base_ref_state, (
        repo_root,
        dict(answers),
        frozenset(logged),
        frozenset(pre_pr_console.noted()),
    )


@contextlib.contextmanager
def started_gates(
    repo_root: Path, args: argparse.Namespace, registry: Registry = SEQUENCE_REGISTRY
) -> Iterator[_Started]:
    """Start each gate the sequence will run; yield the started gates by name.

    Yields an empty mapping when the run is serial (see ``requested_jobs`` and
    ``_REWRITES_THE_TREE``, or a platform with no ``forkserver``), so every
    gate runs in the loop. ``registry`` is the table the loop reads.
    """
    table: tuple[_Gate, ...] = getattr(importlib.import_module(registry[0]), registry[1])
    will_run = pre_pr_sequence.rows_the_loop_runs(table, args)
    jobs = requested_jobs(args)
    rewriters = sorted({gate.name for gate in will_run.values()} & _REWRITES_THE_TREE)
    if jobs > 1 and rewriters:
        _note(
            f"--jobs: {', '.join(rewriters)} rewrites files while it runs; "
            "running the gates one at a time."
        )
        jobs = 1
    # The loop reads a result by gate name, so a name that two rows share
    # never starts: both rows run in the loop.
    rows = Counter(gate.name for gate in table)
    worker_state = partial(base_ref_worker_state, repo_root)
    runner_before = checks_common.fetch_runner
    try:
        if jobs > 1:
            # Before the pool opens: the pool calls ``worker_state``, which runs
            # the first fetch of this process, and the loop runs some gates in
            # this process while workers fetch.
            fetches_in_turn(repo_root)
        with open_gate_pool(registry, repo_root, args, jobs, worker_state) as pool:
            started: _Started = {}
            if pool is None:
                # No workers after all: one process has no fetch to wait for.
                checks_common.fetch_runner = runner_before
            else:
                for index, gate in will_run.items():
                    if rows[gate.name] == 1:
                        inline = partial(gate.run, repo_root, args)
                        started[gate.name] = pool.submit(index, inline, gate.name)
            yield started
    finally:
        checks_common.fetch_runner = runner_before


def reading_started(run_validation: Callable[..., bool], started: _Started) -> Callable[..., bool]:
    """Wrap the runner: a started gate returns its worker's result, not a second run."""

    def run(
        name: str, state: object, callback: Callable[[], GateResult], skip: bool = False
    ) -> bool:
        return run_validation(name, state, started.get(name, callback), skip=skip)

    return run
