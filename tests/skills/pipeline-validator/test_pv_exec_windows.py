#!/usr/bin/env python3
"""Tests for the program lookup on Windows. They run on every platform.

The marker also puts them in the Windows CI job, the only place where the lookup
meets a real ``PATHEXT`` and a real process.
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

import pv_exec as ex
import pytest

from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = pytest.mark.windows_path


def test_a_program_on_the_path_runs(tmp_path: Path) -> None:
    done = ex.run(["git", "--version"], tmp_path)
    expect_equal((done.code, done.stderr), (0, ""))
    expect(done.stdout.startswith("git version "), done.stdout)


def _windows(monkeypatch: pytest.MonkeyPatch, *entries: Path | str) -> None:
    monkeypatch.setenv("PATHEXT", ".EXE;.CMD;.BAT")
    monkeypatch.setenv("PATH", os.pathsep.join(str(entry) for entry in entries))


@pytest.mark.parametrize(
    ("batch", "python"),
    [("wbin/az.CMD", "python.exe"), ("Scripts/az.BAT", "Scripts/python.exe")],
    ids=["installer", "virtual-environment"],
)
def test_windows_runs_the_python_that_ships_with_az(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, batch: str, python: str
) -> None:
    (tmp_path / batch).parent.mkdir()
    (tmp_path / batch).touch()
    (tmp_path / python).touch()
    (tmp_path / "pyvenv.cfg").touch()
    _windows(monkeypatch, (tmp_path / batch).parent)
    # cmd.exe would expand or cut this value; Python gets it as it is.
    value = '--description=100% "done" a&b\nline'
    expect_equal(
        ex.windows_command(["az", value]),
        [str(tmp_path / python), "-X", "utf8", "-IBm", "azure.cli", value],
    )


@pytest.mark.parametrize("name", ["az", "git"])
def test_windows_never_runs_a_batch_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    # A Python that only happens to be in the same folder is not the one of az.
    (tmp_path / f"{name}.CMD").touch()
    (tmp_path / "python.exe").touch()
    _windows(monkeypatch, tmp_path)
    monkeypatch.setattr(ex, "on_windows", lambda: True)
    done = ex.run([name, "x"], tmp_path)
    expect_equal(done.code, ex.MISSING_CODE)
    expect("no Python beside it" in done.stderr, done.stderr)


def test_windows_lookup_ignores_the_current_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "git.EXE").touch()
    monkeypatch.chdir(tmp_path)
    _windows(monkeypatch, ".", "")
    with pytest.raises(FileNotFoundError):
        ex.windows_command(["git", "status"])
    _windows(monkeypatch, tmp_path)
    expect_equal(ex.windows_command(["git", "status"]), [str(tmp_path / "git.EXE"), "status"])
