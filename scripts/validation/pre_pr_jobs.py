#!/usr/bin/env python3
"""What ``pre_pr.py --jobs`` needs before its gates start in worker processes.

Two decisions sit between the ``--jobs`` flag and ``pre_pr_pool``:

- how many workers the run may use. ``--jobs`` above 1 needs
  ``SKIP_AUTOFIX=1``: without it Markdown Linting rewrites files
  (``markdownlint-cli2 --fix``, ``checks_tooling.validate_markdown_lint``)
  while other gates read them, so the run stays serial and says so.
- what a worker adopts from the caller. A worker starts with an empty base-ref
  cache, so each one would repeat the ``gh pr view`` query and print the
  ``[base-ref] selected`` note again. The caller resolves the base ref once
  and every worker adopts the answer: one query and one note per run, as in
  the serial run (``checks_common._reset_gh_base_cache`` scopes both to a run).
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from typing import TYPE_CHECKING

import checks_common
import pre_pr_console

if TYPE_CHECKING:
    import argparse
    from pathlib import Path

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
