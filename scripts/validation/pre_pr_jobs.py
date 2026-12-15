#!/usr/bin/env python3
"""``pre_pr.py --jobs``: start the gates in worker processes, read them in order.

``pre_pr.main`` opens :func:`started_gates` around the sequence loop and hands
the loop a runner wrapped by :func:`reading_started`. The loop in
``pre_pr_sequence.run_all_validations`` does not change: it still decides, in
table order, which gate is skipped and which is run and recorded. A gate it runs
returns the result its worker already has.

Three decisions live here:

- how many workers the run may use. ``--jobs`` above 1 needs
  ``SKIP_AUTOFIX=1``: without it Markdown Linting rewrites files
  (``markdownlint-cli2 --fix``, ``checks_tooling.validate_markdown_lint``)
  while other gates read them, so the run stays serial and says so.
- which gates start. Only a gate the loop will run: not one the pre-push hook
  defers (``already_run_by``, ``ci_owned_by``) and not one ``--quick`` skips.
  A started gate the loop never reads would run for nothing, and a gate that
  was not started runs in the loop, so a wrong answer here costs time and
  never a verdict.
- what a worker adopts from the caller. A worker starts with an empty base-ref
  cache, so each one would repeat the ``gh pr view`` query and print the
  ``[base-ref] selected`` note again. The caller resolves the base ref once
  and every worker adopts the answer: one query and one note per run, as in
  the serial run (``checks_common._reset_gh_base_cache`` scopes both to a run).
"""

from __future__ import annotations

import contextlib
import os
import sys
from collections.abc import Callable, Iterator
from functools import partial
from typing import TYPE_CHECKING

import checks_common
import pre_pr_console
import pre_pr_sequence

from scripts.validation.pre_pr_pool import open_gate_pool

if TYPE_CHECKING:
    import argparse
    from pathlib import Path

    from scripts.validation.evidence import GateResult

_Started = dict[str, Callable[[], "GateResult"]]

_BaseRefCache = dict[tuple[str, str, str], str | None]


def requested_jobs(args: argparse.Namespace) -> int:
    """Worker processes to run gates in; 1 keeps every gate in this process."""
    jobs = int(getattr(args, "jobs", 1) or 1)
    if jobs > 1 and os.environ.get("SKIP_AUTOFIX") != "1":
        print(
            "NOTE: --jobs needs SKIP_AUTOFIX=1 (autofix rewrites files that other "
            "gates read); running the gates one at a time.",
            file=sys.stderr,
        )
        return 1
    return jobs


def adopt_base_ref_state(cache: _BaseRefCache, printed: frozenset[str]) -> None:
    """Worker side: take the caller's base-ref answer and its printed notes."""
    checks_common._gh_pr_base_cache.update(cache)
    pre_pr_console._noted.update(printed)


def base_ref_worker_state(repo_root: Path) -> tuple[Callable[..., None], tuple[object, ...]]:
    """Caller side: resolve the base ref now; return what each worker adopts.

    The return value is the ``worker_state`` shape ``open_gate_pool`` takes: an
    importable function and its arguments. Both arguments are copies, so a
    worker never shares a mutable object with the caller.
    """
    checks_common._resolve_branch_base_ref(repo_root)
    state = (dict(checks_common._gh_pr_base_cache), frozenset(pre_pr_console._noted))
    return adopt_base_ref_state, state


@contextlib.contextmanager
def started_gates(repo_root: Path, args: argparse.Namespace) -> Iterator[_Started]:
    """Start each gate the sequence will run; yield the started gates by name.

    Yields an empty mapping when the run is serial (``requested_jobs`` is 1, or
    the platform has no ``forkserver``), so every gate runs in the loop.
    The gate name is the key, so two rows with one name would share a result;
    ``test_gate_names_are_unique_because_a_result_is_read_by_name`` fails first.
    """
    fast_stage_ran = os.environ.get(pre_pr_sequence.FAST_STAGE_RAN_ENV) == "1"
    registry = (pre_pr_sequence.__name__, "_SEQUENCE")
    worker_state = partial(base_ref_worker_state, repo_root)
    with open_gate_pool(registry, repo_root, args, requested_jobs(args), worker_state) as pool:
        started: _Started = {}
        if pool is not None:
            for index, gate in enumerate(pre_pr_sequence._SEQUENCE):
                deferred = fast_stage_ran and (gate.already_run_by or gate.ci_owned_by)
                if deferred or (gate.skip_when_quick and args.quick):
                    continue
                started[gate.name] = pool.submit(index, partial(gate.run, repo_root, args))
        yield started


def reading_started(run_validation: Callable[..., bool], started: _Started) -> Callable[..., bool]:
    """Wrap the runner: a started gate returns its worker's result, not a second run."""

    def run(
        name: str, state: object, callback: Callable[[], GateResult], skip: bool = False
    ) -> bool:
        return run_validation(name, state, started.get(name, callback), skip=skip)

    return run
