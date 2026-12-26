"""Parsing lefthook's own summary block (REQ-027 T1).

Split from test_gate_latency.py so each test module mirrors one source
module, which is also what the code-qualities cohesion gate asks for.
Every fixture here is real captured output from this repository's hooks
or from a negative control, never invented.
"""

from __future__ import annotations

import pytest

from scripts.metrics import lefthook_summary as ls
from tests.metrics.gate_latency_helpers import (
    NEGATIVE_CONTROL_STDOUT,
    REAL_CAPTURED_STDOUT,
    UNVERIFIED_SYNONYM_MARKER_STDOUT,
)

# --- lefthook_summary.py: parser (positive, negative, edge) -----------------


def test_positive_real_captured_output_yields_one_pass_sample() -> None:
    samples, reported = ls.parse_summary(REAL_CAPTURED_STDOUT)
    assert reported == 0.20
    assert len(samples) == 1
    sample = samples[0]
    assert sample.name == "security-suppressions-staged"
    assert sample.seconds == 0.20
    assert sample.status == "pass"
    assert sample.marker == "✓"
    assert sample.depth == 0


def test_positive_real_negative_control_yields_one_pass_and_one_fail() -> None:
    """Real capture from a disposable throwaway repo (never committed here)."""
    samples, reported = ls.parse_summary(NEGATIVE_CONTROL_STDOUT)
    assert reported == 0.01
    assert [(s.name, s.status, s.marker) for s in samples] == [
        ("good-job", "pass", "✓"),
        ("bad-job", "fail", "✗"),
    ]


def test_edge_documented_synonym_marker_not_observed_here_still_classifies() -> None:
    """U+2714 U+FE0F is a documented synonym, not a capture from this environment."""
    samples, _reported = ls.parse_summary(UNVERIFIED_SYNONYM_MARKER_STDOUT)
    assert samples == [
        ls.JobSample(name="some-other-job", seconds=0.05, status="pass", marker="✔️", depth=0)
    ]


def test_negative_absent_summary_yields_zero_samples_and_does_not_raise() -> None:
    samples, reported = ls.parse_summary("no summary here at all\njust noise\n")
    assert samples == []
    assert reported is None


def test_negative_malformed_summary_line_yields_zero_samples() -> None:
    samples, reported = ls.parse_summary("summary: this is not the expected shape\n")
    assert samples == []
    assert reported is None


def test_edge_nested_group_parses_all_rows_with_correct_depths() -> None:
    stdout = (
        "summary: (done in 0.50 seconds)\n"
        "✔️ group-name (0.50 seconds)\n"
        "  ✔️ member-one (0.20 seconds)\n"
        "  ✖️ member-two (0.30 seconds)\n"
    )
    samples, reported = ls.parse_summary(stdout)
    assert reported == 0.50
    assert [(s.name, s.depth, s.status) for s in samples] == [
        ("group-name", 0, "pass"),
        ("member-one", 2, "pass"),
        ("member-two", 2, "fail"),
    ]


def test_edge_marker_classification_covers_pass_fail_and_unknown() -> None:
    # Verified this session (real lefthook 2.1.12 captures):
    assert ls.classify_marker("✓") == "pass"  # bare check mark
    assert ls.classify_marker("✗") == "fail"  # bare ballot X
    # Documented synonyms, not observed in this environment:
    assert ls.classify_marker("✔️") == "pass"
    assert ls.classify_marker("✔") == "pass"
    assert ls.classify_marker("✅") == "pass"
    assert ls.classify_marker("✖️") == "fail"
    assert ls.classify_marker("✖") == "fail"
    assert ls.classify_marker("✘") == "fail"
    assert ls.classify_marker("❌") == "fail"
    assert ls.classify_marker("?") == "unknown"
    assert ls.classify_marker("") == "unknown"


def test_edge_trailing_non_job_line_after_summary_stops_parsing() -> None:
    stdout = (
        "summary: (done in 0.10 seconds)\n"
        "✔️ only-job (0.10 seconds)\n"
        "some trailing prose that is not a job line\n"
        "✔️ never-reached (9.99 seconds)\n"
    )
    samples, _reported = ls.parse_summary(stdout)
    assert [s.name for s in samples] == ["only-job"]


# --- Lefthook 2.3 totals line and table ---------------------------------------

_STDOUT_2_3 = (
    "\u2502 bad-job \u203a exit status 1\n"
    "\u2717 1 failed \u00b7 2 passed \u00b7 1 skipped \u00b7 1.21s\n"
    "  \u25cb sk        \u00b7 by condition\n"
    "  \u2713 good-job  \u00b7 1ms         \n"
    "  \u2713 grp       \u00b7 1.20s       \n"
    "    \u2713 m1      \u00b7 1.20s       \n"
    "  \u2717 bad-job   \u00b7 <1ms        \n"
)


def test_positive_parse_summary_reads_the_2_3_table() -> None:
    samples, reported = ls.parse_summary(_STDOUT_2_3)

    rows = [(s.name, s.seconds, s.status, s.depth, s.is_group) for s in samples]
    expected = [
        ("good-job", 0.001, "pass", 0, False),
        ("grp", 1.2, "pass", 0, True),
        ("m1", 1.2, "pass", 2, False),
        ("bad-job", 0.0, "fail", 0, False),
    ]
    if reported != pytest.approx(1.21) or rows != expected:
        pytest.fail(f"parsed {reported} and {rows}")


def test_negative_a_2_3_row_with_no_known_duration_gives_no_sample() -> None:
    stdout = (
        "\u2717 2 failed \u00b7 1 passed \u00b7 1.21s\n"
        "  \u2717 never-ran  \u00b7 group must have `jobs`\n"
        "  \u2717 new-unit   \u00b7 2m\n"
        "  \u2713 ran        \u00b7 1.21s\n"
    )
    samples, _reported = ls.parse_summary(stdout)
    if [s.name for s in samples] != ["ran"]:
        pytest.fail(f"parsed {samples}")


def test_edge_a_totals_line_printed_by_a_job_does_not_win() -> None:
    stdout = (
        "\u2713 9 passed \u00b7 5ms\n  \u2713 fake  \u00b7 5ms\n"
        "\u2713 1 passed \u00b7 1ms\n  \u2713 real  \u00b7 1ms\n"
    )
    samples, reported = ls.parse_summary(stdout)
    if [s.name for s in samples] != ["real"] or reported != pytest.approx(0.001):
        pytest.fail(f"parsed {reported} and {samples}")


def test_negative_parse_summary_ignores_2_3_rows_with_no_totals_line() -> None:
    parsed = ls.parse_summary("  \u2713 good-job  \u00b7 1ms\n")
    if parsed != ([], None):
        pytest.fail(f"parsed {parsed}")
