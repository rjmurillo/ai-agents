"""Tests for the gate sweep's helper: the workflow scanner, and what the recorder reports."""

from __future__ import annotations

import argparse
import importlib
import subprocess
import sys
import textwrap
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

_REPO_ROOT = Path(__file__).resolve().parents[2]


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


@pytest.mark.parametrize(
    "runner_name", ["scripts.validation.subprocess_runner", "subprocess_runner"]
)
def test_a_gate_that_uses_the_runner_passes_on_windows(
    runner_name: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Windows puts each child in a job object, and that needs a real process handle."""
    monkeypatch.syspath_prepend(_REPO_ROOT / "scripts" / "validation")
    runner = importlib.import_module(runner_name)

    def gate(repo_root: Path, _args: argparse.Namespace) -> bool:
        command = [sys.executable, "check.py"]
        # Only around the call: pathlib builds no Windows path on this platform.
        with monkeypatch.context() as windows:
            windows.setattr(runner.os, "name", "nt")
            exit_code, _stdout, _stderr = runner.run_subprocess(command, cwd=str(repo_root))
        return bool(exit_code == 0)

    seen = _observe(gate, tmp_path)

    expect_equal((seen.errors, seen.failed), ({}, set()))


def test_a_fake_file_list_does_not_outlive_the_sweep() -> None:
    """The recorder answers ``git ls-files -s`` with an empty list, and that is cached."""
    seen: list[bool] = []

    def gate(repo_root: Path, _args: argparse.Namespace) -> bool:
        seen.append(path_exists_in_repo(repo_root, "AGENTS.md"))
        return True

    # The real list is cached before the sweep.
    expect(path_exists_in_repo(_REPO_ROOT, "AGENTS.md"), "AGENTS.md is missing from the real list")
    _observe(gate, _REPO_ROOT)

    expect_equal((seen, path_exists_in_repo(_REPO_ROOT, "AGENTS.md")), ([False], True))


def _write_workflow(directory: Path, name: str, body: str) -> None:
    (directory / name).write_text(textwrap.dedent(body), encoding="utf-8")


def test_scanner_ignores_echo_help_text_and_comments(tmp_path: Path) -> None:
    _write_workflow(
        tmp_path,
        "w.yml",
        """
        on: pull_request
        jobs:
          j:
            steps:
              - run: python3 scripts/validation/real_one.py
              - run: |
                  # scripts/validation/commented_out.py
                  echo "run scripts/validation/only_help.py" \\
                       "and scripts/validation/more_help.py"
                  printf 'scripts/validation/printed.py'
                  python3 -m scripts.validation.module_form --ci
        """,
    )
    expect_equal(set(inventory.workflow_validators(tmp_path)), {"real_one", "module_form"})


def test_scanner_ignores_workflows_that_do_not_run_on_pull_requests(tmp_path: Path) -> None:
    _write_workflow(
        tmp_path,
        "push_only.yml",
        """
        on:
          push:
            branches: [main]
        jobs:
          j:
            steps:
              - run: python3 scripts/validation/push_only.py
        """,
    )
    _write_workflow(
        tmp_path,
        "pr.yml",
        """
        on:
          pull_request:
            branches: [main]
        jobs:
          j:
            steps:
              - run: python3 scripts/validation/on_pr.py
        """,
    )
    expect_equal(set(inventory.workflow_validators(tmp_path)), {"on_pr"})


def test_scanner_reports_each_dispatcher_subcommand_separately() -> None:
    names = inventory.validator_names(
        "python3 scripts/validation/git_hook_policy.py tracked-conflict-markers"
    )
    expect_equal(names, {"git_hook_policy:tracked-conflict-markers"})
