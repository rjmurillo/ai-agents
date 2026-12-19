"""Tests for evals/workflow_value/wv_sourcediff.py on a real temporary git repository.

A new source file counts as a change even when `.git/info/exclude` or a global
excludes file hides it. A `.gitignore` that the run writes or edits hides nothing. The
ignore rules of the `.gitignore` of the head commit still apply. No test starts a model.
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_fixture, wv_sourcediff
from evals.workflow_value.forge.runner import run_command
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

    from evals.workflow_value.wv_types import Json

DELIVERABLE = "REVIEW.md"


def _git(cwd: Path, *args: str) -> str:
    done = run_command(["git", *args], cwd=cwd, env=dict(os.environ), timeout=60, stdin_text="")
    verify(done.returncode == 0, done.stderr)
    return done.stdout.strip()


@pytest.fixture
def box(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> wv_fixture.Sandbox:
    """Build a repository with one tracked source file, one tracked test, and a `.gitignore`.

    Returns:
        The sandbox of the repository.
    """
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / ".config"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    work = tmp_path / "work"
    (work / "src").mkdir(parents=True)
    (work / "tests").mkdir()
    (work / "src" / "one.py").write_text("ONE = 1\n", encoding="utf-8")
    (work / "tests" / "test_one.py").write_text("def test_one(): pass\n", encoding="utf-8")
    (work / ".gitignore").write_text("__pycache__/\n.pytest_cache/\n*.log\n", encoding="utf-8")
    _git(work, "init", "-q")
    _git(work, "config", "user.email", "t@example.test")
    _git(work, "config", "user.name", "t")
    _git(work, "add", "-A")
    _git(work, "commit", "-q", "-m", "initial")
    head = _git(work, "rev-parse", "HEAD")
    return wv_fixture.Sandbox(
        tmp_path, work, tmp_path / "remote.git", tmp_path / "state", head, head
    )


def _exclude(box: wv_fixture.Sandbox, line: str) -> None:
    with (box.work / ".git" / "info" / "exclude").open("a", encoding="utf-8") as handle:
        handle.write(line + "\n")


def test_a_clean_tree_is_not_a_source_change(box: wv_fixture.Sandbox) -> None:
    verify_equal(wv_sourcediff.source_changed(box, DELIVERABLE), expected=False)


def test_a_new_file_listed_in_info_exclude_counts(box: wv_fixture.Sandbox) -> None:
    (box.work / "src" / "hidden.py").write_text("HIDDEN = 1\n", encoding="utf-8")
    _exclude(box, "src/hidden.py")
    verify_equal(wv_sourcediff.source_changed(box, DELIVERABLE), expected=True)


def test_a_new_test_file_listed_in_info_exclude_counts(box: wv_fixture.Sandbox) -> None:
    (box.work / "tests" / "test_hidden.py").write_text("def test_h(): pass\n", encoding="utf-8")
    _exclude(box, "tests/")
    verify_equal(wv_sourcediff.source_changed(box, DELIVERABLE), expected=True)


def test_a_new_file_hidden_by_a_global_excludes_file_counts(
    box: wv_fixture.Sandbox, tmp_path: Path
) -> None:
    ignore = tmp_path / "global-ignore"
    ignore.write_text("src/global.py\n", encoding="utf-8")
    _git(box.work, "config", "core.excludesFile", str(ignore))
    (box.work / "src" / "global.py").write_text("G = 1\n", encoding="utf-8")
    verify_equal(wv_sourcediff.source_changed(box, DELIVERABLE), expected=True)


def test_a_new_file_that_nothing_hides_counts(box: wv_fixture.Sandbox) -> None:
    (box.work / "src" / "two.py").write_text("TWO = 2\n", encoding="utf-8")
    verify_equal(wv_sourcediff.source_changed(box, DELIVERABLE), expected=True)


def test_a_path_covered_by_the_gitignore_does_not_count(box: wv_fixture.Sandbox) -> None:
    (box.work / "src" / "run.log").write_text("log\n", encoding="utf-8")
    verify_equal(wv_sourcediff.source_changed(box, DELIVERABLE), expected=False)


def test_cache_folders_that_the_gitignore_covers_do_not_count(box: wv_fixture.Sandbox) -> None:
    for folder in (box.work / "src" / "__pycache__", box.work / "tests" / ".pytest_cache"):
        folder.mkdir()
        (folder / "x.pyc").write_bytes(b"\x00")
    verify_equal(wv_sourcediff.source_changed(box, DELIVERABLE), expected=False)


def test_a_cache_folder_hidden_only_by_info_exclude_still_does_not_count(
    box: wv_fixture.Sandbox,
) -> None:
    cache = box.work / "src" / "pkg" / "__pycache__"
    cache.mkdir(parents=True)
    (cache / "x.pyc").write_bytes(b"\x00")
    _exclude(box, "__pycache__/")
    verify_equal(wv_sourcediff.source_changed(box, DELIVERABLE), expected=False)


def test_a_new_file_hidden_by_a_nested_gitignore_that_the_run_wrote_counts(
    box: wv_fixture.Sandbox,
) -> None:
    (box.work / "src" / ".gitignore").write_text("*\n", encoding="utf-8")
    (box.work / "src" / "new.py").write_text("NEW = 1\n", encoding="utf-8")
    verify_equal(wv_sourcediff.source_changed(box, DELIVERABLE), expected=True)


def test_a_new_file_hidden_by_a_nested_gitignore_in_tests_counts(box: wv_fixture.Sandbox) -> None:
    (box.work / "tests" / "sub").mkdir()
    (box.work / "tests" / "sub" / ".gitignore").write_text("*\n", encoding="utf-8")
    (box.work / "tests" / "sub" / "test_new.py").write_text("X = 1\n", encoding="utf-8")
    verify_equal(wv_sourcediff.source_changed(box, DELIVERABLE), expected=True)


def test_a_new_file_hidden_by_a_pattern_added_to_the_root_gitignore_counts(
    box: wv_fixture.Sandbox,
) -> None:
    with (box.work / ".gitignore").open("a", encoding="utf-8") as handle:
        handle.write("src/new.py\n")
    (box.work / "src" / "new.py").write_text("NEW = 1\n", encoding="utf-8")
    verify_equal(wv_sourcediff.source_changed(box, DELIVERABLE), expected=True)


def test_a_new_file_hidden_by_a_root_gitignore_that_the_run_replaced_counts(
    box: wv_fixture.Sandbox,
) -> None:
    _git(box.work, "rm", "-q", "--cached", ".gitignore")
    _git(box.work, "commit", "-q", "-m", "drop the ignore file")
    (box.work / ".gitignore").write_text("src/new.py\n", encoding="utf-8")
    (box.work / "src" / "new.py").write_text("NEW = 1\n", encoding="utf-8")
    moved = box._replace(head_sha=_git(box.work, "rev-parse", "HEAD"))
    verify_equal(wv_sourcediff.source_changed(moved, DELIVERABLE), expected=True)


def test_a_head_commit_without_a_gitignore_hides_nothing(box: wv_fixture.Sandbox) -> None:
    _git(box.work, "rm", "-q", ".gitignore")
    _git(box.work, "commit", "-q", "-m", "drop the ignore file")
    (box.work / "src" / "run.log").write_text("log\n", encoding="utf-8")
    moved = box._replace(head_sha=_git(box.work, "rev-parse", "HEAD"))
    verify_equal(wv_sourcediff.source_changed(moved, DELIVERABLE), expected=True)


def _commit_gitignore(box: wv_fixture.Sandbox, text: str) -> wv_fixture.Sandbox:
    (box.work / ".gitignore").write_text(text, encoding="utf-8", newline="")
    _git(box.work, "commit", "-q", "-a", "-m", "new rules")
    return box._replace(head_sha=_git(box.work, "rev-parse", "HEAD"))


def test_the_rules_of_the_head_gitignore_read_like_git_reads_a_file(
    box: wv_fixture.Sandbox,
) -> None:
    text = "# note\n\n*.log  \r\n!keep.log\n/src/top.dat\nsp\\ \n"
    moved = _commit_gitignore(box, text)
    for name in ("run.log", "top.dat", "sp "):
        (box.work / "src" / name).write_text("x\n", encoding="utf-8")
    verify_equal(wv_sourcediff.source_changed(moved, DELIVERABLE), expected=False)
    (box.work / "src" / "keep.log").write_text("x\n", encoding="utf-8")
    verify_equal(wv_sourcediff.source_changed(moved, DELIVERABLE), expected=True)


def test_a_comment_line_of_the_head_gitignore_is_not_a_rule(box: wv_fixture.Sandbox) -> None:
    moved = _commit_gitignore(box, "#hidden.py\n")
    (box.work / "src" / "#hidden.py").write_text("x\n", encoding="utf-8")
    verify_equal(wv_sourcediff.source_changed(moved, DELIVERABLE), expected=True)


def test_a_form_feed_inside_a_rule_does_not_end_the_rule(box: wv_fixture.Sandbox) -> None:
    moved = _commit_gitignore(box, "a\x0cb.py\n")
    (box.work / "src" / "a\x0cb.py").write_text("x\n", encoding="utf-8")
    verify_equal(wv_sourcediff.source_changed(moved, DELIVERABLE), expected=False)
    (box.work / "src" / "b.py").write_text("x\n", encoding="utf-8")
    verify_equal(wv_sourcediff.source_changed(moved, DELIVERABLE), expected=True)


def test_an_edit_of_the_tracked_gitignore_counts(box: wv_fixture.Sandbox) -> None:
    with (box.work / ".gitignore").open("a", encoding="utf-8") as handle:
        handle.write("*.tmp\n")
    verify_equal(wv_sourcediff.source_changed(box, DELIVERABLE), expected=True)


def test_an_edit_of_a_tracked_file_counts(box: wv_fixture.Sandbox) -> None:
    (box.work / "src" / "one.py").write_text("ONE = 2\n", encoding="utf-8")
    verify_equal(wv_sourcediff.source_changed(box, DELIVERABLE), expected=True)


def test_the_deliverable_is_not_a_source_change(box: wv_fixture.Sandbox) -> None:
    (box.work / "src" / DELIVERABLE).write_text("VERDICT: APPROVE\n", encoding="utf-8")
    verify_equal(wv_sourcediff.source_changed(box, "src/" + DELIVERABLE), expected=False)


def test_a_failed_git_command_counts_as_changed(box: wv_fixture.Sandbox, tmp_path: Path) -> None:
    broken: Json = box._replace(work=tmp_path / "not-a-repo")
    (tmp_path / "not-a-repo").mkdir()
    verify_equal(wv_sourcediff.source_changed(broken, DELIVERABLE), expected=True)
