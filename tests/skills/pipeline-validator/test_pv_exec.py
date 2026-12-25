#!/usr/bin/env python3
"""Tests for the pipeline-validator child-process runner."""

from __future__ import annotations

import os
import signal
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING

import pv_exec as ex

from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    import pytest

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


def test_a_stopped_child_keeps_what_it_printed(tmp_path: Path) -> None:
    code = "import os, time; os.write(1, b'step 1'); os.write(2, b'hook hangs'); time.sleep(60)"
    done = ex.run([sys.executable, "-c", code], tmp_path, timeout=2)
    expect_equal((done.code, done.stdout), (ex.TIMEOUT_CODE, "step 1"))
    first, _, rest = done.stderr.partition("\n")
    expect("timed out" in first, first)
    expect_equal(rest, "hook hangs")


def test_git_messages_are_never_translated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LANGUAGE", "de")
    done = ex.run([sys.executable, "-c", "import os; print(os.environ['LANGUAGE'])"], tmp_path)
    expect_equal(done.stdout, "C\n")
