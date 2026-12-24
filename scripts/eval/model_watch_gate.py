#!/usr/bin/env python3
"""The live gate for `model_watch.py` (issue #8325): the last check before a model spends money.

Exit codes (AGENTS.md): this module has no entry point; `model_watch.py` owns them.
"""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING, NamedTuple

from model_watch_corpus import JOB_BUDGET_S, RACED_REASON, TIME_REASON

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from model_watch_report import GitHubIssues


class GateConfig(NamedTuple):
    """What the live gate needs besides the issue source.

    `live_cost_s` is the budget of one live model and `clock` a monotonic
    clock in seconds, so a test can fake the passing of time.
    """

    out_dir: Path
    forced: bool
    claim: bool
    live_cost_s: int
    clock: Callable[[], float]


class LiveGate:
    """Gate a model's first live run: check the clock, read the issue list, claim, take the slot.

    A forced re-run does not read again: it trusts `known`, the list `check` read first.
    A non-forced, non-smoke model is deferred when the time left in the job
    (`JOB_BUDGET_S` minus the run clock) cannot cover one live budget, so the
    job is never killed after a claim. A deferred model is not filed.

    The gate is asked only after a corpus passed its free steps, so a model
    that fails them spends nothing and does not take the live slot. A
    forced re-run never defers and never takes the slot.
    """

    def __init__(self, issues: GitHubIssues | None, config: GateConfig) -> None:
        """Bind the issue source; `claim` is False for a `--smoke` run, which files nothing."""
        self.issues = issues
        self.out_dir = config.out_dir
        self.forced = config.forced
        self.claim = config.claim
        self.live_cost_s = config.live_cost_s
        self.clock = config.clock
        self.started = config.clock()
        self.cleared: set[str] = set()
        self.claims: dict[str, str] = {}
        self.slot_used = False
        self.known: set[str] = set()

    def start(self) -> None:
        """Start the run clock."""
        self.started = self.clock()

    def _out_of_time(self) -> bool:
        spent = self.clock() - self.started
        return not self.forced and self.claim and spent + self.live_cost_s > JOB_BUDGET_S

    def _exists(self, model: str) -> bool:
        if self.issues is None:
            return False
        if self.forced:
            return model in self.known
        return model in self.issues.handled_models()

    def _admit(self, model: str, *, exists: bool) -> None:
        if self.issues is not None and not exists and self.claim:
            started = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
            self.claims[model] = self.issues.claim(model, self.out_dir, started)
        self.cleared.add(model)
        self.slot_used = self.slot_used or not self.forced

    def __call__(self, model: str) -> str | None:
        """Say whether `model` may run live now, and claim it when it may.

        Returns:
            None to go ahead, or the reason to defer when another run has
            filed a watch issue for the model.
        """
        deferral: str | None = None
        if model not in self.cleared:
            exists = self._exists(model)
            if exists and not self.forced:
                deferral = str(RACED_REASON)
            elif self._out_of_time():
                deferral = str(TIME_REASON)
            else:
                self._admit(model, exists=exists)
        return deferral
