"""Schema-policy checks on the cache and artifact steps of pytest.yml.

Owner decision D2 (2026-11-28) for the pytest bytecode cache lane: pytest.yml
does not reuse bytecode between runs. These tests cover one layer only, the
declared shape of pytest.yml:

* an Actions cache step moves only the two approved data files
  (``.pytest-split/durations.json`` and ``test-durations/history.json``);
* an artifact step moves only the report paths the workflow uploads today;
* no cache or artifact step names bytecode, and the workflow text sets no
  ``PYTHONPYCACHEPREFIX`` at workflow, job, or step level.

They do not read ``run:`` scripts, other workflows, or runner behavior, and
they do not prove what a job executes. Mutation harness isolation has its own
tests in ``tests/test_mutation_harness.py``.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

import pytest
import yaml

from tests.ci.pytest_split_workflow_helpers import WORKFLOW, workflow_jobs

if TYPE_CHECKING:
    from pathlib import Path

_CACHE_ACTIONS = (
    "actions/cache@",
    "actions/cache/restore@",
    "actions/cache/save@",
)
_UPLOAD_ACTION = "actions/upload-artifact@"
_DOWNLOAD_ACTION = "actions/download-artifact@"
_CROSS_RUN_ACTIONS = (*_CACHE_ACTIONS, _UPLOAD_ACTION, _DOWNLOAD_ACTION)
_BYTECODE_MARKERS = ("bytecode", "pycache", ".pyc")

_APPROVED_CACHE_PATHS = frozenset({".pytest-split/durations.json", "test-durations/history.json"})
_APPROVED_UPLOAD_PATHS = frozenset(
    {
        "artifacts/",
        "artifacts/flaky/${{ matrix.partition }}/flaky-tests.json",
        "breach-records/duration-trend/",
        "breach-records/leg-wall-time/",
        "breach-records/slow-test-budget/",
        "test-durations/",
        ".testmondata",
        "ruff-security.sarif",
    }
)
_APPROVED_DOWNLOAD_PATHS = frozenset({"artifacts"})


def _all_steps() -> list[tuple[str, dict[str, Any]]]:
    return [(job, step) for job, body in workflow_jobs().items() for step in body.get("steps", [])]


def _mentions_bytecode(step: dict[str, Any]) -> bool:
    text = json.dumps(step.get("with", {})).lower()
    return any(marker in text for marker in _BYTECODE_MARKERS)


def _path_lines(step: dict[str, Any]) -> list[str]:
    raw = step.get("with", {}).get("path", "")
    return [line.strip() for line in str(raw).splitlines() if line.strip()]


def _path_violations(step: dict[str, Any]) -> list[str]:
    """Reasons a cache or artifact step moves a path outside the approved sets."""
    uses = str(step.get("uses", ""))
    paths = _path_lines(step)
    if uses.startswith(_CACHE_ACTIONS):
        return [f"cache path {p!r}" for p in paths if p not in _APPROVED_CACHE_PATHS]
    if uses.startswith(_UPLOAD_ACTION):
        return [
            f"upload path {p!r}"
            for p in paths
            if not p.startswith("!") and p not in _APPROVED_UPLOAD_PATHS
        ]
    if uses.startswith(_DOWNLOAD_ACTION):
        return [f"download path {p!r}" for p in paths or [""] if p not in _APPROVED_DOWNLOAD_PATHS]
    return []


def _prefix_in_env(env: object) -> bool:
    return "PYTHONPYCACHEPREFIX" in json.dumps(env)


def test_no_cache_or_artifact_step_carries_bytecode() -> None:
    offenders = [
        f"{job}: {step.get('name', step.get('uses'))}"
        for job, step in _all_steps()
        if str(step.get("uses", "")).startswith(_CROSS_RUN_ACTIONS) and _mentions_bytecode(step)
    ]
    assert offenders == [], f"cache or artifact step names bytecode: {offenders}"


def test_cache_and_artifact_steps_use_only_approved_paths() -> None:
    offenders = [
        f"{job}: {step.get('name', step.get('uses'))}: {reason}"
        for job, step in _all_steps()
        for reason in _path_violations(step)
    ]
    assert offenders == [], f"path outside the approved sets: {offenders}"


def test_the_approved_cache_paths_are_the_two_data_files() -> None:
    used = {
        p
        for _, step in _all_steps()
        if str(step.get("uses", "")).startswith(_CACHE_ACTIONS)
        for p in _path_lines(step)
    }
    assert used == _APPROVED_CACHE_PATHS


def test_no_workflow_job_or_step_env_sets_a_bytecode_prefix() -> None:
    document = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    assert not _prefix_in_env(document.get("env", {})), "workflow-level env sets the prefix"
    offenders = [
        job
        for job, body in workflow_jobs().items()
        if _prefix_in_env(body.get("env", {}))
        or any(_prefix_in_env(s.get("env", {})) for s in body.get("steps", []))
    ]
    assert offenders == [], f"jobs setting PYTHONPYCACHEPREFIX: {offenders}"


def test_the_workflow_text_never_names_the_bytecode_prefix() -> None:
    assert "PYTHONPYCACHEPREFIX" not in WORKFLOW.read_text(encoding="utf-8")


@pytest.mark.parametrize("marker", ["pytest-bytecode", "publish-bytecode-cache"])
def test_the_workflow_text_names_no_bytecode_cache_key_or_job(marker: str) -> None:
    assert marker not in WORKFLOW.read_text(encoding="utf-8")


def test_the_guard_detects_a_bytecode_cache_step() -> None:
    """Negative control: the matcher flags the step shape this module forbids."""
    step = {
        "uses": "actions/cache/restore@0000000000000000000000000000000000000000",
        "with": {"path": "${{ runner.temp }}/pytest-bytecode-cache", "key": "k"},
    }
    assert str(step["uses"]).startswith(_CROSS_RUN_ACTIONS)
    assert _mentions_bytecode(step)
    assert _path_violations(step) == ["cache path '${{ runner.temp }}/pytest-bytecode-cache'"]


@pytest.mark.parametrize("path", sorted(_APPROVED_CACHE_PATHS))
@pytest.mark.parametrize("action", ["actions/cache", "actions/cache/restore", "actions/cache/save"])
def test_an_approved_cache_path_passes(action: str, path: str) -> None:
    step = {"uses": f"{action}@abc", "with": {"path": path, "key": "k"}}
    assert _path_violations(step) == []


@pytest.mark.parametrize(
    "path",
    [
        "src/__pycache__",
        "**/*.pyc",
        ".pytest-split/",
        ".pytest-split/durations.json\nsrc/__pycache__",
    ],
)
def test_an_unapproved_cache_path_fails(path: str) -> None:
    step = {"uses": "actions/cache/save@abc", "with": {"path": path, "key": "k"}}
    assert _path_violations(step) != []


def test_a_multiline_cache_path_reports_only_the_unapproved_line() -> None:
    step = {
        "uses": "actions/cache@abc",
        "with": {"path": ".pytest-split/durations.json\n  build/out\n", "key": "k"},
    }
    assert _path_violations(step) == ["cache path 'build/out'"]


def test_an_approved_upload_path_passes_and_a_negation_line_is_ignored() -> None:
    step = {
        "uses": "actions/upload-artifact@abc",
        "with": {"name": "pytest-results-split-1", "path": "artifacts/\n!artifacts/flaky/\n"},
    }
    assert _path_violations(step) == []


@pytest.mark.parametrize("path", ["**/*.pyc", "src/__pycache__/", "build/"])
def test_an_unapproved_upload_path_fails(path: str) -> None:
    step = {"uses": "actions/upload-artifact@abc", "with": {"name": "n", "path": path}}
    assert len(_path_violations(step)) == 1


def test_a_download_outside_the_artifacts_directory_fails() -> None:
    ok = {"uses": "actions/download-artifact@abc", "with": {"path": "artifacts"}}
    moved = {"uses": "actions/download-artifact@abc", "with": {"path": "src"}}
    default = {"uses": "actions/download-artifact@abc", "with": {"name": "n"}}
    assert _path_violations(ok) == []
    assert _path_violations(moved) == ["download path 'src'"]
    assert _path_violations(default) == ["download path ''"]


def test_a_step_that_moves_no_data_between_runs_has_no_path_violation() -> None:
    assert _path_violations({"uses": "actions/checkout@abc", "with": {"path": "anywhere"}}) == []
    assert _path_violations({"run": "echo hi"}) == []


def test_the_prefix_detector_matches_an_env_mapping(tmp_path: Path) -> None:
    assert _prefix_in_env({"PYTHONPYCACHEPREFIX": str(tmp_path / "x")})
    assert not _prefix_in_env({"NODE_OPTIONS": "--max-old-space-size=4096"})
