"""The smoke-result job must run the reporter and must not hide a failure."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.validation.host_tier_matrix_helpers import (
    EXIT_OK,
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


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return make_repo(tmp_path, monkeypatch)


def test_the_fixture_result_job_passes(repo: Path) -> None:
    """Positive: the reporter step has no flags and the job runs after a failed leg."""
    expect_exit(repo, EXIT_OK)


@pytest.mark.parametrize("value", [True, "true", "${{ matrix.x }}"])
def test_reporter_step_with_continue_on_error(
    repo: Path, capsys: pytest.CaptureFixture[str], value: YamlValue
) -> None:
    """Negative: any continue-on-error value but false on the reporter step is a violation."""

    def change(jobs: dict[str, YamlValue]) -> None:
        step_of(jobs, "smoke-result")["continue-on-error"] = value

    mutate(repo, change)
    expect_in("'smoke-result' reporter step has continue-on-error", failures(repo, capsys))


def test_reporter_step_with_continue_on_error_false_is_allowed(repo: Path) -> None:
    """Edge: the literal false does not hide a failure."""

    def change(jobs: dict[str, YamlValue]) -> None:
        step_of(jobs, "smoke-result")["continue-on-error"] = False

    mutate(repo, change)
    expect_exit(repo, EXIT_OK)


@pytest.mark.parametrize("condition", ["always()", "success()", "${{ !cancelled() }}"])
def test_reporter_step_with_an_if_key(
    repo: Path, capsys: pytest.CaptureFixture[str], condition: str
) -> None:
    """Negative: an if: on the reporter step can skip it, whatever the expression says."""

    def change(jobs: dict[str, YamlValue]) -> None:
        step_of(jobs, "smoke-result")["if"] = condition

    mutate(repo, change)
    expect_in("'smoke-result' reporter step must not have an if: key", failures(repo, capsys))


def test_result_job_with_continue_on_error(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Negative: job-level continue-on-error lets the job pass after a failed step."""

    def change(jobs: dict[str, YamlValue]) -> None:
        job_of(jobs, "smoke-result")["continue-on-error"] = True

    mutate(repo, change)
    expect_in("'smoke-result' has job-level continue-on-error", failures(repo, capsys))


@pytest.mark.parametrize(
    "condition",
    [
        None,
        "success()",
        "needs.changes.result == 'success'",
        "!cancelled() && false",
        "always() && false",
        "always() || failure()",
        "!cancelled() && needs.changes.result == 'success'",
        "${{ always() && false }}",
        "always() && always()",
        "al ways()",
        "! cancel led()",
        "${{ always() }} ${{ always() }}",
        "${{ always()",
        "always() }}",
        "${{ always() }}\n",
        " ${{ always() }}",
    ],
)
def test_result_job_that_skips_after_a_failed_or_skipped_leg(
    repo: Path, capsys: pytest.CaptureFixture[str], condition: str | None
) -> None:
    """Negative: a missing if: or one without always() or !cancelled() skips the job."""

    def change(jobs: dict[str, YamlValue]) -> None:
        job = job_of(jobs, "smoke-result")
        if condition is None:
            del job["if"]
        else:
            job["if"] = condition

    mutate(repo, change)
    expect_in("'smoke-result' if: must be exactly always() or !cancelled()", failures(repo, capsys))


@pytest.mark.parametrize(
    "condition", ["always()", "${{ always() }}", "! cancelled()", "${{ !cancelled() }}"]
)
def test_result_job_if_that_runs_after_a_failure_is_allowed(repo: Path, condition: str) -> None:
    """Positive: always() and !cancelled() both run the job after a failed leg."""

    def change(jobs: dict[str, YamlValue]) -> None:
        job_of(jobs, "smoke-result")["if"] = condition

    mutate(repo, change)
    expect_exit(repo, EXIT_OK)
