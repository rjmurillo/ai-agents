"""Workflow leg and smoke-result checks for the host tier matrix gate."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.validation.host_tier_matrix_helpers import (
    EXIT_OK,
    GUIDE,
    PRESET,
    README,
    expect_equal,
    expect_exit,
    expect_in,
    failures,
    gate,
    job_of,
    leg,
    make_repo,
    mutate,
    result_env,
    smoke_result,
    step_of,
    write,
    write_workflow,
)

if TYPE_CHECKING:
    from pathlib import Path

    from tests.validation.host_tier_matrix_helpers import YamlValue


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return make_repo(tmp_path, monkeypatch)


def test_class_8_leg_without_require_pass(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    def change(jobs: dict[str, YamlValue]) -> None:
        jobs["smoke-pi"] = {"steps": [{"run": "python assert_smoke_ran.py"}]}

    mutate(repo, change)
    expect_in("leg 'smoke-pi' has no step that runs assert_smoke_ran.py", failures(repo, capsys))


@pytest.mark.parametrize(
    "step",
    [
        {"run": "x --allow-skip-marker"},
        {"env": {"FLAGS": "--allow-skip-marker"}},
        {"with": {"--allow-skip-marker": True}},
    ],
)
def test_class_8_leg_allowing_skip_marker(
    repo: Path, capsys: pytest.CaptureFixture[str], step: dict[str, YamlValue]
) -> None:
    def change(jobs: dict[str, YamlValue]) -> None:
        jobs["smoke-codex"] = leg(step)

    mutate(repo, change)
    expect_in("leg 'smoke-codex' uses --allow-skip-marker", failures(repo, capsys))


def test_class_10_leg_missing_from_needs(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    def change(jobs: dict[str, YamlValue]) -> None:
        job_of(jobs, "smoke-result")["needs"] = ["changes", "smoke-codex"]

    mutate(repo, change)
    expect_in("leg 'smoke-pi' is missing from needs of 'smoke-result'", failures(repo, capsys))


def test_class_10_leg_result_not_passed_through_env(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def change(jobs: dict[str, YamlValue]) -> None:
        del result_env(jobs)["PI_RESULT"]

    mutate(repo, change)
    expect_in("no env entry set to '${{ needs.smoke-pi.result }}'", failures(repo, capsys))


def test_class_10_env_name_not_a_preset_check(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def change(jobs: dict[str, YamlValue]) -> None:
        env = result_env(jobs)
        env["STRAY_RESULT"] = env.pop("PI_RESULT")

    mutate(repo, change)
    err = failures(repo, capsys)
    expect_in("env entry 'STRAY_RESULT' for leg 'smoke-pi' is not a check name", err)


def test_class_10_needs_may_be_a_single_string(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def change(jobs: dict[str, YamlValue]) -> None:
        job_of(jobs, "smoke-result")["needs"] = "smoke-codex"

    mutate(repo, change)
    expect_in("leg 'smoke-pi' is missing from needs", failures(repo, capsys))


def test_class_8_assert_step_with_continue_on_error(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Negative: continue-on-error on the assert step lets a failed assertion pass."""

    def change(jobs: dict[str, YamlValue]) -> None:
        step_of(jobs, "smoke-pi")["continue-on-error"] = True

    mutate(repo, change)
    err = failures(repo, capsys)
    expect_in("leg 'smoke-pi' assert_smoke_ran.py step has continue-on-error", err)


@pytest.mark.parametrize("condition", [None, "success()", "always() && false"])
def test_class_8_assert_step_if_is_not_always(
    repo: Path, capsys: pytest.CaptureFixture[str], condition: str | None
) -> None:
    """Negative: an assert step that is not exactly if: always() can be skipped."""

    def change(jobs: dict[str, YamlValue]) -> None:
        step = step_of(jobs, "smoke-pi")
        if condition is None:
            del step["if"]
        else:
            step["if"] = condition

    mutate(repo, change)
    err = failures(repo, capsys)
    expect_in("leg 'smoke-pi' assert_smoke_ran.py step must have if: always()", err)


def test_class_8_job_with_continue_on_error(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Negative: job-level continue-on-error turns a red leg green for its dependents."""

    def change(jobs: dict[str, YamlValue]) -> None:
        job_of(jobs, "smoke-codex")["continue-on-error"] = True

    mutate(repo, change)
    expect_in("leg 'smoke-codex' has job-level continue-on-error", failures(repo, capsys))


def test_class_8_continue_on_error_false_is_allowed(repo: Path) -> None:
    """Edge: an explicit continue-on-error: false does not fail the gate."""

    def change(jobs: dict[str, YamlValue]) -> None:
        job_of(jobs, "smoke-codex")["continue-on-error"] = False
        step_of(jobs, "smoke-codex")["continue-on-error"] = False

    mutate(repo, change)
    expect_exit(repo, EXIT_OK)


def test_class_10_preset_expects_a_value_other_than_success(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Negative: a preset entry that does not expect success cannot gate the leg."""
    preset = list(PRESET)
    preset[preset.index("PI_RESULT") + 1] = "skipped"
    monkeypatch.setitem(smoke_result.PRESETS, gate.PRESET_NAME, tuple(preset))
    err = failures(repo, capsys)
    expect_in("check 'PI_RESULT' for leg 'smoke-pi'", err)
    expect_in("expects 'skipped', not 'success'", err)


@pytest.mark.parametrize(
    "run",
    [
        "python smoke_result.py",
        "python smoke_result.py --preset other-preset",
        "python smoke_result.py --preset plugin-cli-smoke-extra",
        "python other.py --preset plugin-cli-smoke",
    ],
)
def test_class_10_result_job_without_the_preset_step(
    repo: Path, capsys: pytest.CaptureFixture[str], run: str
) -> None:
    """Negative: smoke-result must run smoke_result.py with --preset plugin-cli-smoke."""

    def change(jobs: dict[str, YamlValue]) -> None:
        step_of(jobs, "smoke-result")["run"] = run

    mutate(repo, change)
    err = failures(repo, capsys)
    expect_in("'smoke-result' has no step that runs smoke_result.py with --preset", err)


def test_class_10_leg_without_the_smoke_prefix_is_still_checked(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Negative: a leg whose id lacks the smoke- prefix gets every leg check."""

    def change(jobs: dict[str, YamlValue]) -> None:
        jobs["grok-smoke"] = {"steps": []}

    mutate(repo, change)
    err = failures(repo, capsys)
    expect_in("leg 'grok-smoke' is missing from needs of 'smoke-result'", err)
    expect_in("leg 'grok-smoke' has no step that runs assert_smoke_ran.py", err)
    expect_in("no env entry set to '${{ needs.grok-smoke.result }}'", err)


def test_authorize_job_is_not_a_leg(repo: Path) -> None:
    """Edge: changes, authorize, and smoke-result are the only non-leg jobs."""

    def change(jobs: dict[str, YamlValue]) -> None:
        jobs["authorize"] = {"steps": []}

    mutate(repo, change)
    expect_equal(gate.find_violations(repo), ([], 3, 2))


def test_missing_result_job_is_a_violation(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    def change(jobs: dict[str, YamlValue]) -> None:
        del jobs["smoke-result"]

    mutate(repo, change)
    expect_in("job 'smoke-result' is missing", failures(repo, capsys))


def test_zero_legs_is_a_violation(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(smoke_result.PRESETS, gate.PRESET_NAME, PRESET)
    write_workflow(tmp_path, {"jobs": {"smoke-result": {"needs": [], "steps": []}}})
    write(tmp_path, README, "# none\n")
    write(tmp_path, GUIDE, "# none\n")
    err = failures(tmp_path, capsys)
    expect_in("no smoke legs", err)
    expect_in("no hosts found", err)


def test_class_10_result_env_hoisted_to_job_level_passes(repo: Path) -> None:
    """Edge: a result variable in job-level env reaches the reporter step."""

    def change(jobs: dict[str, YamlValue]) -> None:
        job_of(jobs, "smoke-result")["env"] = dict(result_env(jobs))
        del step_of(jobs, "smoke-result")["env"]

    mutate(repo, change)
    expect_exit(repo, EXIT_OK)


def test_class_10_result_env_on_a_sibling_step_fails(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Negative: a step never sees a sibling step's env, so the reporter lacks the variable."""

    def change(jobs: dict[str, YamlValue]) -> None:
        sibling = {
            "name": "sibling",
            "run": "echo hi",
            "env": {"PI_RESULT": "${{ needs.smoke-pi.result }}"},
        }
        del result_env(jobs)["PI_RESULT"]
        match job_of(jobs, "smoke-result")["steps"]:
            case list() as steps:
                steps.insert(0, sibling)

    mutate(repo, change)
    expect_in("no env entry set to '${{ needs.smoke-pi.result }}'", failures(repo, capsys))


def test_class_8_assertion_only_in_comment_lines_is_not_an_assert_step(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Negative: a commented-out assertion command does not count."""

    def change(jobs: dict[str, YamlValue]) -> None:
        step_of(jobs, "smoke-pi")["run"] = (
            "# python assert_smoke_ran.py \\\n"
            "#   --require-pass t\n"
            "  # python assert_smoke_ran.py --require-pass t\n"
            "echo done"
        )

    mutate(repo, change)
    expect_in("leg 'smoke-pi' has no step that runs assert_smoke_ran.py", failures(repo, capsys))


def test_class_8_multi_line_assert_command_still_passes(repo: Path) -> None:
    """Edge: the script name and --require-pass on different continued lines count."""

    def change(jobs: dict[str, YamlValue]) -> None:
        step_of(jobs, "smoke-pi")["run"] = (
            "# check the report\n"
            "python -I trusted-base/scripts/validation/assert_smoke_ran.py \\\n"
            "  --smoke-substr x \\\n"
            "  --require-pass t\n"
        )

    mutate(repo, change)
    expect_exit(repo, EXIT_OK)
