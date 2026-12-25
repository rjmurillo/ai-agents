"""Tests for the pipeline-validator child-process runner."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import _pv_exec as ex
import pytest


def test_run_reports_output_and_code(tmp_path: Path) -> None:
    done = ex.run([sys.executable, "-c", "import sys; print('o'); sys.exit(7)"], tmp_path)
    assert (done.code, done.stdout) == (7, "o\n")


def test_a_missing_program_and_a_bad_folder(tmp_path: Path) -> None:
    assert ex.run(["no-such-program-pv"], tmp_path).code == ex.MISSING_CODE
    assert ex.run([str(tmp_path)], tmp_path).code == ex.REFUSED_CODE


def test_a_timeout_kills_the_whole_group(tmp_path: Path) -> None:
    code = (
        "import subprocess, sys, time;"
        "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']);"
        "open('pid', 'w').write(str(p.pid)); time.sleep(60)"
    )
    started = time.monotonic()
    done = ex.run([sys.executable, "-c", code], tmp_path, timeout=2)
    assert done.code == ex.TIMEOUT_CODE
    assert time.monotonic() - started < 6
    pid = int((tmp_path / "pid").read_text(encoding="utf-8"))
    for _ in range(50):
        state = Path(f"/proc/{pid}/stat")
        if not state.exists() or state.read_text(encoding="utf-8").split()[2] == "Z":
            return
        time.sleep(0.05)
    pytest.fail("the grandchild still runs")


def test_a_spent_budget_starts_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ex, "_DEADLINE", time.monotonic() - 1)
    done = ex.run([sys.executable, "-c", "open('ran', 'w')"], tmp_path)
    assert done.code == ex.TIMEOUT_CODE and not (tmp_path / "ran").exists()


def test_target_changing_variables_do_not_reach_a_child(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ex.CHILD_ENV_DROP:
        monkeypatch.setenv(name, "elsewhere")
    done = ex.run([sys.executable, "-c", "import os; print(sorted(os.environ))"], tmp_path)
    assert done.code == 0 and not [name for name in ex.CHILD_ENV_DROP if name in done.stdout]


def _windows(monkeypatch: pytest.MonkeyPatch, *entries: Path | str) -> None:
    monkeypatch.setenv("PATHEXT", ".EXE;.CMD")
    monkeypatch.setenv("PATH", os.pathsep.join(str(entry) for entry in entries))


def test_windows_runs_the_python_beside_az_cmd(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "wbin").mkdir()
    (tmp_path / "wbin" / "az.CMD").touch()
    (tmp_path / "python.exe").touch()
    _windows(monkeypatch, tmp_path / "wbin")
    command = ex.windows_command(["az", "--description=100% done\nline"])
    assert command == [
        str(tmp_path / "python.exe"),
        "-IBm",
        "azure.cli",
        "--description=100% done\nline",
    ]


@pytest.mark.parametrize("arg", ["100%", "a!b", 'a"b', "a\nb", "a\\"])
def test_windows_refuses_what_cmd_would_rewrite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, arg: str
) -> None:
    (tmp_path / "az.CMD").touch()
    _windows(monkeypatch, tmp_path)
    assert ex.windows_command(["az", arg]) is None
    assert ex.windows_command(["az", "a&b"]) == f'"{tmp_path / "az.CMD"}" "a&b"'


def test_windows_lookup_ignores_the_current_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "git.EXE").touch()
    monkeypatch.chdir(tmp_path)
    _windows(monkeypatch, ".", "")
    with pytest.raises(FileNotFoundError):
        ex.windows_command(["git", "status"])
    _windows(monkeypatch, tmp_path)
    assert ex.windows_command(["git", "status"]) == [str(tmp_path / "git.EXE"), "status"]


def test_run_refuses_an_unsafe_windows_argument(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ex, "on_windows", lambda: True)
    monkeypatch.setattr(ex, "windows_command", lambda argv: None)
    assert ex.run(["az", "%"], tmp_path).code == ex.REFUSED_CODE
