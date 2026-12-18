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
