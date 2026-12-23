"""``PRE_PR_POOL_DEBUG=1`` prints the pool's debug records; without it they stay silent.

Where ``pre_pr_pool``, ``pre_pr_pooled_gate``, ``pre_pr_pool_worker`` or
``pre_pr_jobs`` catches an error and prints a note for it, it also logs a
debug record with the traceback (``pre_pr_pool_debug``). Before the switch
existed nothing printed those records.

Coverage:

- positive: with the variable set to 1, the caller prints the record and its
  traceback next to the note; a worker's start adds the handler too. A base
  ref that fails before the workers start prints its traceback.
- negative: with the variable unset, and with a value other than 1, the note
  is all that the run prints.
- edge: a second call adds no second handler; the pool modules log to the one
  logger that the switch covers; each handler that prints a note logs a record;
  a standard error that refuses a record does not raise in the caller.
"""

from __future__ import annotations

import argparse
import ast
import inspect
import logging
import sys
from typing import TYPE_CHECKING
from unittest.mock import Mock

import pytest

from scripts.validation import (
    pre_pr_pool,
    pre_pr_pool_debug,
    pre_pr_pool_stop,
    pre_pr_pool_worker,
    pre_pr_pooled_gate,
)
from tests.lib.expectations import expect, expect_equal
from tests.validation import pre_pr_pool_gates as gates
from tests.validation.pre_pr_jobs_drive import pre_pr_jobs
from tests.validation.pre_pr_pool_helpers import POOL_STARTS

if TYPE_CHECKING:
    from collections.abc import Generator
    from pathlib import Path

_ARGS = argparse.Namespace(quick=False)
_WORKERS = pytest.mark.skipif(not POOL_STARTS, reason="the pool starts no worker here")
_NOTE = "NOTE: --jobs: the state for the workers was not computed (RuntimeError: no base ref)"
_MODULES = (pre_pr_pool, pre_pr_pool_worker, pre_pr_pooled_gate, pre_pr_jobs)


@pytest.fixture(autouse=True)
def quiet_logger() -> Generator[None, None, None]:
    """Give each test the logger as a fresh process has it, and put it back."""
    log = pre_pr_pool_debug.logger
    handlers, level = list(log.handlers), log.level
    log.handlers.clear()
    log.setLevel(logging.NOTSET)
    yield
    log.handlers[:] = handlers
    log.setLevel(level)


def _open_a_pool_whose_state_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fails() -> pre_pr_pool.WorkerState:
        message = "no base ref"
        raise RuntimeError(message)

    monkeypatch.setattr(pre_pr_pool, "ProcessPoolExecutor", Mock())
    with pre_pr_pool.open_gate_pool(gates.REGISTRY, tmp_path, _ARGS, 2, fails) as opened:
        expect(opened is not None, "Expected a pool")


@_WORKERS
def test_the_caller_prints_the_record_and_its_traceback_when_the_variable_is_1(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv(pre_pr_pool_debug.DEBUG_ENV, "1")

    _open_a_pool_whose_state_fails(tmp_path, monkeypatch)

    errors = capsys.readouterr().err
    expect(_NOTE in errors, f"No note in {errors!r}")
    record = "DEBUG pre_pr_pool: Could not prepare gate worker state\nTraceback (most recent call"
    expect(record in errors, f"No debug record with a traceback in {errors!r}")
    expect("RuntimeError: no base ref\n" in errors, f"No error line in {errors!r}")


@_WORKERS
@pytest.mark.parametrize("value", [None, "0", "true"])
def test_the_note_is_all_that_prints_without_the_switch(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    value: str | None,
) -> None:
    monkeypatch.delenv(pre_pr_pool_debug.DEBUG_ENV, raising=False)
    if value is not None:
        monkeypatch.setenv(pre_pr_pool_debug.DEBUG_ENV, value)

    _open_a_pool_whose_state_fails(tmp_path, monkeypatch)

    errors = capsys.readouterr().err
    expect(_NOTE in errors, f"No note in {errors!r}")
    expect("DEBUG" not in errors, f"A debug record printed in {errors!r}")
    expect("Traceback" not in errors, f"A traceback printed in {errors!r}")
    expect_equal(pre_pr_pool_debug.logger.handlers, [])


@_WORKERS
def test_a_platform_that_refuses_a_pool_prints_its_traceback_with_the_switch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv(pre_pr_pool_debug.DEBUG_ENV, "1")
    refuses = Mock(side_effect=NotImplementedError("too few semaphores"))
    monkeypatch.setattr(pre_pr_pool, "ProcessPoolExecutor", refuses)

    with pre_pr_pool.open_gate_pool(gates.REGISTRY, tmp_path, _ARGS, 2) as opened:
        expect(opened is None, "Expected a serial run")

    errors = capsys.readouterr().err
    expect("NOTE: --jobs: no worker pool on this platform" in errors, f"No note in {errors!r}")
    record = "DEBUG pre_pr_pool: No worker pool on this platform\nTraceback (most recent call"
    expect(record in errors, f"No debug record with a traceback in {errors!r}")


@pytest.mark.parametrize(
    ("error", "record"),
    [
        (RuntimeError("no remote"), "The base ref was not resolved before the workers started"),
        (
            pre_pr_jobs.checks_ci_parity.BaseRefUnavailable("no base"),
            "The first base refresh failed",
        ),
    ],
)
def test_a_base_ref_that_fails_before_the_workers_prints_its_traceback_with_the_switch(
    error: Exception,
    record: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv(pre_pr_pool_debug.DEBUG_ENV, "1")
    pre_pr_pool_debug.show_debug_records()
    resolver = Mock(side_effect=error)
    monkeypatch.setattr(pre_pr_jobs.checks_common, "resolve_branch_base_ref", resolver)

    pre_pr_jobs.base_ref_worker_state(tmp_path)

    errors = capsys.readouterr().err
    expected = f"DEBUG pre_pr_jobs: {record}\nTraceback (most recent call"
    expect(expected in errors, f"No debug record with a traceback in {errors!r}")


@pytest.mark.parametrize("refusal", [OSError("no space"), ValueError("closed file")])
def test_a_standard_error_that_refuses_a_record_does_not_raise_in_the_caller(
    refusal: Exception, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(pre_pr_pool_debug.DEBUG_ENV, "1")
    pre_pr_pool_debug.show_debug_records()
    refuses = Mock()
    refuses.write.side_effect = refusal
    monkeypatch.setattr(sys, "stderr", refuses)

    pre_pr_pool_debug.logger.debug("a record")

    expect(refuses.write.called, "The handler did not write the record")


def test_a_worker_start_adds_the_handler_once(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(pre_pr_pool_debug.DEBUG_ENV, "1")
    # ``start_worker`` sets this variable; the fixture puts the old value back.
    monkeypatch.setenv("SKIP_AUTOFIX", "1")

    pre_pr_pool_stop.start_worker(None, ())
    pre_pr_pool_stop.start_worker(None, ())

    expect_equal(len(pre_pr_pool_debug.logger.handlers), 1)
    expect_equal(pre_pr_pool_debug.logger.level, logging.DEBUG)


def test_the_pool_modules_log_to_the_logger_that_the_switch_covers() -> None:
    for module in _MODULES:
        expect(
            module.logger is pre_pr_pool_debug.logger,
            f"{module.__name__} logs to a logger that the switch does not cover",
        )


def test_each_handler_that_prints_a_note_logs_a_debug_record() -> None:
    for module in _MODULES:
        tree = ast.parse(inspect.getsource(module))
        for handler in (node for node in ast.walk(tree) if isinstance(node, ast.ExceptHandler)):
            calls = {
                ast.unparse(node.func) for node in ast.walk(handler) if isinstance(node, ast.Call)
            }
            expect(
                "note" not in calls or "logger.debug" in calls,
                f"{module.__name__}:{handler.lineno} prints a note and logs no debug record",
            )
