"""A small project with one gate, its test, and a grader that uses this Python."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from scripts.grading import __main__ as cli
from scripts.grading import files, run, tree
from tests.recheck.small_repo import Repo

GATE = "def should_run(changed):\n    return bool(changed)\n"
GATE_TEST = """\
import pytest

from app.gate import should_run


def test_a_change_runs():
    assert should_run(["a"]) is True


def test_no_change_does_not_run():
    assert should_run([]) is False


@pytest.mark.parametrize("name", ["a", "b"])
def test_each_name_runs(name):
    assert should_run([name])
"""
NEVER = "def should_run(changed):\n    return False\n"
GATE_FILE, TEST_FILE = "app/gate.py", "tests/test_gate.py"
PROJECT = """\
[project]
name = "small"

[tool.pytest.ini_options]
addopts = "--import-mode=importlib"
"""


def graded(repo: Repo, *, pull_request: int | None = None) -> cli.Record:
    return cli.grade_pair(repo.path, tree.merge_of(repo.path, "main", "HEAD"), pull_request)


def symlink_or_skip(link: Path, target: str) -> None:
    """Make a link, or skip the test where the platform denies links."""
    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"no symlinks here: {exc}")


def plan_of(repo: Repo) -> files.Plan:
    """
    Returns:
        The plan for the changes between main and the checked out commit.
    """
    pair = tree.merge_of(repo.path, "main", "HEAD")
    return files.make_plan(repo.path, pair, files.changes(repo.path, pair))


def on_main(repo: Repo, contents: dict[str, str]) -> None:
    """Add a commit to ``main``, and start ``work`` again from there."""
    repo.git("checkout", "-q", "main")
    repo.commit(contents)
    repo.git("checkout", "-q", "-B", "work")


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Repo:
    """The checkout is on the branch ``work``, at the tip of ``main``.

    Returns:
        The small project.
    """
    small = Repo(tmp_path / "small")
    small.commit(
        {
            "app/__init__.py": "",
            "app/gate.py": GATE,
            "tests/test_gate.py": GATE_TEST,
            "pyproject.toml": PROJECT,
        }
    )
    small.git("checkout", "-q", "-b", "work")
    monkeypatch.setenv("RUNNER_TEMP", str(tmp_path / "runner"))
    monkeypatch.setattr(run, "set_up", lambda _tree: Path(sys.executable))
    monkeypatch.setattr(run, "WORKERS", "0")
    monkeypatch.chdir(small.path)
    return small
