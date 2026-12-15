"""Tests for the lock of the gh stub store: only the creator removes the lock file."""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest import mock

import pytest

from evals.workflow_value.forge import gh_stub_store
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path


def test_lock_owner_removes_its_lock_file(tmp_path: Path) -> None:
    path, lock = tmp_path / "store.json", tmp_path / "store.json.lock"
    with gh_stub_store.locked(path):
        verify(lock.exists(), "the owner holds the lock file inside the block")
    verify(not lock.exists(), "the owner removes the lock file")


def fail_inside_lock(path: Path) -> None:
    with gh_stub_store.locked(path):
        msg = "boom"
        raise RuntimeError(msg)


def test_lock_owner_removes_its_lock_file_when_the_block_fails(tmp_path: Path) -> None:
    path, lock = tmp_path / "store.json", tmp_path / "store.json.lock"
    with pytest.raises(RuntimeError):
        fail_inside_lock(path)
    verify(not lock.exists(), "a failing block still releases the lock")


def test_timed_out_caller_leaves_the_lock_of_another_process(tmp_path: Path) -> None:
    path, lock = tmp_path / "store.json", tmp_path / "store.json.lock"
    lock.write_text("other process", encoding="utf-8")
    ran: list[bool] = []
    with mock.patch.object(gh_stub_store, "LOCK_WAIT", 0.05), gh_stub_store.locked(path):
        ran.append(lock.exists())
    verify_equal(ran, [True])
    verify(lock.exists(), "the caller did not create the lock file, so it stays")
    verify_equal(lock.read_text(encoding="utf-8"), "other process")
