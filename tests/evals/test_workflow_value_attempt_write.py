"""Tests for a failed write of `record.json` after the model ran."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from evals.workflow_value import wv_budget
from evals.workflow_value.forge.gh_stub_store import atomic_write
from tests.evals.test_workflow_value_attempt_stage import SLOT, _attempt, state
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

    from evals.workflow_value.wv_types import Json

_ = state


def test_a_failed_write_of_the_record_is_an_observer_fault_and_not_an_infra_attempt(
    state: Json, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = atomic_write
    calls: list[Path] = []

    def fail_once(path: Path, text: str) -> None:
        calls.append(path)
        if len(calls) == 1:
            msg = "disk full"
            raise OSError(msg)
        real(path, text)

    monkeypatch.setattr("evals.workflow_value.wv_run.atomic_write", fail_once)
    monkeypatch.setattr("evals.workflow_value.wv_attempts.atomic_write", real)
    record = _attempt(state)
    verify(record["void"].startswith("observer fault: the harness raised after the run: OSError"))
    verify_equal(wv_budget.is_infra(record["void"]), expected=False)
    saved = json.loads((state["out"] / f"{SLOT.name()}-a1" / "record.json").read_text("utf-8"))
    verify_equal(saved, record)
