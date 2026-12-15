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
  A started gate the loop never reads would run for nothing, and a gate that
  was not started runs in the loop, so a wrong answer here costs time and
  never a verdict. ``test_pre_pr_jobs.py`` checks this rule against the loop.
- what a worker adopts from the caller. A worker starts with an empty base-ref
  cache, so each one would repeat the ``gh pr view`` query and print the
  ``[base-ref] selected`` note again. The caller resolves the base ref once
  and every worker adopts the answer: one query and one note per run, as in
  the serial run (``checks_common._reset_gh_base_cache`` scopes both to a run).
  One difference stays: when the caller's query fails and a later one in a
  worker succeeds, each such worker prints the note, where the serial run
  prints it once.

One write stays shared: several gates run ``git fetch`` on the base ref
(``checks_common._refresh_remote_base``). ``base_fetch_lock`` lets one fetch
run at a time, so two workers never update the same ref together.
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
# caches below are the ones the gates read. ``pre_pr_pool`` has no such state.
import checks_common
import pre_pr_console
import pre_pr_sequence

from scripts.validation.pre_pr_pool import open_gate_pool

if TYPE_CHECKING:
    import argparse
    from collections.abc import Sequence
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


def adopt_base_ref_state(
    cache: _BaseRefCache, failures: frozenset[tuple[str, str, str]], printed: frozenset[str]
) -> None:
    """Worker side: take the caller's base-ref answer and what it already printed."""
    checks_common._gh_pr_base_cache.update(cache)
    checks_common._gh_pr_base_logged_failures.update(failures)
    pre_pr_console._noted.update(printed)


def base_ref_worker_state(repo_root: Path) -> WorkerState:
    """Caller side: resolve the base ref now; return what each worker adopts.

    The return value is the ``worker_state`` shape ``open_gate_pool`` takes: an
    importable function and its arguments. The arguments are copies, so a
    worker never shares a mutable object with the caller.
    """
    checks_common._resolve_branch_base_ref(repo_root)
    state = (
        dict(checks_common._gh_pr_base_cache),
        frozenset(checks_common._gh_pr_base_logged_failures),
        frozenset(pre_pr_console._noted),
    )
    return adopt_base_ref_state, state


def _run_by_the_loop(table: Sequence[_Gate], args: argparse.Namespace) -> dict[int, _Gate]:
    """The gates the loop will run, by index; see the module docstring."""
    fast_stage_ran = os.environ.get(pre_pr_sequence.FAST_STAGE_RAN_ENV) == "1"
    chosen: dict[int, _Gate] = {}
    for index, gate in enumerate(table):
        deferred = fast_stage_ran and (gate.already_run_by or gate.ci_owned_by)
        quick = gate.skip_when_quick and args.quick
        if not deferred and not quick:
            chosen[index] = gate
    return chosen


@contextlib.contextmanager
def started_gates(
    repo_root: Path, args: argparse.Namespace, registry: Registry = SEQUENCE_REGISTRY
) -> Iterator[_Started]:
    """Start each gate the sequence will run; yield the started gates by name.

    Yields an empty mapping when the run is serial (see ``requested_jobs`` and
    ``_REWRITES_THE_TREE``, or a platform with no ``forkserver``), so every
    gate runs in the loop. ``registry`` is the table the loop reads.
    """
    table: Sequence[_Gate] = getattr(importlib.import_module(registry[0]), registry[1])
    will_run = _run_by_the_loop(table, args)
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
    with open_gate_pool(registry, repo_root, args, jobs, worker_state) as pool:
        started: _Started = {}
        if pool is not None:
            for index, gate in will_run.items():
                if rows[gate.name] == 1:
                    inline = partial(gate.run, repo_root, args)
                    started[gate.name] = pool.submit(index, inline, gate.name)
        yield started


def reading_started(run_validation: Callable[..., bool], started: _Started) -> Callable[..., bool]:
    """Wrap the runner: a started gate returns its worker's result, not a second run."""

    def run(
        name: str, state: object, callback: Callable[[], GateResult], skip: bool = False
    ) -> bool:
        return run_validation(name, state, started.get(name, callback), skip=skip)

    return run
