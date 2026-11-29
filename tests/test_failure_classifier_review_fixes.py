"""Regression tests for review findings on the workaround finder."""

from __future__ import annotations

import pytest

from scripts.failure_classifier import (
    KIND_ALTERNATIVE,
    FailureEvent,
    redact_text,
    unmarked_failures,
    workaround_candidates,
)
from scripts.failure_classifier import workarounds as wa
from tests.test_failure_classifier_workarounds import bash, calls

# ---------------------------------------------------------------------------
# Review fixes: bounded redaction, explicit check mark, retry identity
# ---------------------------------------------------------------------------


class TestReviewFixes:
    def test_redact_text_blank_oversize_input(self) -> None:
        assert redact_text(" " * 20001) == ""

    def test_explicit_check_false_is_not_a_check(self) -> None:
        event = FailureEvent.build(
            "Bash", False, "error: boom", "set -o pipefail; pytest -q", check=False
        )
        assert wa._is_check(event) is False

    def test_derived_check_still_a_check(self) -> None:
        event = FailureEvent.build("Bash", False, "error: boom", "pytest -q")
        assert wa._is_check(event) is True

    def test_retry_with_different_number_is_an_alternative(self) -> None:
        events = calls(
            (
                "Bash",
                bash("curl --max-time 5 https://example.org/data"),
                "Exit code 28\nerror: timed out",
                True,
            ),
            ("Bash", bash("curl --max-time 60 https://example.org/data"), "ok", False),
        )
        found = workaround_candidates(events)
        assert [c.kind for c in found] == [KIND_ALTERNATIVE]

    def test_success_that_prints_a_failure_is_not_the_workaround(self) -> None:
        events = calls(
            (
                "Bash",
                bash("deploy release --mode fast"),
                "Exit code 1\nerror: release failed",
                True,
            ),
            ("Bash", bash("deploy release --mode safe | tail"), "ERROR: release failed", False),
        )
        assert workaround_candidates(events) == []


class TestSecondReviewFixes:
    def test_tab_separated_and_quoted_password_fully_masked(self) -> None:
        assert "fish" not in redact_text('deploy --password\t"sword fish" x')
        assert "fish" not in redact_text('deploy --password"sword fish" x')

    def test_multiline_quoted_password_fully_masked(self) -> None:
        assert "b c" not in redact_text("p password='a\nb c' next")

    def test_error_diagnostic_is_redacted_before_lines_join(self) -> None:
        events = calls(
            ("Bash", bash("deploy app"), "Exit code 1\nerror: password:\nhunter2", True),
            ("Bash", bash("deploy app --alt"), "ok", False),
        )
        found = workaround_candidates(events)
        assert found and "hunter2" not in found[0].error

    def test_ansi_failure_line_on_success_is_unmarked_failure(self) -> None:
        events = calls(
            ("Bash", bash("upload x | tail"), "\x1b[31mERROR: upload failed\x1b[0m", False)
        )
        assert [u.line for u in unmarked_failures(events)] == ["ERROR: upload failed"]

    def test_viewer_between_failure_and_retry_is_not_the_fix(self) -> None:
        events = calls(
            ("Bash", bash("make build"), "Exit code 2\nerror: build broke", True),
            ("Bash", bash("tail build.log"), "log", False),
            ("Bash", bash("make build"), "ok", False),
        )
        assert workaround_candidates(events) == []

    def test_output_file_name_in_error_is_not_self_inflicted(self) -> None:
        from scripts.failure_classifier.failure_noise import is_self_inflicted

        assert not is_self_inflicted(
            "python3 build.py > build.log", "sh: build.log: No space left on device"
        )


class TestThirdReviewFixes:
    def test_escaped_newline_password_fully_masked(self) -> None:
        assert "bravo" not in redact_text('deploy --password "alpha\\\nbravo" x')

    def test_multiline_quoted_secret_in_error_is_redacted(self) -> None:
        events = calls(
            ("Bash", bash("deploy app"), 'Exit code 1\nerror: TOKEN="abc\ndef-secret"\nmore', True),
            ("Bash", bash("deploy app --alt"), "ok", False),
        )
        found = workaround_candidates(events)
        assert found and "def-secret" not in found[0].error


class TestHyphenatedCredentialFlags:
    @pytest.mark.parametrize("flag", ["--client-secret", "--db-password", "--access-token"])
    def test_hyphenated_flag_value_is_masked(self, flag: str) -> None:
        assert "s3cr3tvalue" not in redact_text(f"deploy {flag} s3cr3tvalue now")

    def test_hyphenated_word_inside_text_is_not_read_as_a_flag(self) -> None:
        out = redact_text('error: TOKEN="abc\ndef-secret" tail')
        assert "def-secret" not in out
        assert "tail" in out
        assert redact_text("see def-secret here") == "see def-secret here"
