"""Gate eval for friction schema v1: one conforming body per cost form, one failure per rule."""

from __future__ import annotations

import io
import json
import re
from typing import TYPE_CHECKING

import pytest

from tests.lib.expectations import expect, expect_equal
from tests.skills.friction.friction_bodies import (
    EVIDENCE,
    FIX_TARGET,
    HEADER,
    ISSUE_8207,
    MEASURED_COST,
    ROOT_CAUSE,
    UNMEASURED_COST,
    UNMEASURED_EVIDENCE,
    VALID_MEASURED,
    VALID_UNMEASURED,
    build,
)
from tests.skills.friction.skill_modules import validate_issue

if TYPE_CHECKING:
    from pathlib import Path


RUN_LINE = "- run: https://github.com/example/repo/actions/runs/1"


def _errors(body: str) -> list[str]:
    result = validate_issue.validate(body)
    expect(not result.valid, f"body should be invalid: {body!r}")
    return result.errors


def _has_error(errors: list[str], pattern: str) -> bool:
    return any(re.search(pattern, error) for error in errors)


def test_measured_body_passes_with_friction_label() -> None:
    result = validate_issue.validate(VALID_MEASURED)
    expect_equal(result.errors, [])
    expect(result.valid, "body should be valid")
    expect(not result.unmeasured, "cost is measured")
    expect_equal(result.labels, ["friction"])


def test_unmeasured_body_passes_with_unmeasured_label() -> None:
    result = validate_issue.validate(VALID_UNMEASURED)
    expect_equal(result.errors, [])
    expect(result.unmeasured, "cost is unmeasured")
    expect_equal(result.labels, ["friction", "friction:unmeasured"])


def test_unmeasured_cost_allows_numeric_counts() -> None:
    result = validate_issue.validate(build(cost=UNMEASURED_COST))
    expect_equal(result.errors, [])
    expect_equal(result.labels, ["friction", "friction:unmeasured"])


def test_identity_line_and_extra_sections_are_accepted() -> None:
    extra = (
        "## Scorer verdict\n\nkeep\n\n<!-- friction-key: state-attempt-blocked-1 -->\n\nfooter\n"
    )
    result = validate_issue.validate(build(extra=extra))
    expect_equal(result.errors, [])


@pytest.mark.parametrize(
    ("body", "pattern"),
    [
        (build(cost=""), r"missing section: ## Measured cost"),
        (build(evidence=""), r"missing section: ## Evidence"),
        (build(root_cause=""), r"missing section: ## Suspected root cause"),
        (build(fix_target=""), r"missing section: ## Fix target"),
        (build(header=""), r"Friction class"),
        (build(header="Friction class: `x`. Source: `y`.\n"), r"Scan window"),
    ],
)
def test_missing_part_names_the_part(body: str, pattern: str) -> None:
    expect(_has_error(_errors(body), pattern), f"no error matched {pattern}")


def test_cost_line_without_measured_or_estimated_fails() -> None:
    cost = "## Measured cost\n\n- 40 tokens (observed, last week)\n"
    expect(_has_error(_errors(build(cost=cost)), "measured or estimated"), "wrong error")


def test_cost_section_with_no_cost_line_fails() -> None:
    expect(
        _has_error(_errors(build(cost="## Measured cost\n\nnothing here\n")), "no '- <number>"),
        "wrong error",
    )


def test_unrecognized_cost_bullet_fails() -> None:
    cost = MEASURED_COST + "- free text bullet\n"
    expect(_has_error(_errors(build(cost=cost)), "unrecognized cost line"), "wrong error")


def test_failed_runs_missing_fails() -> None:
    evidence = EVIDENCE.replace("- failed_runs: 7\n", "")
    expect(
        _has_error(_errors(build(evidence=evidence)), "missing evidence line: - failed_runs"),
        "wrong error",
    )


def test_failure_rate_mismatch_fails() -> None:
    evidence = EVIDENCE.replace("failed_runs: 7", "failed_runs: 6")
    expect(
        _has_error(_errors(build(evidence=evidence)), r"7/7 does not match failed_runs 6"),
        "wrong error",
    )


def test_failed_greater_than_total_fails() -> None:
    evidence = EVIDENCE.replace("failed_runs: 7", "failed_runs: 9").replace(
        "7/7 (100%)", "9/7 (129%)"
    )
    expect(_has_error(_errors(build(evidence=evidence)), "greater than total_runs"), "wrong error")


def test_zero_total_fails() -> None:
    evidence = (
        "## Evidence\n\n- failed_runs: 0\n- total_runs: 0\n- failure_rate: 0/0 (0%)\n"
        + RUN_LINE
        + "\n"
    )
    expect(
        _has_error(_errors(build(evidence=evidence)), "total_runs must be greater than 0"),
        "wrong error",
    )


@pytest.mark.parametrize("pct", ["33%", "33.3%"])
def test_failure_rate_accepts_zero_or_one_decimal(pct: str) -> None:
    evidence = (
        "## Evidence\n\n- failed_runs: 1\n- total_runs: 3\n"
        f"- failure_rate: 1/3 ({pct})\n{RUN_LINE}\n"
    )
    expect_equal(validate_issue.validate(build(evidence=evidence)).errors, [])


@pytest.mark.parametrize("pct", ["34%", "50%", "33.4%", "33.5%"])
def test_failure_rate_rejects_wrong_pct(pct: str) -> None:
    evidence = (
        "## Evidence\n\n- failed_runs: 1\n- total_runs: 3\n"
        f"- failure_rate: 1/3 ({pct})\n{RUN_LINE}\n"
    )
    expect(_has_error(_errors(build(evidence=evidence)), "is not round"), "wrong error")


def test_failure_rate_half_accepts_either_tie_direction() -> None:
    for pct in ("12%", "13%"):
        evidence = (
            "## Evidence\n\n- failed_runs: 1\n- total_runs: 8\n"
            f"- failure_rate: 1/8 ({pct})\n{RUN_LINE}\n"
        )
        expect_equal(validate_issue.validate(build(evidence=evidence)).errors, [])


def test_completed_runs_is_a_read_alias_for_total_runs() -> None:
    alias = EVIDENCE.replace("total_runs:", "completed_runs:")
    expect_equal(validate_issue.validate(build(evidence=alias)).errors, [])
    bad = alias.replace("failed_runs: 7", "failed_runs: 6")
    expect(
        _has_error(_errors(build(evidence=bad)), "does not match failed_runs 6"),
        "alias not checked",
    )


def test_completed_runs_is_ignored_when_total_runs_is_present() -> None:
    both = EVIDENCE + "- completed_runs: 99\n"
    expect_equal(validate_issue.validate(build(evidence=both)).errors, [])


def test_malformed_failure_rate_fails() -> None:
    evidence = EVIDENCE.replace("7/7 (100%)", "all of them")
    expect(
        _has_error(_errors(build(evidence=evidence)), "failure_rate must look like"), "wrong error"
    )


def test_non_integer_counts_fail() -> None:
    evidence = EVIDENCE.replace("failed_runs: 7", "failed_runs: many")
    expect(_has_error(_errors(build(evidence=evidence)), "must be integers"), "wrong error")


def test_unmeasured_counts_with_measured_cost_fail() -> None:
    errors = _errors(build(evidence=UNMEASURED_EVIDENCE))
    expect(_has_error(errors, "need 'cost: unmeasured'"), "wrong error")


def test_partly_unmeasured_counts_fail() -> None:
    evidence = EVIDENCE.replace("total_runs: 7", "total_runs: unmeasured")
    expect(
        _has_error(
            _errors(build(cost=UNMEASURED_COST, evidence=evidence)), "all three unmeasured or none"
        ),
        "e",
    )


def test_evidence_needs_a_link_line() -> None:
    evidence = "## Evidence\n\n- failed_runs: 7\n- total_runs: 7\n- failure_rate: 7/7 (100%)\n"
    expect(_has_error(_errors(build(evidence=evidence)), "at least one more line"), "wrong error")


def test_unmeasured_cost_missing_closing_measurement_fails() -> None:
    cost = UNMEASURED_COST.replace(
        "- Closing measurement: sum billed minutes per failed run for 7 days\n", ""
    )
    expect(_has_error(_errors(build(cost=cost)), "exactly three lines"), "wrong error")


def test_unmeasured_cost_with_extra_line_fails() -> None:
    cost = UNMEASURED_COST + "- note: extra\n"
    expect(_has_error(_errors(build(cost=cost)), "exactly three lines"), "wrong error")


def test_unmeasured_mixed_with_number_line_fails() -> None:
    cost = UNMEASURED_COST + "- 5 tokens (measured, last week)\n"
    expect(_has_error(_errors(build(cost=cost)), "mixes number lines"), "wrong error")


def test_empty_root_cause_fails() -> None:
    expect(
        _has_error(_errors(build(root_cause="## Suspected root cause\n\n")), "is empty"),
        "wrong error",
    )


@pytest.mark.parametrize(
    "target",
    ["", "somewhere: x", "codebase", "codebase: ", "Codebase: x"],
)
def test_bad_fix_target_fails(target: str) -> None:
    errors = _errors(build(fix_target=f"## Fix target\n\n{target}\n"))
    expect(_has_error(errors, "Fix target must be"), "wrong error")


@pytest.mark.parametrize("target", list(validate_issue.FIX_TARGETS))
def test_each_fix_target_is_accepted(target: str) -> None:
    result = validate_issue.validate(build(fix_target=f"## Fix target\n\n{target}: detail\n"))
    expect_equal(result.errors, [])


@pytest.mark.parametrize(
    "line",
    [
        "Blocked by #123",
        "- depends on #4",
        "* Blocking #9",
        "  blocks #1 and #2",
        "- BLOCKED BY foo, see #77",
    ],
)
def test_prose_blocker_line_fails(line: str) -> None:
    errors = _errors(build(extra=f"{line}\n"))
    expect(
        _has_error(errors, r"use the native relationship \(--blocked-by\) or a label"),
        "wrong error",
    )


@pytest.mark.parametrize(
    "line",
    [
        "<!-- blocked: 123 -->",
        "<!-- attempt 2 -->",
        "<!-- State: open -->",
        "text <!-- state --> text",
    ],
)
def test_html_state_comment_fails(line: str) -> None:
    errors = _errors(build(extra=f"{line}\n"))
    expect(_has_error(errors, "HTML comment holds a state word"), "wrong error")


def test_prose_without_issue_number_is_not_a_blocker_line() -> None:
    expect_equal(validate_issue.validate(build(extra="Blocked by nothing.\n")).errors, [])


def test_source_marker_comment_is_accepted() -> None:
    expect_equal(validate_issue.validate(build(extra="<!-- source:human -->\n")).errors, [])


def test_real_malformed_filing_8207_fails() -> None:
    errors = _errors(ISSUE_8207)
    for pattern in (
        "Measured cost",
        "Evidence",
        "Suspected root cause",
        "Fix target",
        "Scan window",
    ):
        expect(_has_error(errors, pattern), f"8207 did not fail on {pattern}")


def test_step0_block_appended_by_new_issue_still_validates() -> None:
    step0 = "## Step 0\n\n### Q3\n\nAgents repeat the cost.\n\n### Q5\n\nThe Evidence section.\n"
    expect_equal(validate_issue.validate(VALID_MEASURED.rstrip() + "\n\n" + step0).errors, [])
    expect_equal(
        validate_issue.validate(
            VALID_MEASURED.rstrip() + "\n\n" + step0 + "\n<!-- source:human -->\n"
        ).errors,
        [],
    )


def test_header_parts_are_required_in_exact_shape() -> None:
    expect(HEADER in VALID_MEASURED, "fixture header missing")
    expect(ROOT_CAUSE in VALID_MEASURED and FIX_TARGET in VALID_MEASURED, "fixture parts missing")


def _write(tmp_path: Path, body: str) -> str:
    path = tmp_path / "body.md"
    path.write_text(body, encoding="utf-8")
    return str(path)


def test_cli_valid_body_exits_zero_and_prints_json(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = validate_issue.main(["--body-file", _write(tmp_path, VALID_UNMEASURED)])
    payload = json.loads(capsys.readouterr().out)
    expect_equal(code, 0)
    expect_equal(payload["labels"], ["friction", "friction:unmeasured"])
    expect(payload["valid"], "valid flag")


def test_cli_invalid_body_exits_one(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = validate_issue.main(["--body-file", _write(tmp_path, ISSUE_8207)])
    payload = json.loads(capsys.readouterr().out)
    expect_equal(code, 1)
    expect(not payload["valid"], "valid flag")


def test_cli_reads_stdin(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO(VALID_MEASURED))
    expect_equal(validate_issue.main(["--body-file", "-"]), 0)
    expect(json.loads(capsys.readouterr().out)["valid"], "valid flag")


def test_cli_missing_file_is_usage_error(tmp_path: Path) -> None:
    expect_equal(validate_issue.main(["--body-file", str(tmp_path / "absent.md")]), 2)


def test_cli_missing_argument_is_usage_error() -> None:
    expect_equal(validate_issue.main([]), 2)


REPEATED_COUNT_LINES = {
    "failed_runs": "- failed_runs: 7\n",
    "total_runs": "- total_runs: 7\n",
    "completed_runs": "- completed_runs: 7\n- completed_runs: 7\n",
    "failure_rate": "- failure_rate: 7/7 (100%)\n",
}


@pytest.mark.parametrize("name", list(REPEATED_COUNT_LINES))
def test_evidence_that_repeats_a_count_key_is_refused(name: str) -> None:
    errors = _errors(build(evidence=EVIDENCE + REPEATED_COUNT_LINES[name]))
    expect(_has_error(errors, rf"Evidence repeats {name} \(2 lines\)"), f"errors: {errors}")


def test_evidence_with_each_count_key_once_is_valid() -> None:
    expect(validate_issue.validate(build(evidence=EVIDENCE + "- completed_runs: 7\n")).valid, "x")


def test_a_repeated_unmeasured_cost_triple_is_refused() -> None:
    errors = _errors(
        build(
            cost=UNMEASURED_COST + UNMEASURED_COST.split("\n\n", 1)[1], evidence=UNMEASURED_EVIDENCE
        )
    )
    expect(_has_error(errors, r"Measured cost repeats a line, line repeated 2 times"), str(errors))


@pytest.mark.parametrize(
    ("section", "line"),
    [
        ("cost", "* 12 retries (estimated, two per failed run)"),
        ("evidence", "* failed_runs: 7"),
        ("evidence", "* failure_rate: 7/7 (100%)"),
    ],
)
def test_a_required_line_with_an_asterisk_bullet_is_refused(section: str, line: str) -> None:
    source = {"cost": MEASURED_COST, "evidence": EVIDENCE}[section]
    first = source.splitlines()[2]
    errors = _errors(build(**{section: source.replace(first, line, 1)}))
    expect(_has_error(errors, r"use '- ' bullets, not '\* '"), f"errors: {errors}")


def test_an_asterisk_unmeasured_triple_is_refused_with_the_bullet_error() -> None:
    cost = UNMEASURED_COST.replace("- ", "* ")
    errors = _errors(build(cost=cost, evidence=UNMEASURED_EVIDENCE))
    expect(_has_error(errors, r"use '- ' bullets"), f"errors: {errors}")


def test_an_asterisk_note_in_evidence_is_not_a_required_line() -> None:
    body = build(evidence=EVIDENCE + "* a note\n")
    expect(validate_issue.validate(body).valid, "an optional line was refused")


def test_crlf_line_endings_validate_like_lf() -> None:
    crlf = VALID_MEASURED.replace("\n", "\r\n")
    expect_equal(validate_issue.validate(crlf).errors, [])
    expect_equal(validate_issue.validate(VALID_UNMEASURED.replace("\n", "\r")).errors, [])


def test_crlf_does_not_hide_a_real_defect() -> None:
    crlf = build(fix_target="").replace("\n", "\r\n")
    expect(_has_error(_errors(crlf), "missing section: ## Fix target"), "CRLF hid a defect")
    blocker = build(extra="Blocked by #5\n").replace("\n", "\r\n")
    expect(_has_error(_errors(blocker), "recorded as prose"), "CRLF hid a prose blocker")


@pytest.mark.parametrize(
    "window",
    [
        "2026-12-01T00:00:00Z to 2026-12-08T00:00:00Z",
        "2026-12-01T00:00:00+00:00 to 2026-12-08T00:00:00+00:00",
        "2026-12-01T00:00:00.250Z to 2026-12-08T00:00:00Z",
        "2026-12-01 to 2026-12-08",
    ],
)
def test_iso_8601_scan_windows_are_accepted(window: str) -> None:
    header = f"Friction class: `timeout`. Source: `ci-runs`.\nScan window: {window}.\n"
    expect_equal(validate_issue.validate(build(header=header)).errors, [])


@pytest.mark.parametrize(
    ("window", "bad"),
    [
        ("yesterday to tomorrow", "yesterday"),
        ("2026-12-01T00:00:00Z to tomorrow", "tomorrow"),
        ("today to 2026-12-08T00:00:00Z", "today"),
        ("2026-13-45T00:00:00Z to 2026-12-08T00:00:00Z", "2026-13-45T00:00:00Z"),
        ("2026-12-01T25:00:00Z to 2026-12-08T00:00:00Z", "2026-12-01T25:00:00Z"),
    ],
)
def test_scan_window_values_must_be_iso_8601(window: str, bad: str) -> None:
    header = f"Friction class: `timeout`. Source: `ci-runs`.\nScan window: {window}.\n"
    errors = _errors(build(header=header))
    expect(_has_error(errors, rf"not an ISO-8601 timestamp: {re.escape(bad)}"), str(errors))


@pytest.mark.parametrize(
    "extra",
    [
        "<!--\nstate: blocked\n-->\n",
        "<!--\nsource:human\nattempt 2\n-->\n",
        "<!-- source:human\nblocked by the loop -->\n",
        "<!-- unterminated\nstate: open\n",
    ],
)
def test_a_multiline_html_comment_cannot_hide_a_state_word(extra: str) -> None:
    errors = _errors(build(extra=extra))
    expect(_has_error(errors, "HTML comment holds a state word"), str(errors))


@pytest.mark.parametrize(
    "extra",
    [
        "The state remains unchanged. <!-- source:human -->\n",
        "<!-- source:human -->\nThe attempt was blocked by weather, no issue involved.\n",
        "<!--\nsource:human\n-->\nstate of the art\n",
    ],
)
def test_prose_beside_a_comment_without_a_state_word_is_accepted(extra: str) -> None:
    expect_equal(validate_issue.validate(build(extra=extra)).errors, [])
