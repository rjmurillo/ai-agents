"""Shared fixture builders for the host tier matrix gate tests."""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]

_VALIDATION_DIR = REPO_ROOT / "scripts" / "validation"
if str(_VALIDATION_DIR) not in sys.path:
    sys.path.insert(0, str(_VALIDATION_DIR))

import check_host_tier_matrix as gate
import smoke_result

__all__ = [
    "GUIDE",
    "PRESET",
    "README",
    "REPO_ROOT",
    "TABLE",
    "failures",
    "gate",
    "leg",
    "make_repo",
    "mutate",
    "smoke_result",
    "workflow",
    "write",
    "write_workflow",
]

README = "README.md"
GUIDE = "docs/training/install-on-every-host.md"

PRESET = (
    "--check",
    "CHANGES_RESULT",
    "success",
    "Filter: {value}",
    "--skippable-check",
    "CODEX_RESULT",
    "success",
    "Codex: {value}",
    "--skippable-check",
    "PI_RESULT",
    "success",
    "Pi: {value}",
)

TABLE = (
    "| Host | Tier | CI job |\n"
    "| --- | --- | --- |\n"
    "| Codex | Verified | `smoke-codex` |\n"
    "| Pi | reduced surface | `smoke-pi` |\n"
    "| Cursor | experimental | None |\n"
)


def leg(extra_step: dict[str, object] | None = None) -> dict[str, object]:
    steps: list[dict[str, object]] = [
        {
            "if": "always()",
            "run": "python -I trusted-base/scripts/validation/assert_smoke_ran.py --require-pass t",
        }
    ]
    if extra_step:
        steps.append(extra_step)
    return {"runs-on": "ubuntu-latest", "steps": steps}


def workflow() -> dict[str, object]:
    return {
        "jobs": {
            "changes": {"steps": []},
            "smoke-codex": leg(),
            "smoke-pi": leg(),
            "smoke-result": {
                "needs": ["changes", "smoke-codex", "smoke-pi"],
                "steps": [
                    {
                        "env": {
                            "CHANGES_RESULT": "${{ needs.changes.result }}",
                            "CODEX_RESULT": "${{ needs.smoke-codex.result }}",
                            "PI_RESULT": "${{ needs.smoke-pi.result }}",
                        },
                        "run": "python -I smoke_result.py --preset plugin-cli-smoke",
                    }
                ],
            },
        }
    }


def write(repo: Path, rel: str, text: str) -> None:
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def write_workflow(repo: Path, data: dict[str, object]) -> None:
    write(repo, gate.WORKFLOW, yaml.safe_dump(data))


def make_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Build a synthetic repo whose docs, workflow, and preset agree."""
    monkeypatch.setitem(smoke_result.PRESETS, gate.PRESET_NAME, PRESET)
    write_workflow(tmp_path, workflow())
    write(tmp_path, README, "# Readme\n\n" + TABLE)
    write(tmp_path, GUIDE, "# Guide\n\n" + TABLE)
    return tmp_path


def failures(repo: Path, capsys: pytest.CaptureFixture[str]) -> str:
    assert gate.main([str(repo)]) == 1
    return capsys.readouterr().err


def mutate(repo: Path, change: Callable[[dict[str, Any]], None]) -> None:
    data = yaml.safe_load((repo / gate.WORKFLOW).read_text(encoding="utf-8"))
    change(data["jobs"])
    write_workflow(repo, data)
