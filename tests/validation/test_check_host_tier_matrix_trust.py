"""Trust condition and reporter step checks of the host tier matrix gate."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.validation.host_tier_matrix_helpers import (
    EXIT_OK,
    TRUSTED_IF,
    expect_exit,
    expect_in,
    failures,
    job_of,
    make_repo,
    mutate,
    step_of,
)

if TYPE_CHECKING:
    from pathlib import Path

    from tests.validation.host_tier_matrix_helpers import YamlValue

_REPORTER = "python -I smoke_result.py --preset plugin-cli-smoke"


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return make_repo(tmp_path, monkeypatch)


def test_trusted_leg_passes(repo: Path) -> None:
    """Positive: the fixture legs carry the trust condition and need authorize."""
    expect_exit(repo, EXIT_OK)


def test_leg_without_the_trusted_condition(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Negative: a leg whose if: drops the trusted output is a violation."""

    def change(jobs: dict[str, YamlValue]) -> None:
        job_of(jobs, "smoke-pi")["if"] = "needs.changes.outputs.run == 'true'"

    mutate(repo, change)
    expect_in("leg 'smoke-pi' if: lacks the authorize trusted check", failures(repo, capsys))


def test_leg_without_an_if(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Edge: a leg with no if: key is a violation."""

    def change(jobs: dict[str, YamlValue]) -> None:
        del job_of(jobs, "smoke-codex")["if"]

    mutate(repo, change)
    expect_in("leg 'smoke-codex' if: lacks", failures(repo, capsys))


@pytest.mark.parametrize("needs", [["changes"], "changes", []])
def test_leg_without_authorize_in_needs(
    repo: Path, capsys: pytest.CaptureFixture[str], needs: YamlValue
) -> None:
    """Negative: a leg that does not need authorize is a violation, in any needs form."""

    def change(jobs: dict[str, YamlValue]) -> None:
        job_of(jobs, "smoke-pi")["needs"] = needs

    mutate(repo, change)
    expect_in("leg 'smoke-pi' does not list 'authorize' in needs", failures(repo, capsys))


def test_leg_with_authorize_as_a_string_needs(repo: Path) -> None:
    """Edge: a single string needs value naming authorize is accepted for that part."""

    def change(jobs: dict[str, YamlValue]) -> None:
        job_of(jobs, "smoke-pi")["needs"] = "authorize"
        job_of(jobs, "smoke-pi")["if"] = TRUSTED_IF

    mutate(repo, change)
    expect_exit(repo, EXIT_OK)


def test_reporter_command_only_in_a_comment(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Negative: a commented-out reporter command is not the reporter step."""

    def change(jobs: dict[str, YamlValue]) -> None:
        step_of(jobs, "smoke-result")["run"] = f"# {_REPORTER}\necho done"

    mutate(repo, change)
    expect_in("'smoke-result' has no step that runs smoke_result.py", failures(repo, capsys))


def test_reporter_command_after_a_comment_line(repo: Path) -> None:
    """Positive: a live reporter command below a comment line still counts."""

    def change(jobs: dict[str, YamlValue]) -> None:
        step_of(jobs, "smoke-result")["run"] = f"# report the matrix\n{_REPORTER}"

    mutate(repo, change)
    expect_exit(repo, EXIT_OK)
