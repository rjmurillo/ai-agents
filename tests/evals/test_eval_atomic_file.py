"""Whole-file writes for the eval journal, and the wait for Windows readers."""

from __future__ import annotations

import os

import pytest

from scripts.eval import actionability_io
from tests.evals.run_watch_harness import cli_mod, record
from tests.lib.expectations import expect_equal


class _WindowsError(PermissionError):
    """A refusal with the given Windows code, on any system."""

    def __init__(self, winerror: int) -> None:
        super().__init__(13, "in use")
        self.winerror = winerror


@pytest.fixture
def busy_file(monkeypatch):
    """Refuse the first three replaces, as Windows does while a reader has the file.

    Returns:
        The refusals that are still to come.
    """
    failures = [_WindowsError(5), _WindowsError(32), _WindowsError(33)]
    real_replace = os.replace

    def busy_then_free(source, destination):
        if failures:
            raise failures.pop()
        real_replace(source, destination)

    monkeypatch.setattr("os.replace", busy_then_free)
    monkeypatch.setattr("time.sleep", lambda _seconds: None)
    return failures


def test_write_waits_for_a_windows_reader(tmp_path, busy_file):
    target = tmp_path / "runs.jsonl"

    actionability_io.atomic_write_text(target, "record\n")

    expect_equal(target.read_text(encoding="utf-8"), "record\n")
    expect_equal(busy_file, [])


def test_journal_record_waits_for_a_windows_reader(tmp_path, busy_file):
    persistence = cli_mod.RunPersistence(tmp_path / "run")

    persistence.write_record(record())

    expect_equal(len(list(persistence.iter_records())), 1)
    expect_equal(busy_file, [])


@pytest.mark.parametrize(
    ("error", "attempts"),
    [
        (_WindowsError(32), 20),
        # Windows, but not a file that is in use.
        (_WindowsError(1314), 1),
        pytest.param(
            PermissionError(13, "denied"),
            1,
            marks=pytest.mark.skipif(os.name == "nt", reason="Windows sets winerror to None"),
        ),
        (OSError(28, "No space left on device"), 1),
    ],
)
def test_failed_write_keeps_the_old_file(tmp_path, monkeypatch, error, attempts):
    target = tmp_path / "runs.jsonl"
    target.write_text("old\n", encoding="utf-8")
    calls: list[int] = []

    def always_fails(_source, _destination):
        calls.append(1)
        raise error

    waits: list[float] = []
    monkeypatch.setattr("os.replace", always_fails)
    monkeypatch.setattr("time.sleep", waits.append)

    with pytest.raises(type(error)):
        actionability_io.atomic_write_text(target, "new\n")

    expect_equal(len(calls), attempts)
    expect_equal(waits, [0.05] * (attempts - 1))
    expect_equal([path.name for path in tmp_path.iterdir()], ["runs.jsonl"])
    expect_equal(target.read_text(encoding="utf-8"), "old\n")


@pytest.mark.windows_path
def test_write_survives_a_reader_that_holds_the_file(tmp_path, monkeypatch):
    target = tmp_path / "runs.jsonl"
    target.write_text("old\n", encoding="utf-8")

    with target.open(encoding="utf-8") as reader:
        # On Windows the open reader blocks the replace until this closes it.
        monkeypatch.setattr("time.sleep", lambda _seconds: reader.close())
        actionability_io.atomic_write_text(target, "new\n")

    expect_equal(target.read_text(encoding="utf-8"), "new\n")


@pytest.mark.windows_path
def test_journal_reader_does_not_block_the_next_record(tmp_path):
    persistence = cli_mod.RunPersistence(tmp_path / "run")
    persistence.write_record(record())
    records = iter(persistence.iter_records())
    next(records)

    # On Windows this fails when the reader still has the file open.
    persistence.write_record(record(variant="baseline"))

    expect_equal(len(list(persistence.iter_records())), 2)
