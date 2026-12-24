"""The directory of a ``pre_pr.py --jobs`` pool leaves nothing behind when the pool stops.

``GatePool.close`` stops its workers through the directory's name
(``pre_pr_pool_stop.remove_directory``), and a worker can write into the tree
while the caller removes it. ``test_pre_pr_pool_broken_stop.py`` runs that
stop with a real caller and real workers.

Coverage:

- negative: the removal of the tree leaves the directory, as it does when a
  worker writes into it; the directory's name is gone all the same.
- positive: the removal leaves no tree behind, under either name.
- edge: a directory that is absent already raises nothing and logs no record.
- negative: a rename that is refused logs a debug record, and the tree is
  removed in place.
- negative: a tree that the first removal left under its new name is removed
  when the pool's directory ends, and ``open_gate_pool`` uses that directory.
- negative: a worker that ends removes the tree that the caller renamed.
- negative: a tree under the new name that another user owns stays, at the end
  of the pool's directory and at the end of a worker.
"""

from __future__ import annotations

import argparse
import logging
import os
import shutil
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from scripts.validation import pre_pr_pool, pre_pr_pool_stop
from scripts.validation.pre_pr_pool_debug import LOGGER
from tests.lib.expectations import expect, expect_equal
from tests.validation.test_pre_pr_pool_broken_stop import REGISTRY

_POSIX = pytest.mark.skipif(os.name != "posix", reason="worker startup requires POSIX")


def test_the_name_goes_when_the_removal_of_the_tree_leaves_the_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = tmp_path / "pre-pr-pool"
    directory.mkdir()
    (directory / "0.stderr").write_text("late write", encoding="utf-8")
    # A write that lands while the tree is removed leaves the directory behind.
    monkeypatch.setattr("shutil.rmtree", lambda *_args, **_kwargs: None)

    pre_pr_pool_stop.remove_directory(directory)

    expect(not directory.exists(), "A watch thread would still read the directory")


def test_the_removal_leaves_no_tree_behind(tmp_path: Path) -> None:
    directory = tmp_path / "pre-pr-pool"
    (directory / "pytest-1").mkdir(parents=True)
    (directory / "pytest-1" / "0.stderr").write_text("text", encoding="utf-8")

    pre_pr_pool_stop.remove_directory(directory)

    expect_equal(list(tmp_path.iterdir()), [])


def test_a_directory_that_is_absent_raises_nothing(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG, logger=LOGGER):
        pre_pr_pool_stop.remove_directory(tmp_path / "pre-pr-pool")

    expect_equal(list(tmp_path.iterdir()), [])
    expect_equal(caplog.records, [])


def test_a_tree_that_the_first_removal_left_is_removed_when_the_pool_ends(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    remove_tree = shutil.rmtree

    with pre_pr_pool_stop.pool_directory() as name:
        directory = Path(name)
        (directory / "pytest-1").mkdir()
        # A worker that still writes makes the first removal leave the tree.
        monkeypatch.setattr("shutil.rmtree", lambda *_args, **_kwargs: None)
        pre_pr_pool_stop.remove_directory(directory)
        left = list(tmp_path.iterdir())
        monkeypatch.setattr("shutil.rmtree", remove_tree)

    expect_equal(left, [directory.with_name(f"{directory.name}.gone")])
    expect_equal(list(tmp_path.iterdir()), [])


def _another_user_owns(monkeypatch: pytest.MonkeyPatch, renamed: Path) -> None:
    """Make ``renamed`` read as a tree that another user made first."""
    lstat = Path.lstat

    def owner(path: Path) -> object:
        found = lstat(path)
        return SimpleNamespace(st_uid=found.st_uid + 1) if path == renamed else found

    monkeypatch.setattr(Path, "lstat", owner)


def test_a_renamed_tree_that_another_user_owns_stays_when_the_pool_ends(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))

    with pre_pr_pool_stop.pool_directory() as name:
        theirs = Path(f"{name}.gone")
        (theirs / "file").mkdir(parents=True)
        _another_user_owns(monkeypatch, theirs)

    expect_equal(list(tmp_path.iterdir()), [theirs])


def _worker_started_in(directory: Path, monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """Start a worker's watch in this process, over ``directory``.

    Returns:
        The exit codes of the hard exits, which only record here.
    """
    directory.mkdir()
    monkeypatch.setenv("SKIP_AUTOFIX", "")
    monkeypatch.setenv(pre_pr_pool_stop.PYTEST_ROOT_ENV, "")
    monkeypatch.setattr(vars(pre_pr_pool_stop)["_stop"], "renamed", None)
    monkeypatch.setattr(pre_pr_pool_stop, "child_pids", list)
    exits: list[int] = []
    monkeypatch.setattr(os, "_exit", exits.append)
    pre_pr_pool_stop.start_worker(None, (), directory)
    return exits


def test_a_renamed_tree_that_another_user_owns_stays_when_a_worker_ends(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = tmp_path / "pre-pr-pool"
    exits = _worker_started_in(directory, monkeypatch)
    theirs = directory.with_name(f"{directory.name}.gone")
    (theirs / "file").mkdir(parents=True)
    _another_user_owns(monkeypatch, theirs)

    vars(pre_pr_pool_stop)["_exit_now"]()

    expect((theirs / "file").exists(), "The worker removed a tree of another user")
    expect_equal(len(exits), 1)


def test_a_worker_that_ends_removes_the_tree_that_the_caller_renamed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = tmp_path / "pre-pr-pool"
    exits = _worker_started_in(directory, monkeypatch)
    pre_pr_pool_stop.remove_directory(directory)
    # The gate of this worker writes after the caller's removal.
    late = directory.with_name(f"{directory.name}.gone") / "pytest-1"
    late.mkdir(parents=True)

    vars(pre_pr_pool_stop)["_exit_now"]()

    expect_equal(list(tmp_path.iterdir()), [])
    expect_equal(len(exits), 1)


@_POSIX  # ``open_gate_pool`` starts a pool only on the POSIX main thread.
def test_the_pool_removes_a_tree_that_the_first_removal_left(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    monkeypatch.setattr(pre_pr_pool, "ProcessPoolExecutor", Mock())
    monkeypatch.setattr(pre_pr_pool, "can_track", lambda: True)
    remove_tree = shutil.rmtree
    removals: list[str] = []

    def leaves_the_first_tree(path: str | Path, **_options: object) -> None:
        # A worker that still writes makes the removal in ``close`` leave the tree.
        removals.append(str(path))
        if len(removals) > 1:
            remove_tree(path, ignore_errors=True)

    monkeypatch.setattr("shutil.rmtree", leaves_the_first_tree)
    args = argparse.Namespace(quick=False)

    with pytest.raises(KeyboardInterrupt), pre_pr_pool.open_gate_pool(REGISTRY, tmp_path, args, 2):
        raise KeyboardInterrupt

    expect(removals[0].endswith(".gone"), "The close did not remove the renamed tree first")
    expect_equal(list(tmp_path.iterdir()), [])


def test_a_rename_that_is_refused_logs_a_record_and_removes_the_tree_in_place(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    directory = tmp_path / "pre-pr-pool"
    (directory / "pytest-1").mkdir(parents=True)
    monkeypatch.setattr(Path, "rename", Mock(side_effect=PermissionError("refused")))

    with caplog.at_level(logging.DEBUG, logger=LOGGER):
        pre_pr_pool_stop.remove_directory(directory)

    expect_equal(list(tmp_path.iterdir()), [])
    (record,) = caplog.records
    expect("Cannot rename the pool directory" in record.getMessage(), "wrong record")
    expect(record.exc_info is not None, "The record holds no traceback")
