"""Tests for a failed write of `record.json` after the model ran."""

from __future__ import annotations

import json
from contextlib import ExitStack
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_attempts, wv_budget, wv_forge_server, wv_run, wv_run_exec
from evals.workflow_value.forge import proc
from evals.workflow_value.forge.atomic import atomic_write
from evals.workflow_value.forge.proc import CommandResult
from evals.workflow_value.wv_run_exec import LAUNCH_PENDING, Execution
from evals.workflow_value.wv_types import HarnessError
from tests.evals.test_workflow_value_attempt_stage import SLOT, _attempt, state
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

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
    verify_equal(record["facts"]["model_events"], 1)
    saved = json.loads((state["out"] / f"{SLOT.name()}-a1" / "record.json").read_text("utf-8"))
    verify_equal(saved, record)


def _timed_out_execute(monkeypatch: pytest.MonkeyPatch) -> None:
    def execute(*args: Json) -> Execution:
        (args[3] / LAUNCH_PENDING).touch()
        (args[3] / "stream.jsonl").write_text("", encoding="utf-8")
        return Execution(None, timed_out=True, seconds=1800.0)

    monkeypatch.setattr("evals.workflow_value.wv_run.execute", execute)


def test_a_raise_after_a_timeout_keeps_the_timing_in_the_failure_record(
    state: Json, monkeypatch: pytest.MonkeyPatch
) -> None:
    _timed_out_execute(monkeypatch)
    state["read"] = ValueError("bad stream line")
    record = _attempt(state)
    verify(record["void"].startswith("observer fault: the harness raised after the run"))
    verify_equal(record["timed_out"], expected=True)
    verify_equal(record["elapsed_s"], 1800.0)
    verify_equal(record["exit_code"], None)
    verify("started_utc" in record and "sandbox" in record, str(sorted(record)))
    saved = json.loads((state["out"] / f"{SLOT.name()}-a1" / "record.json").read_text("utf-8"))
    verify_equal(saved, record)


def test_a_raise_after_a_clean_run_keeps_its_exit_code_and_duration(
    state: Json,
) -> None:
    state["observe"] = ValueError("bad observation")
    record = _attempt(state)
    verify_equal((record["timed_out"], record["elapsed_s"], record["exit_code"]), (False, 1.5, 0))


def test_a_setup_failure_has_no_timing_fields(state: Json, monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_a: Json) -> Json:
        msg = "no sandbox"
        raise OSError(msg)

    monkeypatch.setattr(wv_run, "jailed_launch", refuse)
    record = _attempt(state)
    verify(record["void"].startswith("setup failed: OSError"))
    verify("timed_out" not in record and "elapsed_s" not in record, str(sorted(record)))


def test_a_failed_write_of_the_failure_record_is_a_post_run_fault_not_a_setup_failure(
    state: Json, monkeypatch: pytest.MonkeyPatch
) -> None:
    def always_fail(_path: Path, _text: str) -> None:
        msg = "disk full"
        raise OSError(msg)

    monkeypatch.setattr("evals.workflow_value.wv_run.atomic_write", always_fail)
    monkeypatch.setattr("evals.workflow_value.wv_attempts.atomic_write", always_fail)
    _timed_out_execute(monkeypatch)
    record = _attempt(state)
    verify(record["void"].startswith("observer fault: the harness raised after the run: OSError"))
    verify_equal(wv_budget.is_infra(record["void"]), expected=False)
    verify_equal((record["timed_out"], record["elapsed_s"]), (True, 1800.0))
    verify(not (state["out"] / f"{SLOT.name()}-a1" / "record.json").exists())
    with pytest.raises(HarnessError, match=r"launch has no record\.json"):
        wv_run.attempts_of(SLOT, state["out"])


def test_a_failed_write_of_a_setup_failure_record_is_charged_to_no_infra_budget(
    state: Json, monkeypatch: pytest.MonkeyPatch
) -> None:
    def always_fail(_path: Path, _text: str) -> None:
        msg = "disk full"
        raise OSError(msg)

    def refuse(*_a: Json) -> Json:
        msg = "no sandbox"
        raise OSError(msg)

    monkeypatch.setattr("evals.workflow_value.wv_attempts.atomic_write", always_fail)
    monkeypatch.setattr(wv_run, "jailed_launch", refuse)
    record = _attempt(state)
    verify(record["void"].startswith("observer fault: the harness raised after the run"))
    verify_equal(wv_budget.is_infra(record["void"]), expected=False)


@pytest.mark.parametrize("failure", ["capture", "teardown"])
def test_failure_after_completion_preserves_the_process_state(
    state: Json, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    folder = state["out"] / f"{SLOT.name()}-a1"

    def completed(*_args: Json, **_kwargs: Json) -> CommandResult:
        if failure == "capture":
            (folder / "stderr.txt").mkdir()
        return CommandResult(["x"], 7, "", "")

    def fail_cleanup() -> None:
        msg = "forge cleanup failed"
        raise OSError(msg)

    def teardown(_forge: Json) -> ExitStack:
        cleanup = ExitStack()
        cleanup.callback(fail_cleanup)
        return cleanup

    def execute(*args: Json) -> Execution:
        with monkeypatch.context() as patch:
            patch.setattr(proc, "run", completed)
            if failure == "teardown":
                patch.setattr(wv_forge_server, "serve", teardown)
            return wv_run_exec.execute(*args)

    monkeypatch.setattr(wv_run, "execute", execute)
    record = _attempt(state)
    verify(record["void"].startswith(wv_attempts.RAISED_AFTER_RUN))
    verify_equal(wv_budget.is_infra(record["void"]), expected=False)
    verify_equal((record["exit_code"], record["timed_out"]), (7, False))
    verify_equal(record["facts"]["model_events"], 1)
    saved = json.loads((folder / "record.json").read_text("utf-8"))
    verify_equal(saved, record)


def test_an_existing_attempt_can_never_be_replaced(state: Json) -> None:
    original = _attempt(state)
    with pytest.raises(FileExistsError):
        _attempt(state)
    saved = json.loads((state["out"] / f"{SLOT.name()}-a1" / "record.json").read_text("utf-8"))
    verify_equal(saved, original)
