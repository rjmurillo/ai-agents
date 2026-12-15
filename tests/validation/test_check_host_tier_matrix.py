"""Guards for the host tier matrix gate.

Coverage:

- positive: a synthetic repo whose docs and workflow agree passes with the
  examined counts; row order and extra columns do not matter; tier text is
  case-insensitive; a row may name two jobs.
- negative: one test per violation class 1 to 10 asserts exit 1 and that the
  message names the offender.
- edge: a table inside a code fence is ignored; a missing workflow, doc, or
  preset, and a workflow without ``jobs``, are config errors (exit 2).
- wiring: ``pre_pr_sequence`` registers the gate and runs the validator.
- corpus: the real repository passes.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]

_VALIDATION_DIR = REPO_ROOT / "scripts" / "validation"
if str(_VALIDATION_DIR) not in sys.path:
    sys.path.insert(0, str(_VALIDATION_DIR))

import check_host_tier_matrix as gate
import smoke_result

README = "README.md"
GUIDE = "docs/training/install-on-every-host.md"

_PRESET = (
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

_TABLE = (
    "| Host | Tier | CI job |\n"
    "| --- | --- | --- |\n"
    "| Codex | Verified | `smoke-codex` |\n"
    "| Pi | reduced surface | `smoke-pi` |\n"
    "| Cursor | experimental | None |\n"
)


def _leg(extra_step: dict[str, object] | None = None) -> dict[str, object]:
    steps: list[dict[str, object]] = [
        {
            "if": "always()",
            "run": "python -I trusted-base/scripts/validation/assert_smoke_ran.py --require-pass t",
        }
    ]
    if extra_step:
        steps.append(extra_step)
    return {"runs-on": "ubuntu-latest", "steps": steps}


def _workflow() -> dict[str, object]:
    return {
        "jobs": {
            "changes": {"steps": []},
            "smoke-codex": _leg(),
            "smoke-pi": _leg(),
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


def _write(repo: Path, rel: str, text: str) -> None:
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _write_workflow(repo: Path, data: dict[str, object]) -> None:
    _write(repo, gate.WORKFLOW, yaml.safe_dump(data))


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setitem(smoke_result.PRESETS, gate.PRESET_NAME, _PRESET)
    _write_workflow(tmp_path, _workflow())
    _write(tmp_path, README, "# Readme\n\n" + _TABLE)
    _write(tmp_path, GUIDE, "# Guide\n\n" + _TABLE)
    return tmp_path


def _failures(repo: Path, capsys: pytest.CaptureFixture[str]) -> str:
    assert gate.main([str(repo)]) == 1
    return capsys.readouterr().err


def _mutate(repo: Path, change: Callable[[dict[str, Any]], None]) -> None:
    data = yaml.safe_load((repo / gate.WORKFLOW).read_text(encoding="utf-8"))
    change(data["jobs"])
    _write_workflow(repo, data)


def test_clean_repo_passes(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert gate.main([str(repo)]) == 0
    assert "3 hosts, 2 legs examined" in capsys.readouterr().out


def test_find_violations_returns_counts(repo: Path) -> None:
    assert gate.find_violations(repo) == ([], 3, 2)


def test_validate_returns_bool(repo: Path) -> None:
    assert gate.validate_host_tier_matrix(repo) is True
    (repo / README).unlink()
    assert gate.validate_host_tier_matrix(repo) is False


def test_rows_in_a_different_order_still_agree(repo: Path) -> None:
    reordered = (
        "| Host | Tier | CI job |\n| --- | --- | --- |\n"
        "| Cursor | experimental | None |\n"
        "| Pi | reduced surface | `smoke-pi` |\n"
        "| Codex | Verified | `smoke-codex` |\n"
    )
    _write(repo, GUIDE, reordered)
    assert gate.main([str(repo)]) == 0


def test_extra_columns_are_ignored(repo: Path) -> None:
    wide = (
        "| Host | Tier | CI job | Notes |\n| --- | --- | --- | --- |\n"
        "| Codex | verified | `smoke-codex` | a |\n"
        "| Pi | reduced surface | `smoke-pi` | b |\n"
        "| Cursor | experimental | None | c |\n"
    )
    _write(repo, README, wide)
    assert gate.main([str(repo)]) == 0


def test_tier_text_is_case_insensitive(repo: Path) -> None:
    _write(
        repo, README, _TABLE.replace("Verified", "VERIFIED").replace("experimental", "Experimental")
    )
    assert gate.main([str(repo)]) == 0


def test_a_row_may_name_two_jobs(repo: Path) -> None:
    both = _TABLE.replace("`smoke-codex` |", "`smoke-codex`, `smoke-pi` |")
    _write(repo, README, both)
    _write(repo, GUIDE, both)
    assert gate.main([str(repo)]) == 0


def test_table_inside_a_code_fence_is_ignored(repo: Path) -> None:
    fenced = "```markdown\n" + _TABLE + "```\n\n" + _TABLE
    _write(repo, README, fenced)
    assert gate.main([str(repo)]) == 0


def test_fenced_table_alone_counts_as_no_table(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _write(repo, README, "~~~\n" + _TABLE + "~~~\n")
    err = _failures(repo, capsys)
    assert f"{README}: no tier table" in err


def test_class_1_no_table(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _write(repo, README, "# Readme\n")
    assert f"{README}: no tier table" in _failures(repo, capsys)


def test_class_1_two_tables(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _write(repo, GUIDE, _TABLE + "\ntext\n\n" + _TABLE)
    assert f"{GUIDE}: 2 tier tables" in _failures(repo, capsys)


def test_class_2_unknown_tier(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _write(repo, README, _TABLE.replace("Verified", "Supported"))
    _write(repo, GUIDE, _TABLE.replace("Verified", "Supported"))
    err = _failures(repo, capsys)
    assert f"{README}: host 'Codex' has unknown tier 'Supported'" in err


def test_class_3_duplicate_host(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _write(repo, README, _TABLE + "| Pi | reduced surface | `smoke-pi` |\n")
    assert f"{README}: host 'Pi' appears more than once" in _failures(repo, capsys)


def test_class_4_verified_row_without_job(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    both = _TABLE.replace("`smoke-codex`", "None")
    _write(repo, README, both)
    _write(repo, GUIDE, both)
    assert "host 'Codex' is verified but names no CI job" in _failures(repo, capsys)


def test_class_4_reduced_surface_row_without_job(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    both = _TABLE.replace("`smoke-pi`", "None")
    _write(repo, README, both)
    _write(repo, GUIDE, both)
    assert "host 'Pi' is reduced surface but names no CI job" in _failures(repo, capsys)


def test_class_4_experimental_row_with_job(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    both = _TABLE.replace("| None |", "| `smoke-pi` |")
    _write(repo, README, both)
    _write(repo, GUIDE, both)
    assert "host 'Cursor' is experimental but names CI job(s) smoke-pi" in _failures(repo, capsys)


def test_class_5_unknown_job(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    both = _TABLE.replace("`smoke-pi`", "`smoke-ghost`")
    _write(repo, README, both)
    _write(repo, GUIDE, both)
    err = _failures(repo, capsys)
    assert "host 'Pi' names job 'smoke-ghost', which is not a smoke leg" in err


def test_class_5_result_job_is_not_a_leg(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    both = _TABLE.replace("`smoke-pi`", "`smoke-result`")
    _write(repo, README, both)
    _write(repo, GUIDE, both)
    assert "names job 'smoke-result'" in _failures(repo, capsys)


def test_class_6_leg_named_by_no_row_is_reported_per_doc(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    both = _TABLE.replace("| Pi | reduced surface | `smoke-pi` |\n", "")
    _write(repo, README, both)
    _write(repo, GUIDE, both)
    err = _failures(repo, capsys)
    assert f"{README}: smoke leg 'smoke-pi' is named by no row" in err
    assert f"{GUIDE}: smoke leg 'smoke-pi' is named by no row" in err


def test_class_7_host_sets_differ(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _write(repo, GUIDE, _TABLE + "| Zed | experimental | None |\n")
    assert f"host 'Zed' is in {GUIDE} but not in {README}" in _failures(repo, capsys)


def test_class_7_tier_differs(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _write(repo, GUIDE, _TABLE.replace("| Pi | reduced surface", "| Pi | verified"))
    assert "docs disagree on host 'Pi': tier 'reduced surface'" in _failures(repo, capsys)


def test_class_7_job_set_differs(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _write(repo, GUIDE, _TABLE.replace("`smoke-pi`", "`smoke-pi`, `smoke-codex`"))
    assert "docs disagree on host 'Pi': jobs" in _failures(repo, capsys)


def test_class_8_leg_without_require_pass(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    def change(jobs: dict[str, object]) -> None:
        jobs["smoke-pi"] = {"steps": [{"run": "python assert_smoke_ran.py"}]}

    _mutate(repo, change)
    assert "leg 'smoke-pi' has no step that runs assert_smoke_ran.py" in _failures(repo, capsys)


def test_class_8_leg_allowing_skip_marker(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    def change(jobs: dict[str, object]) -> None:
        jobs["smoke-codex"] = _leg({"run": "x --allow-skip-marker"})

    _mutate(repo, change)
    assert "leg 'smoke-codex' uses --allow-skip-marker" in _failures(repo, capsys)


def test_class_9_leg_with_environment(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    def change(jobs: dict[str, object]) -> None:
        jobs["smoke-pi"]["environment"] = "agent-claude"

    _mutate(repo, change)
    assert "leg 'smoke-pi' has an 'environment' key" in _failures(repo, capsys)


def test_class_9_leg_reading_a_secret(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    def change(jobs: dict[str, object]) -> None:
        jobs["smoke-codex"] = _leg({"env": {"TOKEN": "${{ secrets.TOKEN }}"}})

    _mutate(repo, change)
    assert "leg 'smoke-codex' uses secrets in an expression" in _failures(repo, capsys)


def test_class_10_leg_missing_from_needs(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    def change(jobs: dict[str, object]) -> None:
        jobs["smoke-result"]["needs"] = ["changes", "smoke-codex"]

    _mutate(repo, change)
    assert "leg 'smoke-pi' is missing from needs of 'smoke-result'" in _failures(repo, capsys)


def test_class_10_leg_result_not_passed_through_env(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def change(jobs: dict[str, object]) -> None:
        del jobs["smoke-result"]["steps"][0]["env"]["PI_RESULT"]

    _mutate(repo, change)
    assert "no env entry set to '${{ needs.smoke-pi.result }}'" in _failures(repo, capsys)


def test_class_10_env_name_not_a_preset_check(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def change(jobs: dict[str, object]) -> None:
        env = jobs["smoke-result"]["steps"][0]["env"]
        env["STRAY_RESULT"] = env.pop("PI_RESULT")

    _mutate(repo, change)
    err = _failures(repo, capsys)
    assert "env entry 'STRAY_RESULT' for leg 'smoke-pi' is not a check name" in err


def test_class_10_needs_may_be_a_single_string(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def change(jobs: dict[str, object]) -> None:
        jobs["smoke-result"]["needs"] = "smoke-codex"

    _mutate(repo, change)
    assert "leg 'smoke-pi' is missing from needs" in _failures(repo, capsys)


def test_class_8_assert_step_with_continue_on_error(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Negative: continue-on-error on the assert step lets a failed assertion pass."""

    def change(jobs: dict[str, Any]) -> None:
        jobs["smoke-pi"]["steps"][0]["continue-on-error"] = True

    _mutate(repo, change)
    err = _failures(repo, capsys)
    assert "leg 'smoke-pi' assert_smoke_ran.py step has continue-on-error" in err


@pytest.mark.parametrize("condition", [None, "success()", "always() && false"])
def test_class_8_assert_step_if_is_not_always(
    repo: Path, capsys: pytest.CaptureFixture[str], condition: str | None
) -> None:
    """Negative: an assert step that is not exactly if: always() can be skipped."""

    def change(jobs: dict[str, Any]) -> None:
        step = jobs["smoke-pi"]["steps"][0]
        if condition is None:
            del step["if"]
        else:
            step["if"] = condition

    _mutate(repo, change)
    err = _failures(repo, capsys)
    assert "leg 'smoke-pi' assert_smoke_ran.py step must have if: always()" in err


def test_class_8_job_with_continue_on_error(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Negative: job-level continue-on-error turns a red leg green for its dependents."""

    def change(jobs: dict[str, Any]) -> None:
        jobs["smoke-codex"]["continue-on-error"] = True

    _mutate(repo, change)
    assert "leg 'smoke-codex' has job-level continue-on-error" in _failures(repo, capsys)


def test_class_8_continue_on_error_false_is_allowed(repo: Path) -> None:
    """Edge: an explicit continue-on-error: false does not fail the gate."""

    def change(jobs: dict[str, Any]) -> None:
        jobs["smoke-codex"]["continue-on-error"] = False
        jobs["smoke-codex"]["steps"][0]["continue-on-error"] = False

    _mutate(repo, change)
    assert gate.main([str(repo)]) == 0


@pytest.mark.parametrize(
    "expression",
    [
        "${{ secrets.TOKEN }}",
        "${{ secrets['TOKEN'] }}",
        "${{ toJSON(secrets) }}",
        "${{ format('{0}', secrets.TOKEN) }}",
    ],
)
def test_class_9_secret_expression_forms(
    repo: Path, capsys: pytest.CaptureFixture[str], expression: str
) -> None:
    """Negative: every ${{ }} form that names secrets is a violation."""

    def change(jobs: dict[str, Any]) -> None:
        jobs["smoke-codex"] = _leg({"env": {"TOKEN": expression}})

    _mutate(repo, change)
    assert "leg 'smoke-codex' uses secrets in an expression" in _failures(repo, capsys)


def test_class_9_secret_in_job_level_env(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Negative: a secret in the job env, outside any step, is a violation."""

    def change(jobs: dict[str, Any]) -> None:
        jobs["smoke-pi"]["env"] = {"TOKEN": "${{ secrets.TOKEN }}"}

    _mutate(repo, change)
    assert "leg 'smoke-pi' uses secrets in an expression" in _failures(repo, capsys)


def test_class_9_secret_in_workflow_top_level_env(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Negative: a secret in the workflow top-level env reaches every leg."""
    data = yaml.safe_load((repo / gate.WORKFLOW).read_text(encoding="utf-8"))
    data["env"] = {"TOKEN": "${{ secrets.TOKEN }}"}
    _write_workflow(repo, data)
    assert "workflow-level env uses secrets in an expression" in _failures(repo, capsys)


def test_class_9_word_secrets_outside_an_expression_is_allowed(repo: Path) -> None:
    """Edge: plain text that says secrets, outside ${{ }}, is not a credential read."""

    def change(jobs: dict[str, Any]) -> None:
        jobs["smoke-codex"] = _leg({"run": "echo 'this leg reads no secrets'"})

    _mutate(repo, change)
    assert gate.main([str(repo)]) == 0


def test_class_10_preset_expects_a_value_other_than_success(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Negative: a preset entry that does not expect success cannot gate the leg."""
    preset = list(_PRESET)
    preset[preset.index("PI_RESULT") + 1] = "skipped"
    monkeypatch.setitem(smoke_result.PRESETS, gate.PRESET_NAME, tuple(preset))
    err = _failures(repo, capsys)
    assert "check 'PI_RESULT' for leg 'smoke-pi'" in err
    assert "expects 'skipped', not 'success'" in err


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

    def change(jobs: dict[str, Any]) -> None:
        jobs["smoke-result"]["steps"][0]["run"] = run

    _mutate(repo, change)
    err = _failures(repo, capsys)
    assert "'smoke-result' has no step that runs smoke_result.py with --preset" in err


def test_class_10_leg_without_the_smoke_prefix_is_still_checked(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Negative: a leg whose id lacks the smoke- prefix gets every leg check."""

    def change(jobs: dict[str, Any]) -> None:
        jobs["grok-smoke"] = {"steps": []}

    _mutate(repo, change)
    err = _failures(repo, capsys)
    assert "leg 'grok-smoke' is missing from needs of 'smoke-result'" in err
    assert "leg 'grok-smoke' has no step that runs assert_smoke_ran.py" in err
    assert "no env entry set to '${{ needs.grok-smoke.result }}'" in err


def test_authorize_job_is_not_a_leg(repo: Path) -> None:
    """Edge: changes, authorize, and smoke-result are the only non-leg jobs."""

    def change(jobs: dict[str, Any]) -> None:
        jobs["authorize"] = {"steps": []}

    _mutate(repo, change)
    assert gate.find_violations(repo) == ([], 3, 2)


def test_missing_result_job_is_a_violation(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _mutate(repo, lambda jobs: jobs.pop("smoke-result"))
    assert "job 'smoke-result' is missing" in _failures(repo, capsys)


def test_zero_legs_is_a_violation(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(smoke_result.PRESETS, gate.PRESET_NAME, _PRESET)
    _write_workflow(tmp_path, {"jobs": {"smoke-result": {"needs": [], "steps": []}}})
    _write(tmp_path, README, "# none\n")
    _write(tmp_path, GUIDE, "# none\n")
    err = _failures(tmp_path, capsys)
    assert "no smoke legs" in err
    assert "no hosts found" in err


def test_workflow_missing_is_a_config_error(repo: Path) -> None:
    (repo / gate.WORKFLOW).unlink()
    assert gate.main([str(repo)]) == 2


def test_workflow_without_jobs_mapping_is_a_config_error(repo: Path) -> None:
    _write(repo, gate.WORKFLOW, "name: x\n")
    assert gate.main([str(repo)]) == 2


def test_workflow_that_is_a_list_is_a_config_error(repo: Path) -> None:
    _write(repo, gate.WORKFLOW, "- a\n- b\n")
    assert gate.main([str(repo)]) == 2


def test_invalid_yaml_is_a_config_error(repo: Path) -> None:
    _write(repo, gate.WORKFLOW, "jobs: [unclosed\n")
    assert gate.main([str(repo)]) == 2


def test_missing_doc_is_a_config_error(repo: Path) -> None:
    (repo / GUIDE).unlink()
    assert gate.main([str(repo)]) == 2


def test_missing_preset_is_a_config_error(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delitem(smoke_result.PRESETS, gate.PRESET_NAME)
    assert gate.main([str(repo)]) == 2


def test_preset_import_failure_is_a_config_error(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Negative: a smoke_result module that cannot import exits 2 with a stderr message."""
    monkeypatch.setitem(sys.modules, "smoke_result", None)
    assert gate.main([str(repo)]) == 2
    assert "cannot import PRESETS" in capsys.readouterr().err


def test_preset_source_with_a_syntax_error_is_a_config_error(
    repo: Path,
    tmp_path_factory: pytest.TempPathFactory,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Negative: a broken smoke_result.py exits 2 with a stderr message, not a traceback."""
    broken = tmp_path_factory.mktemp("broken_preset")
    (broken / "smoke_result.py").write_text("def (:\n", encoding="utf-8")
    monkeypatch.delitem(sys.modules, "smoke_result")
    monkeypatch.syspath_prepend(str(broken))
    assert gate.main([str(repo)]) == 2
    assert "cannot import PRESETS" in capsys.readouterr().err


def test_invalid_root_is_a_config_error(tmp_path: Path) -> None:
    assert gate.main([str(tmp_path / "nope")]) == 2


def test_importable_as_a_package_module() -> None:
    from scripts.validation import check_host_tier_matrix as packaged

    assert packaged.find_violations is not None


def test_pre_pr_sequence_registers_the_gate(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import pre_pr_sequence

    names = [row.name for row in pre_pr_sequence._SEQUENCE]
    assert names.index("Host Tier Matrix") == names.index("Host Marketplaces") + 1
    row = next(row for row in pre_pr_sequence._SEQUENCE if row.name == "Host Tier Matrix")
    seen: list[Path] = []
    monkeypatch.setattr(
        pre_pr_sequence, "validate_host_tier_matrix", lambda root: seen.append(root) or True
    )
    assert row.run(repo, SimpleNamespace()) is True
    assert seen == [repo]


def test_repository_matrix_matches_the_workflow(capsys: pytest.CaptureFixture[str]) -> None:
    code = gate.main([str(REPO_ROOT)])
    captured = capsys.readouterr()
    assert code == 0, captured.err
