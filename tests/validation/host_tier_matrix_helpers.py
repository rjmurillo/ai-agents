"""Shared fixture builders for the host tier matrix gate tests."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
import yaml

from tests.lib.expectations import expect_equal

REPO_ROOT = Path(__file__).resolve().parents[2]

_VALIDATION_DIR = REPO_ROOT / "scripts" / "validation"
if str(_VALIDATION_DIR) not in sys.path:
    sys.path.insert(0, str(_VALIDATION_DIR))

import check_host_tier_matrix as gate
import smoke_result
from host_tier_matrix_inputs import YamlValue
from host_tier_matrix_legs import leg_credential_violations

if TYPE_CHECKING:
    from collections.abc import Callable

__all__ = [
    "EXIT_CONFIG",
    "EXIT_OK",
    "EXIT_VIOLATION",
    "GUIDE",
    "PRESET",
    "README",
    "REPO_ROOT",
    "TABLE",
    "TRUSTED_IF",
    "YamlValue",
    "expect_equal",
    "expect_exit",
    "expect_in",
    "expect_true",
    "failures",
    "gate",
    "job_of",
    "leg",
    "leg_credential_violations",
    "make_repo",
    "mutate",
    "result_env",
    "smoke_result",
    "step_of",
    "workflow",
    "write",
    "write_workflow",
]

EXIT_OK = 0
EXIT_VIOLATION = 1
EXIT_CONFIG = 2

TRUSTED_IF = "needs.changes.outputs.run == 'true' && needs.authorize.outputs.trusted == 'true'"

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


def leg(extra_step: dict[str, YamlValue] | None = None) -> dict[str, YamlValue]:
    steps: list[YamlValue] = [
        {
            "if": "always()",
            "run": "python -I trusted-base/scripts/validation/assert_smoke_ran.py --require-pass t",
        }
    ]
    if extra_step:
        steps.append(extra_step)
    return {
        "runs-on": "ubuntu-latest",
        "needs": ["changes", "authorize"],
        "if": TRUSTED_IF,
        "permissions": {"contents": "read"},
        "steps": steps,
    }


def workflow() -> dict[str, YamlValue]:
    return {
        "jobs": {
            "changes": {"steps": []},
            "smoke-codex": leg(),
            "smoke-pi": leg(),
            "smoke-result": {
                "needs": ["changes", "smoke-codex", "smoke-pi"],
                "if": "${{ !cancelled() }}",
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


def write_workflow(repo: Path, data: dict[str, YamlValue]) -> None:
    write(repo, gate.WORKFLOW, yaml.safe_dump(data))


def make_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Build a synthetic repo whose docs, workflow, and preset agree.

    Returns:
        The repository root, which is ``tmp_path``.
    """
    monkeypatch.setitem(smoke_result.PRESETS, gate.PRESET_NAME, PRESET)
    write_workflow(tmp_path, workflow())
    write(tmp_path, README, "# Readme\n\n" + TABLE)
    write(tmp_path, GUIDE, "# Guide\n\n" + TABLE)
    return tmp_path


def expect_true(message: str, *, condition: bool) -> None:
    if not condition:
        pytest.fail(message)


def expect_in(needle: str, haystack: str) -> None:
    if needle not in haystack:
        pytest.fail(f"{needle!r} not found in {haystack!r}")


def expect_exit(repo: Path, code: int) -> None:
    """Run the gate on ``repo`` and fail unless it exits with ``code``."""
    expect_equal(gate.main([str(repo)]), code)


def failures(repo: Path, capsys: pytest.CaptureFixture[str]) -> str:
    """Run the gate, require a violation exit, and return what it wrote to stderr.

    Returns:
        The captured stderr text.
    """
    expect_exit(repo, EXIT_VIOLATION)
    return capsys.readouterr().err


def _mapping(value: YamlValue, what: str) -> dict[str, YamlValue]:
    match value:
        case dict() as found:
            return found
        case _:
            pytest.fail(f"{what} is not a mapping")


def job_of(jobs: dict[str, YamlValue], name: str) -> dict[str, YamlValue]:
    return _mapping(jobs[name], f"job {name!r}")


def step_of(jobs: dict[str, YamlValue], name: str, index: int = 0) -> dict[str, YamlValue]:
    match job_of(jobs, name):
        case {"steps": list() as steps}:
            return _mapping(steps[index], f"step {index} of job {name!r}")
        case _:
            pytest.fail(f"job {name!r} has no steps list")


def result_env(jobs: dict[str, YamlValue]) -> dict[str, YamlValue]:
    return _mapping(step_of(jobs, "smoke-result")["env"], "smoke-result env")


def mutate(repo: Path, change: Callable[[dict[str, YamlValue]], None]) -> None:
    data = yaml.safe_load((repo / gate.WORKFLOW).read_text(encoding="utf-8"))
    match data:
        case {"jobs": dict() as jobs}:
            change(jobs)
            write_workflow(repo, data)
        case _:
            pytest.fail("workflow fixture has no jobs mapping")
