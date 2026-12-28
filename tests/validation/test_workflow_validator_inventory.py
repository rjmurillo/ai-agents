"""Tests for the gate sweep's recorder: what it answers, and what it reports by name."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from scripts.validation.evidence import (
    REASON_ADVISORY_FINDINGS,
    REASON_MALFORMED_OUTPUT,
    CheckOutcome,
)
from scripts.validation.tracked_paths import path_exists_in_repo
from tests.lib.expectations import expect, expect_equal
from tests.validation import workflow_validator_inventory as inventory


def _observe(run: Any, tmp_path: Path) -> inventory.Observed:
    return inventory.observe_gates(
        [("gate", run)], tmp_path, argparse.Namespace(), tmp_path / "validation"
    )


@pytest.mark.parametrize(
    "query", [["rev-parse", "--verify", "origin/main"], ["merge-base", "origin/main", "HEAD"]]
)
def test_a_crash_after_the_base_lookup_is_reported(query: list[str], tmp_path: Path) -> None:
    def gate(repo_root: Path, _args: argparse.Namespace) -> bool:
        base = subprocess.run(
            ["/usr/bin/git", *query],
            cwd=repo_root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if base.stdout.strip():
            raise TypeError("crash after the lookup")
        return False

    expect_equal(_observe(gate, tmp_path).errors, {"gate": "TypeError: crash after the lookup"})


@pytest.mark.parametrize(
    ("verdict", "failed"),
    [
        (True, set()),
        (False, {"gate"}),
        (None, {"gate"}),
        (
            CheckOutcome.failed("gate", reason=REASON_ADVISORY_FINDINGS, findings=1, scope="tree"),
            {"gate"},
        ),
        (
            CheckOutcome.failed(
                "validate_canonical_citations",
                reason=REASON_ADVISORY_FINDINGS,
                findings=1,
                scope="tree",
            ),
            {"gate"},
        ),
        (CheckOutcome.unknown("gate", reason=REASON_MALFORMED_OUTPUT), {"gate"}),
    ],
    ids=["true", "false", "none", "typed-fail", "advisory-fail", "typed-unknown"],
)
def test_a_wrapper_that_does_not_pass_is_reported(
    verdict: Any, failed: set[str], tmp_path: Path
) -> None:
    def gate(repo_root: Path, _args: argparse.Namespace) -> Any:
        subprocess.run([sys.executable, "check.py"], cwd=repo_root, check=True)
        return verdict

    expect_equal(_observe(gate, tmp_path).failed, failed)


def test_a_gate_that_starts_no_python_is_not_judged(tmp_path: Path) -> None:
    def gate(repo_root: Path, _args: argparse.Namespace) -> bool:
        subprocess.run(
            ["/usr/bin/git", "-C", "/opt/python/repo", "status"], cwd=repo_root, check=True
        )
        return False

    expect_equal(_observe(gate, tmp_path).failed, set())


def test_a_fake_file_list_does_not_outlive_the_sweep() -> None:
    """The recorder answers ``git ls-files -s`` with an empty list, and that is cached."""
    root = Path(__file__).resolve().parents[2]
    seen: list[bool] = []

    def gate(repo_root: Path, _args: argparse.Namespace) -> bool:
        seen.append(path_exists_in_repo(repo_root, "AGENTS.md"))
        return True

    # The real list is cached before the sweep.
    expect(path_exists_in_repo(root, "AGENTS.md"), "AGENTS.md is missing from the real list")
    _observe(gate, root)

    expect_equal((seen, path_exists_in_repo(root, "AGENTS.md")), ([False], True))
