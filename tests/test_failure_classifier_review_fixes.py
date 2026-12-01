"""Regression tests for review findings on the workaround finder."""

from __future__ import annotations

import pytest

from scripts.failure_classifier import (
    KIND_ALTERNATIVE,
    FailureEvent,
    WorkaroundCandidate,
    redact_text,
    unmarked_failures,
    workaround_candidates,
)
from scripts.failure_classifier.failure_noise import is_self_inflicted
from tests.require_support import require, require_equal
from tests.test_failure_classifier_workarounds import bash, calls

_DOT_DIR_ERROR = "Exit code 2\nerror: --body-file rejected: path is inside a dot directory"


def _candidates_after(failed_command: str, *, check: bool | None) -> list[WorkaroundCandidate]:
    """Candidates when ``failed_command`` fails and a changed call then works.

    Returns:
        The workaround candidates the finder reports.
    """
    failed = FailureEvent.build(
        "Bash", ok=False, error=_DOT_DIR_ERROR, input=failed_command, check=check
    )
    fixed = FailureEvent.build("Bash", ok=True, error="ok", input="pytest -q --body 'x'")
    return workaround_candidates([failed, fixed])


class TestReviewFixes:
    @staticmethod
    def test_redact_text_blank_oversize_input() -> None:
        require_equal(redact_text(" " * 20001), "")

    @staticmethod
    def test_explicit_check_false_is_not_a_check() -> None:
        found = _candidates_after("set -o pipefail; pytest -q --body-file .a/x.md", check=False)
        require_equal(len(found), 1)

    @staticmethod
    def test_derived_check_still_a_check() -> None:
        found = _candidates_after("set -o pipefail; pytest -q --body-file .a/x.md", check=None)
        require_equal(found, [])

    @staticmethod
    def test_retry_with_different_number_is_an_alternative() -> None:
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
        require_equal([c.kind for c in found], [KIND_ALTERNATIVE])

    @staticmethod
    def test_success_that_prints_a_failure_is_not_the_workaround() -> None:
        events = calls(
            (
                "Bash",
                bash("deploy release --mode fast"),
                "Exit code 1\nerror: release failed",
                True,
            ),
            ("Bash", bash("deploy release --mode safe | tail"), "ERROR: release failed", False),
        )
        require_equal(workaround_candidates(events), [])


class TestSecondReviewFixes:
    @staticmethod
    def test_tab_separated_and_quoted_password_fully_masked() -> None:
        require(
            "fish" not in redact_text('deploy --password\t"sword fish" x'),
            "'fish' not in redact_text('deploy --password\\t\"sword fish\" x')",
        )
        require(
            "fish" not in redact_text('deploy --password"sword fish" x'),
            "'fish' not in redact_text('deploy --password\"sword fish\" x')",
        )

    @staticmethod
    def test_multiline_quoted_password_fully_masked() -> None:
        require(
            "b c" not in redact_text("p password='a\nb c' next"),
            "'b c' not in redact_text(\"p password='a\\nb c' next\")",
        )

    @staticmethod
    def test_error_diagnostic_is_redacted_before_lines_join() -> None:
        events = calls(
            ("Bash", bash("deploy app"), "Exit code 1\nerror: password:\nhunter2", True),
            ("Bash", bash("deploy app --alt"), "ok", False),
        )
        found = workaround_candidates(events)
        require(
            found and "hunter2" not in found[0].error, "found and 'hunter2' not in found[0].error"
        )

    @staticmethod
    def test_ansi_failure_line_on_success_is_unmarked_failure() -> None:
        events = calls(
            ("Bash", bash("upload x | tail"), "\x1b[31mERROR: upload failed\x1b[0m", False)
        )
        require_equal([u.line for u in unmarked_failures(events)], ["ERROR: upload failed"])

    @staticmethod
    def test_viewer_between_failure_and_retry_is_not_the_fix() -> None:
        events = calls(
            ("Bash", bash("make build"), "Exit code 2\nerror: build broke", True),
            ("Bash", bash("tail build.log"), "log", False),
            ("Bash", bash("make build"), "ok", False),
        )
        require_equal(workaround_candidates(events), [])

    @staticmethod
    def test_output_file_name_in_error_is_not_self_inflicted() -> None:
        require(
            not is_self_inflicted(
                "python3 build.py > build.log", "sh: build.log: No space left on device"
            ),
            "not is_self_inflicted('python3 build.py > build.log', 'sh: build.log: No space left on dev",
        )


class TestThirdReviewFixes:
    @staticmethod
    def test_escaped_newline_password_fully_masked() -> None:
        require(
            "bravo" not in redact_text('deploy --password "alpha\\\nbravo" x'),
            "'bravo' not in redact_text('deploy --password \"alpha\\\\\\nbravo\" x')",
        )

    @staticmethod
    def test_multiline_quoted_secret_in_error_is_redacted() -> None:
        events = calls(
            ("Bash", bash("deploy app"), 'Exit code 1\nerror: TOKEN="abc\ndef-secret"\nmore', True),
            ("Bash", bash("deploy app --alt"), "ok", False),
        )
        found = workaround_candidates(events)
        require(
            found and "def-secret" not in found[0].error,
            "found and 'def-secret' not in found[0].error",
        )


class TestHyphenatedCredentialFlags:
    @staticmethod
    @pytest.mark.parametrize("flag", ["--client-secret", "--db-password", "--access-token"])
    def test_hyphenated_flag_value_is_masked(flag: str) -> None:
        require(
            "s3cr3tvalue" not in redact_text(f"deploy {flag} s3cr3tvalue now"),
            "a hyphenated flag value is not masked",
        )

    @staticmethod
    def test_hyphenated_word_inside_text_is_not_read_as_a_flag() -> None:
        out = redact_text('error: TOKEN="abc\ndef-secret" tail')
        require("def-secret" not in out, "'def-secret' not in out")
        require("tail" in out, "'tail' in out")
        require_equal(redact_text("see def-secret here"), "see def-secret here")
