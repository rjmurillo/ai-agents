"""Tests for git_process.run_git: its limits and the text it passes (issue #7897)."""

from __future__ import annotations

import sys
import time
from unittest.mock import patch

import pytest

from tests.lib.expectations import expect, expect_equal
from tests.skills.claude_skills_import import import_cached_module

git_process = import_cached_module(".claude/skills/github/scripts/pr/git_process.py", "git_process")

_NAP_SECONDS = 5
_NAP = ("-c", f"alias.nap=!sleep {_NAP_SECONDS}", "nap")


# A hung child of git must not hold the caller either.
@pytest.mark.skipif(sys.platform == "win32", reason="needs sleep")
def test_a_git_that_hangs_is_stopped() -> None:
    started = time.monotonic()
    returncode, stdout, reason = git_process.run_git(".", *_NAP, timeout=0.2)
    expect_equal((returncode, stdout), (-1, ""))
    expect("timed out" in reason, reason)
    expect(time.monotonic() - started < _NAP_SECONDS, "the call waited for the child")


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
