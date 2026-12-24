"""Tests for model_watch.py registry writes: a denied directory exits two, cleanup keeps it."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from tests.eval.model_watch_helpers import (
    catalog,
    mw,
    registry_dict,
    write_registry,
)
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    import pytest

HUGE = "9" * 400
ONE = catalog(**{"claude-opus-5-6": "2026-12-21"})


def test_a_write_denied_registry_dir_exits_two_without_a_traceback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    reg = write_registry(tmp_path, registry_dict())

    def denied(**_kwargs: Path | str) -> tuple[int, str]:
        msg = "read-only directory"
        raise PermissionError(msg)

    monkeypatch.setattr(mw.tempfile, "mkstemp", denied)
    expect_equal(mw.main(["--registry", str(reg), "auto-runs", "off", "alpha"]), 2)
    err = capsys.readouterr().err
    expect("cannot write registry" in err and "read-only directory" in err, err)
    expect("Traceback" not in err, "no traceback")


def test_a_failed_cleanup_keeps_the_original_write_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    reg = write_registry(tmp_path, registry_dict())

    def full(_src: Path, _dst: Path) -> None:
        msg = "disk full"
        raise OSError(msg)

    def stuck(_self: Path, *, missing_ok: bool = False) -> None:
        msg = f"unlink denied {missing_ok}"
        raise OSError(msg)

    monkeypatch.setattr(mw.os, "replace", full)
    monkeypatch.setattr(Path, "unlink", stuck)
    expect_equal(mw.main(["--registry", str(reg), "auto-runs", "off", "alpha"]), 2)
    err = capsys.readouterr().err
    expect("disk full" in err and "unlink denied" not in err, err)
    monkeypatch.undo()
    for leftover in tmp_path.glob("*.tmp"):
        leftover.unlink()
