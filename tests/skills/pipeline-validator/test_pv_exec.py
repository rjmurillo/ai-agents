#!/usr/bin/env python3
"""Tests for the pipeline-validator child-process runner."""

from __future__ import annotations

import os
import signal
import sys
import time
from pathlib import Path

import pv_exec as ex
import pytest

from tests.lib.expectations import expect, expect_equal

STOP_LIMIT_SECONDS = 6


def test_run_reports_output_and_code(tmp_path: Path) -> None:
    done = ex.run([sys.executable, "-c", "import sys; print('o'); sys.exit(7)"], tmp_path)
    expect_equal((done.code, done.stdout), (7, "o\n"))


def test_a_missing_program_and_a_bad_folder(tmp_path: Path) -> None:
    expect_equal(ex.run(["no-such-program-pv"], tmp_path).code, ex.MISSING_CODE)
    expect_equal(ex.run([str(tmp_path)], tmp_path).code, ex.REFUSED_CODE)


def test_a_lone_carriage_return_ends_a_line(tmp_path: Path) -> None:
    # A progress display rewrites its line; the finding behind it must keep its own line.
    code = "import os; os.write(2, b'\\rcheck 1/2\\rcheck 2/2\\rerror: a.cs\\r\\n')"
    done = ex.run([sys.executable, "-c", code], tmp_path)
    expect_equal(done.stderr, "\ncheck 1/2\ncheck 2/2\nerror: a.cs\n")


def test_a_background_process_does_not_hide_the_result(tmp_path: Path) -> None:
    code = (
        "import subprocess, sys;"
        "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(20)']);"
        "print('done', p.pid)"
    )
    started = time.monotonic()
    done = ex.run([sys.executable, "-c", code], tmp_path, timeout=10)
    word, _, pid = done.stdout.partition(" ")
    expect_equal((done.code, word), (0, "done"))
    os.kill(int(pid), signal.SIGTERM)
    expect(time.monotonic() - started < STOP_LIMIT_SECONDS, "the call waited for the background")


def _still_runs(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    state = Path(f"/proc/{pid}/stat")  # absent on macOS
    return not state.exists() or ") Z " not in state.read_text(encoding="utf-8")


def test_a_timeout_kills_the_whole_group(tmp_path: Path) -> None:
    code = (
        "import subprocess, sys, time;"
        "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']);"
        "open('pid', 'w').write(str(p.pid)); time.sleep(60)"
    )
    started = time.monotonic()
    done = ex.run([sys.executable, "-c", code], tmp_path, timeout=2)
    expect_equal(done.code, ex.TIMEOUT_CODE)
    expect(time.monotonic() - started < STOP_LIMIT_SECONDS, "the stop took too long")
    pid = int((tmp_path / "pid").read_text(encoding="utf-8"))
    limit = time.monotonic() + STOP_LIMIT_SECONDS
    while _still_runs(pid) and time.monotonic() < limit:
        time.sleep(0.05)
    expect(not _still_runs(pid), "the grandchild still runs")


def test_a_spent_budget_starts_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ex.Budget, "deadline", time.monotonic() - 1)
    done = ex.run([sys.executable, "-c", "open('ran', 'w')"], tmp_path)
    expect_equal(done.code, ex.TIMEOUT_CODE)
    expect(not (tmp_path / "ran").exists(), "the child ran")


def test_target_changing_variables_do_not_reach_a_child(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ex.CHILD_ENV_DROP:
        monkeypatch.setenv(name, "elsewhere")
    done = ex.run([sys.executable, "-c", "import os; print(sorted(os.environ))"], tmp_path)
    expect_equal(done.code, 0)
    expect_equal([name for name in ex.CHILD_ENV_DROP if name in done.stdout], [])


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
        ex.windows_command(["az", value]), [str(tmp_path / python), "-IBm", "azure.cli", value]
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
