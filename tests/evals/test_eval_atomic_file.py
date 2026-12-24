"""Whole-file writes for the eval journal, and the wait for Windows readers."""

from __future__ import annotations

import os

import pytest

from scripts.eval import actionability_io
from tests.lib.expectations import expect_equal


def _sharing_error(code: int | None) -> PermissionError:
    error = PermissionError(13, "in use")
    vars(error).update(winerror=code)
    return error


def test_write_waits_for_a_windows_reader(tmp_path, monkeypatch):
    target = tmp_path / "runs.jsonl"
    failures = [_sharing_error(5), _sharing_error(32), _sharing_error(33)]
    real_replace = os.replace

    def busy_then_free(source, destination):
        if failures:
            raise failures.pop()
        real_replace(source, destination)

    monkeypatch.setattr("os.replace", busy_then_free)
    monkeypatch.setattr("time.sleep", lambda _seconds: None)

    actionability_io.atomic_write_text(target, "record\n")

    expect_equal(target.read_text(encoding="utf-8"), "record\n")


@pytest.mark.parametrize(
    ("error", "attempts"),
    [
        (_sharing_error(32), 20),
        # Windows, but not a file that is in use.
        (_sharing_error(1314), 1),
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
