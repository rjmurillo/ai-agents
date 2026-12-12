"""Negative controls for the security scan budget checks, and the shared deadline check.

A clamp at 150.5 s passed the old plus or minus one second window. A clock that stands still gives
every head the same deadline, so the shared deadline check moves the clock, and its control runs
the same check on a policy copy that reads the clock again for each head.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.validation import git_hook_policy as policy
from tests.validation.security_scan_budget_helpers import (
    CONTAINER_CEILING,
    assert_one_container_budget,
    assert_the_heads_share_one_deadline,
    rebuilt_policy,
)


def test_the_container_budget_check_fails_when_the_clamp_is_half_a_second_loose(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Negative control: a clamp at 150.5 s passed the old plus or minus one second window."""
    with pytest.raises(AssertionError, match="container ceiling"):
        assert_one_container_budget(
            monkeypatch, tmp_path, lambda seconds: min(seconds, CONTAINER_CEILING + 0.5)
        )


def test_the_heads_share_one_deadline_while_the_clock_moves(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A stopped clock gives every head the same deadline, so this check moves the clock."""
    assert_the_heads_share_one_deadline(monkeypatch, tmp_path, policy.scan_pushed_heads, policy)


def test_the_shared_deadline_check_fails_when_each_head_draws_its_own(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Negative control: the same check on a copy that reads the clock again for each head."""
    each_head = rebuilt_policy(
        "result = _scan_pushed_head(update.head, scan_paths, repo_root, deadline=deadline)",
        "result = _scan_pushed_head(\n"
        "            update.head, scan_paths, repo_root, deadline=time.monotonic() + budget\n"
        "        )",
    )
    with pytest.raises(AssertionError, match="different deadlines"):
        assert_the_heads_share_one_deadline(
            monkeypatch, tmp_path, each_head.scan_pushed_heads, each_head
        )
