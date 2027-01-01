"""The worktree GC report stays out of the pre-push hook (ADR-135).

It cost 37 CPU seconds a push on a host with 119 worktrees (2027-01-01). It
could not fail a push, and ``output: [failure]`` hid its text.
"""

from __future__ import annotations

from pathlib import Path

import yaml

_REPO_ROOT = Path(__file__).resolve().parents[2]
_SCRIPT = "scripts/maintenance/gc_worktrees.py"


def _commands(node: object) -> list[str]:
    """Return every ``run`` string under ``node``."""
    if isinstance(node, list):
        return [command for item in node for command in _commands(item)]
    if not isinstance(node, dict):
        return []
    own = [node["run"]] if isinstance(node.get("run"), str) else []
    return own + [command for value in node.values() for command in _commands(value)]


def test_no_hook_runs_the_worktree_report() -> None:
    config = yaml.safe_load((_REPO_ROOT / "lefthook.yml").read_text(encoding="utf-8"))
    commands = _commands(config)
    assert any("scripts/validation/pre_pr.py" in command for command in commands)
    assert [command for command in commands if _SCRIPT in command] == []


def test_the_report_is_still_available_on_demand() -> None:
    assert (_REPO_ROOT / _SCRIPT).is_file()


def test_the_scan_finds_a_nested_command() -> None:
    """Negative control: a group hides its jobs two levels down."""
    config = {"pre-push": {"jobs": [{"group": {"jobs": [{"name": "x", "run": _SCRIPT}]}}]}}
    assert _commands(config) == [_SCRIPT]
