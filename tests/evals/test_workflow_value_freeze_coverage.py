"""Test that every tracked file of the harness is in the freeze manifest or named as left out.

A new module that is in none of the three places fails here, so a freeze cannot miss it.
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

from evals.workflow_value import wv_freeze
from evals.workflow_value.forge.runner import run_command
from tests.evals.workflow_value_freeze_support import PACKAGE, _repo
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

# Files that are not code or data of a run. The freeze leaves them out on purpose.
NOT_RUN_FILES = ("README.md", "AUTHORING.md", "MODULES.md", "protocol.json")


def _covered(repo: Path) -> set[str]:
    named = {f"{wv_freeze.PACKAGE}/{name}" for name in NOT_RUN_FILES}
    return set(wv_freeze.manifest(repo)) | set(wv_freeze.UNFROZEN) | named


def _uncovered(tracked: list[str], repo: Path) -> list[str]:
    return [name for name in tracked if name not in _covered(repo)]


def _tracked() -> list[str]:
    done = run_command(
        ["git", "ls-files", "--", wv_freeze.PACKAGE],
        cwd=wv_freeze.REPO,
        env=dict(os.environ),
        timeout=60,
        stdin_text="",
    )
    verify(done.returncode == 0, done.stderr)
    return done.stdout.splitlines()


def test_every_tracked_file_of_the_harness_is_frozen_or_named_as_left_out() -> None:
    tracked = _tracked()
    verify(f"{wv_freeze.PACKAGE}/wv_freeze.py" in tracked)
    verify_equal(_uncovered(tracked, wv_freeze.REPO), [])


def test_a_new_module_in_none_of_the_three_places_is_reported(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    root = PACKAGE.as_posix()
    tracked = [f"{root}/wv_score.py", f"{root}/wv_report.py", f"{root}/README.md"]
    verify_equal(_uncovered(tracked, repo), [])
    verify_equal(_uncovered([*tracked, f"{root}/notes.txt"], repo), [f"{root}/notes.txt"])
    (repo / PACKAGE / "wv_new.py").write_text("N = 1\n", encoding="utf-8")
    verify_equal(_uncovered([f"{root}/wv_new.py"], repo), [])
    verify_equal(
        _uncovered([f"{root}/wv_new.py"], _repo(tmp_path / "other")), [f"{root}/wv_new.py"]
    )
