"""Tests that `rollout_files` rejects a linked start folder before it walks (R12-8).

A link at `codex-home` or `sessions` that points inside the sandbox still counts as
unsafe, because the run planted it. No model call, no network.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_arms
from tests.evals.workflow_value_support import link_or_skip
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path


def _host_with_rollout(base: Path) -> Path:
    host = base / "host"
    (host / "sessions").mkdir(parents=True)
    (host / "sessions" / "rollout-host.jsonl").write_text("{}\n", encoding="utf-8")
    return host


@pytest.mark.parametrize("linked", ["codex-home", "codex-home/sessions"])
def test_a_linked_start_folder_is_unsafe_and_is_not_walked(tmp_path: Path, linked: str) -> None:
    host = _host_with_rollout(tmp_path)
    root = tmp_path / "sandbox"
    target = root / linked
    target.parent.mkdir(parents=True)
    link_or_skip(target, host if linked == "codex-home" else host / "sessions", folder=True)
    verify_equal(wv_arms.rollout_files(root), wv_arms.Rollouts([], 1))


def test_a_link_that_points_inside_the_sandbox_is_still_unsafe(tmp_path: Path) -> None:
    root = tmp_path / "sandbox"
    real = root / "elsewhere" / "sessions"
    real.mkdir(parents=True)
    (real / "rollout-a.jsonl").write_text("{}\n", encoding="utf-8")
    (root / "codex-home").mkdir()
    link_or_skip(root / "codex-home" / "sessions", real, folder=True)
    verify_equal(wv_arms.rollout_files(root), wv_arms.Rollouts([], 1))


def test_a_file_at_the_place_of_a_start_folder_is_unsafe(tmp_path: Path) -> None:
    root = tmp_path / "sandbox"
    (root / "codex-home").mkdir(parents=True)
    (root / "codex-home" / "sessions").write_text("not a folder\n", encoding="utf-8")
    verify_equal(wv_arms.rollout_files(root), wv_arms.Rollouts([], 1))


@pytest.mark.parametrize("make", ["none", "home_only"])
def test_an_absent_start_folder_counts_nothing(tmp_path: Path, make: str) -> None:
    root = tmp_path / "sandbox"
    root.mkdir()
    if make == "home_only":
        (root / "codex-home").mkdir()
    verify_equal(wv_arms.rollout_files(root), wv_arms.Rollouts([], 0))


def test_a_sandbox_root_below_a_linked_folder_is_not_rejected(tmp_path: Path) -> None:
    real = tmp_path / "real"
    folder = real / "sandbox" / "codex-home" / "sessions"
    folder.mkdir(parents=True)
    rollout = folder / "rollout-a.jsonl"
    rollout.write_text("{}\n", encoding="utf-8")
    link_or_skip(tmp_path / "alias", real, folder=True)
    verify_equal(
        wv_arms.rollout_files(tmp_path / "alias" / "sandbox").unsafe,
        0,
    )
