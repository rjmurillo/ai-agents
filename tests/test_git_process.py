"""Tests for git_process.run_git: its limits and the text it passes (issue #7897)."""

from __future__ import annotations

import inspect
import os
import sys
import tempfile
import time
from typing import TYPE_CHECKING
from unittest.mock import patch

import pytest

from tests.lib.expectations import expect, expect_equal
from tests.skills.claude_skills_import import import_cached_module

if TYPE_CHECKING:
    from pathlib import Path

git_process = import_cached_module(".claude/skills/github/scripts/pr/git_process.py", "git_process")

_NAP_SECONDS = 5
_NEEDS_SHELL = pytest.mark.skipif(sys.platform == "win32", reason="needs a POSIX shell")
_NAP = ("-c", f"alias.nap=!sleep {_NAP_SECONDS}", "nap")


# A hung child of git must not hold the caller either.
@_NEEDS_SHELL
def test_a_git_that_hangs_is_stopped() -> None:
    started = time.monotonic()
    returncode, stdout, reason = git_process.run_git(".", *_NAP, timeout=0.2)
    expect_equal((returncode, stdout), (-1, ""))
    expect("timed out" in reason, reason)
    expect(time.monotonic() - started < _NAP_SECONDS, "the call waited for the child")


@_NEEDS_SHELL
def test_a_git_that_closes_its_output_and_hangs_is_stopped(tmp_path: Path) -> None:
    stand_in = tmp_path / "git"
    stand_in.write_text(f"#!/bin/sh\nexec >&- 2>&-\nexec sleep {_NAP_SECONDS}\n", encoding="utf-8")
    stand_in.chmod(0o755)
    env = {**os.environ, "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}"}
    started = time.monotonic()
    returncode, _, reason = git_process.run_git(".", "status", timeout=0.2, env=env)
    expect_equal((returncode, reason), (-1, "git status timed out after 0s"))
    expect(time.monotonic() - started < _NAP_SECONDS, "the call waited for the process")


def test_a_git_that_prints_too_much_is_stopped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(git_process, "_MAX_OUTPUT_BYTES", 10)
    returncode, stdout, reason = git_process.run_git(".", "rev-parse", "HEAD")
    expect_equal((returncode, stdout), (-1, ""))
    expect_equal(reason, "git rev-parse printed more than 10 bytes")


# The locale's encoding can lack a character of a file name, or give it other bytes.
@pytest.mark.skipif(sys.platform == "win32", reason="Windows passes text to a process")
def test_a_file_name_reaches_git_as_utf_8() -> None:
    with patch("subprocess.Popen", side_effect=OSError) as start:
        git_process.run_git(".", "ls-tree", "HEAD", "r\u00e9sum\u00e9", "raw\udcff")
    expect_equal(start.call_args.args[0][-2:], [b"r\xc3\xa9sum\xc3\xa9", b"raw\xff"])


def test_an_argument_that_cannot_be_passed_is_an_error() -> None:
    returncode, _, reason = git_process.run_git(".", "ls-tree", "a\0b")
    expect_equal(returncode, -1)
    expect(reason.startswith("git could not run"), reason)


# A hostile .gitattributes makes git print one warning for each line.
@_NEEDS_SHELL
def test_a_git_that_floods_stderr_is_stopped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(git_process, "_MAX_OUTPUT_BYTES", 1000)
    flood = ("-c", "alias.flood=!yes warning >&2", "flood")
    returncode, stdout, reason = git_process.run_git(".", *flood)
    expect_equal((returncode, stdout), (-1, ""))
    expect("printed more than 1000 bytes" in reason, reason)


@_NEEDS_SHELL
def test_both_streams_are_read_in_full() -> None:
    both = ("-c", "alias.both=!seq 1 50000 >&2; seq 1 50000; exit 3", "both")
    returncode, stdout, stderr = git_process.run_git(".", *both)
    expect_equal(returncode, 3)
    expect_equal(stdout, "".join(f"{number}\n" for number in range(1, 50001)))
    expect_equal(stderr, stdout)


# A read-only sandbox has no place for a temporary file.
def test_git_runs_without_a_temporary_directory(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tempfile, "tempdir", "/nonexistent")
    returncode, stdout, _ = git_process.run_git(".", "rev-parse", "HEAD")
    expect_equal((returncode, len(stdout.strip())), (0, 40))


def test_the_default_time_limit() -> None:
    limit = inspect.signature(git_process.run_git).parameters["timeout"].default
    expect_equal(limit, 30)
