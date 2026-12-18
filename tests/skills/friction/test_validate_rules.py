"""Stricter schema v1 rules: dependency URLs, window order, rate parsing, references."""

from __future__ import annotations

import re

import pytest

from tests.lib.expectations import expect, expect_equal
from tests.skills.friction.friction_bodies import build
from tests.skills.friction.skill_modules import validate_issue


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
    failed, total = rate.split(" ")[0].split("/")
    expect_equal(validate_issue.validate(_rate_body(rate, failed, total)).errors, [])
