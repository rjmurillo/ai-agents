#!/usr/bin/env python3
"""The live gate for `model_watch.py` (issue #8325): the last check before a model spends money.

Exit codes (AGENTS.md): this module has no entry point; `model_watch.py` owns them.
"""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING, NamedTuple

from model_watch_corpus import (
    CREDENTIAL_REASON,
    JOB_BUDGET_S,
    JOB_RESERVE_S,
    RACED_REASON,
    TIME_REASON,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from model_watch_issues import GitHubIssues


class GateConfig(NamedTuple):
    """What the live gate needs besides the issue source.

    `live_cost_s` is the budget of one live model and `clock` a monotonic
    clock in seconds, so a test can fake the passing of time.
    `missing_credential` is True when the run uses the default Anthropic
    transport and `ANTHROPIC_API_KEY` is empty.
    """

    out_dir: Path
    forced: bool
    claim: bool
    live_cost_s: int
    clock: Callable[[], float]
    missing_credential: bool = False


class LiveGate:
    """Gate a model's first live run: check the clock, read the issue list, claim, take the slot.

    A forced re-run does not read again: it trusts `known`, the list `check` read first.
    A non-forced, non-smoke model is deferred when the run clock plus one live
    budget exceeds `JOB_BUDGET_S` minus `JOB_RESERVE_S`, so the worst-case sum
    of timeouts plus the reserve stays under the job timeout. The clock starts
    when `check` calls `start()`, not at job start, which is what the reserve
    covers. A model with no API key for the default transport is deferred the
    same way. A deferred model is not filed. `live_cost_s` counts the first
    corpus's fetch and dry run again although they are already on the clock;
    that is deliberate extra slack.

    The gate is asked only after a corpus passed its free steps, so a model
    that fails them spends nothing and does not take the live slot. A
    forced re-run never defers and never takes the slot.
    """

    def __init__(self, issues: GitHubIssues | None, config: GateConfig) -> None:
        """Bind the issue source; `claim` is False for a `--smoke` run, which files nothing."""
        self._issues = issues
        self._config = config
        self._started = 0.0
        self._cleared: set[str] = set()
        self._claims: dict[str, str] = {}
        self._slot_used = False
        self._known: set[str] = set()

    def start(self) -> None:
        """Start the run clock."""
        self._started = self._config.clock()

    def set_known(self, handled: set[str]) -> None:
        """Record the models that had a watch issue when the pass began."""
        self._known = handled

    def slot_taken(self) -> bool:
        """Say whether a model has taken the single live slot.

        Returns:
            True once a non-forced model passed the gate.
        """
        return self._slot_used

    def claim_url(self, model: str) -> str | None:
        """Look up the open claim for `model`.

        Returns:
            The claim issue URL, or None when `model` has no open claim.
        """
        return self._claims.get(model)

    def release_claim(self, model: str) -> None:
        """Forget the claim for `model` once its final report or stop notice is written."""
        self._claims.pop(model, None)

    def open_claims(self) -> dict[str, str]:
        """List the claims that have no final edit.

        Returns:
            A copy that maps each model id to its claim issue URL.
        """
        return dict(self._claims)

    def clear_claims(self) -> None:
        """Forget every claim."""
        self._claims.clear()

    def _out_of_time(self) -> bool:
        config = self._config
        spent = config.clock() - self._started
        limit = JOB_BUDGET_S - JOB_RESERVE_S
        return not config.forced and config.claim and spent + config.live_cost_s > limit

    def _unauthorized(self) -> bool:
        config = self._config
        return not config.forced and config.claim and config.missing_credential

    def _exists(self, model: str) -> bool:
        if self._issues is None:
            return False
        if self._config.forced:
            return model in self._known
        return model in self._issues.handled_models()

    def _admit(self, model: str, *, exists: bool) -> None:
        if self._issues is not None and not exists and self._config.claim:
            started = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
            self._claims[model] = self._issues.claim(model, self._config.out_dir, started)
        self._cleared.add(model)
        self._slot_used = self._slot_used or not self._config.forced

    def __call__(self, model: str) -> str | None:
        """Say whether `model` may run live now, and claim it when it may.

        Returns:
            None to go ahead, or the reason to defer: `RACED_REASON` when
            another run has filed a watch issue for the model, `TIME_REASON`
            when the run clock leaves too little time for a live run,
            `CREDENTIAL_REASON` when the live run has no API key.
        """
        deferral: str | None = None
        if model not in self._cleared:
            exists = self._exists(model)
            if exists and not self._config.forced:
                deferral = RACED_REASON
            elif self._out_of_time():
                deferral = TIME_REASON
            elif self._unauthorized():
                deferral = CREDENTIAL_REASON
            else:
                self._admit(model, exists=exists)
        return deferral
