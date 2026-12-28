"""Stricter schema v1 rules: dependency URLs, window order, rate parsing, references."""

from __future__ import annotations

import re
import runpy
import sys

import pytest

from tests.lib.expectations import expect, expect_equal
from tests.skills.friction.friction_bodies import UNMEASURED_COST, build
from tests.skills.friction.skill_modules import SCRIPTS_DIR, validate_issue


def _errors(body: str) -> list[str]:
    result = validate_issue.validate(body)
    expect(not result.valid, f"body should be invalid: {body!r}")
    return result.errors


def _has_error(errors: list[str], pattern: str) -> bool:
    return any(re.search(pattern, error) for error in errors)


@pytest.mark.parametrize(
    "line",
    [
        "Blocked by https://github.com/acme/widgets/issues/123",
        "- depends on https://github.com/acme/widgets/issues/9 first",
        "Blocking http://ghe.example.com/o/r/pull/45",
        "* Blocks https://github.com/acme/widgets/issues/7.",
    ],
)
def test_a_dependency_written_as_an_issue_url_is_a_prose_blocker(line: str) -> None:
    errors = _errors(build(extra=f"{line}\n"))
    expect(_has_error(errors, "recorded as prose"), str(errors))


@pytest.mark.parametrize(
    "line",
    [
        "Blocked by nothing.",
        "Blocked by the weather, see https://example.com/status",
        "See https://github.com/acme/widgets/issues/123 for context",
        "Depends on local config.",
    ],
)
def test_prose_with_no_issue_reference_is_not_a_blocker(line: str) -> None:
    expect_equal(validate_issue.validate(build(extra=f"{line}\n")).errors, [])


def _window(text: str) -> str:
    return build(header=f"Friction class: `timeout`. Source: `ci-runs`.\nScan window: {text}.\n")


@pytest.mark.parametrize(
    "window",
    [
        "2026-12-08 to 2026-12-01",
        "2026-12-08T00:00:00Z to 2026-12-01T00:00:00Z",
        "2026-12-01T10:00:00Z to 2026-12-01T09:59:59Z",
        "2026-12-01T00:00:00+05:00 to 2026-11-30T18:00:00Z",
        "2026-12-01 to 2026-11-30T23:59:59Z",
    ],
)
def test_a_scan_window_that_ends_before_it_starts_is_refused(window: str) -> None:
    errors = _errors(_window(window))
    expect(_has_error(errors, "Scan window ends before it starts"), str(errors))


@pytest.mark.parametrize(
    "window",
    [
        "2026-12-01 to 2026-12-08",
        "2026-12-01T00:00:00Z to 2026-12-08T00:00:00Z",
        "2026-12-01 to 2026-12-01",
        "2026-12-01T00:00:00Z to 2026-12-01T00:00:00Z",
        "2026-12-01T00:00:00+05:00 to 2026-12-01T00:00:00Z",
        "2026-12-01 to 2026-12-01T00:00:01Z",
    ],
)
def test_ordered_and_equal_scan_windows_stay_valid(window: str) -> None:
    expect_equal(validate_issue.validate(_window(window)).errors, [])


def test_an_unparsable_endpoint_is_not_also_called_misordered() -> None:
    errors = _errors(_window("later to 2026-12-01"))
    expect(not _has_error(errors, "ends before"), str(errors))


HUGE = "9" * 5000


def _rate_body(rate: str, failed: str = "1", total: str = "1") -> str:
    evidence = (
        f"## Evidence\n\n- failed_runs: {failed}\n- total_runs: {total}\n- failure_rate: {rate}\n"
        "- run: https://github.com/example/repo/actions/runs/1\n"
    )
    return build(evidence=evidence)


@pytest.mark.parametrize(
    "rate",
    [
        f"1/1 ({HUGE}%)",
        f"1/1 ({HUGE}.5%)",
        f"{HUGE}/1 (100%)",
        f"1/{HUGE} (100%)",
        f"{HUGE}/{HUGE} ({HUGE}%)",
    ],
)
def test_an_oversized_rate_number_is_a_validation_error_not_an_exception(rate: str) -> None:
    errors = _errors(_rate_body(rate))
    expect(_has_error(errors, "failure_rate"), str(errors)[:200])


def test_an_oversized_count_is_still_a_validation_error() -> None:
    errors = _errors(_rate_body("1/1 (100%)", failed=HUGE, total=HUGE))
    expect(_has_error(errors, "must be integers"), str(errors)[:200])


def test_the_cli_prints_a_verdict_for_an_oversized_rate(capsys: pytest.CaptureFixture[str]) -> None:
    result = validate_issue.validate(_rate_body(f"1/1 ({HUGE}%)"))
    expect(not result.valid, "the body should be invalid")
    expect_equal(capsys.readouterr().out, "")


@pytest.mark.parametrize("rate", ["1/1 (100%)", "1/2 (50%)", "1/3 (33.3%)"])
def test_rounding_of_parsed_rates_is_unchanged(rate: str) -> None:
    failed, total = rate.split(" ", maxsplit=1)[0].split("/")
    expect_equal(validate_issue.validate(_rate_body(rate, failed, total)).errors, [])


def _evidence(extra_line: str) -> str:
    counts = "- failed_runs: 1\n- total_runs: 2\n- failure_rate: 1/2 (50%)\n"
    return build(evidence=f"## Evidence\n\n{counts}{extra_line}\n")


@pytest.mark.parametrize("line", ["- x: y", "- note: it failed", "- some words here", "- 12: 34"])
def test_an_evidence_line_that_is_not_a_reference_does_not_count(line: str) -> None:
    errors = _errors(_evidence(line))
    expect(_has_error(errors, "at least one more line"), str(errors))


@pytest.mark.parametrize(
    "line",
    [
        "- run: https://github.com/example/repo/actions/runs/1",
        "- see https://example.com/trace/9f3",
        "- Record ids: `s1`, `s2`",
        "- touched `src/claude/skills/friction/scripts/validate_issue.py`",
        "- Audit at `9b0da792a1` (origin/main)",
        "- first seen in 9b0da792a1c",
        "- #8184 is the earlier report",
        "- trace: abc123",
        "- Trace ID: 4bf92f3577b34da6",
        "- run id: 9981",
    ],
)
def test_an_evidence_line_with_a_reference_counts(line: str) -> None:
    expect_equal(validate_issue.validate(_evidence(line)).errors, [])


def test_a_reference_beside_free_notes_stays_valid() -> None:
    body = _evidence("- note: it failed twice\n- run: https://github.com/example/repo/runs/1")
    expect_equal(validate_issue.validate(body).errors, [])


@pytest.mark.parametrize(
    "line",
    ["- note: v#1.2", "- ratio 5#6", "- word abcdef", "- word defaced", "- id: abc-123x"],
)
def test_a_near_miss_is_not_a_reference(line: str) -> None:
    errors = _errors(_evidence(line))
    expect(_has_error(errors, "at least one more line"), str(errors))


@pytest.mark.parametrize(
    "extra",
    [
        "<!-- friction-key: a --> <!-- state: blocked -->\n",
        "<!-- friction-key: a --><!-- attempt 2 -->\n",
        "<!-- source:human --> <!-- friction-key: a --> <!-- blocked: 3 -->\n",
        "<!-- friction-key: a\nstate: blocked -->\n",
        "<!-- friction-key: a-state\n",
    ],
)
def test_an_identity_comment_does_not_hide_a_state_comment_beside_it(extra: str) -> None:
    errors = _errors(build(extra=extra))
    expect(_has_error(errors, "HTML comment holds a state word"), str(errors))


@pytest.mark.parametrize(
    "extra",
    [
        "<!-- friction-key: hub:error:502:codex:bad-gateway -->\n",
        "<!-- friction-key: state-attempt-blocked-1 -->\n",
        "  <!--friction-key: blocked-by-state-attempt-->  \n",
        "<!-- friction-key: a --> <!-- source:human -->\n",
    ],
)
def test_a_lone_identity_comment_passes_even_with_a_state_word_in_its_key(extra: str) -> None:
    expect_equal(validate_issue.validate(build(extra=extra)).errors, [])


def _target(text: str) -> str:
    return build(fix_target=f"## Fix target\n\n{text}\n")


@pytest.mark.parametrize(
    "text",
    [
        "codebase: scripts/a.py\nskill files: skills/example/SKILL.md",
        "codebase: scripts/a.py\n\nmodel routing: use the cheaper model",
        "codebase: scripts/a.py\n- skill files: skills/example/SKILL.md",
        "codebase: scripts/a.py\n* factory definition: the loop",
        "codebase: scripts/a.py\ncodebase: scripts/b.py",
    ],
)
def test_a_second_fix_target_is_refused(text: str) -> None:
    errors = _errors(_target(text))
    expect(_has_error(errors, "more than one target"), str(errors))


def test_a_second_fix_target_under_a_repeated_heading_is_refused() -> None:
    body = build(fix_target="## Fix target\n\ncodebase: scripts/a.py\n\n")
    body += "## Fix target\n\nskill files: skills/example/SKILL.md\n"
    errors = _errors(body)
    expect(_has_error(errors, "more than one target"), str(errors))


@pytest.mark.parametrize(
    "text",
    [
        "codebase: scripts/a.py",
        "codebase: scripts/a.py\nSee the Evidence section for the failing run.",
        "codebase: scripts/a.py\n\nThe codebase: part is the fix, not a second target.",
        "environment and runner config: .github/workflows/ci.yml\nskill files are untouched",
    ],
)
def test_one_fix_target_with_unrelated_lines_stays_valid(text: str) -> None:
    expect_equal(validate_issue.validate(_target(text)).errors, [])


def test_the_first_line_still_has_to_be_a_target() -> None:
    errors = _errors(_target("see below\ncodebase: scripts/a.py"))
    expect(_has_error(errors, "Fix target must be"), str(errors))


@pytest.mark.parametrize(
    ("failed", "total"),
    [("+7", "7"), ("7", "0_7"), ("7", "1_000"), ("7", " 7"), ("7", "7.0"), ("7", "1" + "0" * 25)],
)
def test_counts_must_be_plain_digits_the_factory_can_read(failed: str, total: str) -> None:
    evidence = (
        "## Evidence\n\n"
        f"- failed_runs: {failed}\n"
        f"- total_runs: {total}\n"
        "- failure_rate: 7/7 (100%)\n"
        "- trace: abc123\n"
    )
    errors = _errors(build(evidence=evidence))
    expect(_has_error(errors, "in plain digits"), str(errors))


def _count_evidence(total: str) -> str:
    return (
        "## Evidence\n\n"
        "- failed_runs: 1\n"
        f"- total_runs: {total}\n"
        f"- failure_rate: 1/{total} (0%)\n"
        "- trace: abc123\n"
    )


def test_the_largest_count_the_factory_reads_passes() -> None:
    body = build(evidence=_count_evidence("1000000000"))
    expect_equal(validate_issue.validate(body).errors, [])


@pytest.mark.parametrize("total", ["1000000001", "1" + "0" * 24])
def test_a_count_above_the_factory_maximum_is_refused(total: str) -> None:
    errors = _errors(build(evidence=_count_evidence(total)))
    expect(
        _has_error(errors, "total_runs must be greater than 0 and at most 1000000000"), str(errors)
    )


def test_a_tab_inside_an_unmeasured_reason_passes() -> None:
    lines = "- cost: unmeasured\n- Reason: a\tb\n- Closing measurement: a week of runs\n"
    body = build(cost=f"## Measured cost\n\n{lines}")
    expect_equal(validate_issue.validate(body).errors, [])


def _cost(*values: str) -> str:
    lines = "".join(f"- {value} retries (measured, one week)\n" for value in values)
    return build(cost=f"## Measured cost\n\n{lines}")


def test_the_largest_cost_the_factory_reads_passes() -> None:
    expect_equal(validate_issue.validate(_cost("1,000,000,000,000")).errors, [])


def test_a_cost_with_no_unit_the_loop_counts_is_refused() -> None:
    errors = _errors(_cost("4").replace("retries", "dollars"))
    expect(_has_error(errors, "unit the factory loop counts: .*retries"), str(errors))


def test_another_unit_can_stand_beside_one_the_loop_counts() -> None:
    body = _cost("4", "5").replace("5 retries", "5 dollars")
    expect_equal(validate_issue.validate(body).errors, [])


@pytest.mark.parametrize("values", [("1000000000001",), ("900000000000", "900000000000")])
def test_a_cost_that_adds_up_above_the_factory_maximum_is_refused(values: tuple[str, ...]) -> None:
    errors = _errors(_cost(*values))
    expect(_has_error(errors, "adds up to more than 1000000000000"), str(errors))


def test_a_cost_with_more_digits_than_the_schema_reads_is_refused() -> None:
    errors = _errors(_cost("1" * 42))
    expect(_has_error(errors, "unrecognized cost line"), str(errors))


@pytest.mark.parametrize("line", ["- Reason", "- Closing measurement"])
def test_an_unmeasured_line_indented_as_code_is_refused(line: str) -> None:
    errors = _errors(build(cost=UNMEASURED_COST.replace(line, f"    {line}")))
    expect(_has_error(errors, "must be exactly three lines"), str(errors))


def test_a_friction_finding_block_is_refused() -> None:
    block = '```friction-finding\n{"failed_runs": 99}\n```\n'
    errors = _errors(build(extra=block))
    expect(_has_error(errors, "remove the friction-finding block"), str(errors))


def test_loading_the_validator_by_path_leaves_sys_path_unchanged() -> None:
    # The friction judge loads it with runpy, which does not add its directory.
    before = list(sys.path)
    namespace = runpy.run_path(str(SCRIPTS_DIR / "validate_issue.py"))
    expect_equal(sys.path, before)
    expect_equal(namespace["validate"](build()).errors, [])
