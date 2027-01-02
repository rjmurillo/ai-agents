"""Drift guard for the CLI smoke path list (REQ-047 AC10).

The workflow runs repo scripts that must themselves match the smoke globs.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

from scripts.validation import cli_smoke_paths as paths

_REPO_ROOT = Path(__file__).resolve().parents[2]
_WORKFLOW = _REPO_ROOT / ".github" / "workflows" / "plugin-cli-smoke.yml"


_REPO_PATH_RE = re.compile(r"(?<![\w.-])((?:scripts|tests)/[\w./-]+\.py)")


def _workflow_invoked_repo_paths() -> set[str]:
    doc = yaml.safe_load(_WORKFLOW.read_text(encoding="utf-8"))
    return {
        match
        for job in doc["jobs"].values()
        for step in job["steps"]
        for match in _REPO_PATH_RE.findall(str(step.get("run", "")))
    }


def test_workflow_invokes_repo_scripts_and_tests() -> None:
    """Guard: the extraction below finds the paths it is meant to check."""
    invoked = _workflow_invoked_repo_paths()

    assert "scripts/validation/assert_smoke_ran.py" in invoked
    assert "tests/e2e/test_plugin_load_smoke.py" in invoked


def test_every_repo_path_the_workflow_runs_matches_the_smoke_globs() -> None:
    """A change to a script or test the smoke runs must trigger the smoke."""
    unmatched = sorted(p for p in _workflow_invoked_repo_paths() if not paths.matched_paths([p]))

    assert unmatched == []
