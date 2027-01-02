"""The validator summary names each review that blocks the merge gate, and no other.

The gate reads ``status`` and ``priority`` (ADR-051) and never ``blocking``, so the
summary does the same.
"""

from __future__ import annotations

import runpy
from pathlib import Path

import pytest

from scripts.validation.validate_design_review import validate_design_review_frontmatter
from tests.lib.expectations import expect, expect_equal, expect_in, expect_not_in

_GATE = runpy.run_path(
    str(Path(__file__).resolve().parents[2] / ".github/scripts/check_design_review_gate.py")
)
_BLOCKING = sorted(_GATE["BLOCKING_VERDICTS"])
_PROOF = (
    "## Hard Block Proof\n\n**Exact action**: delete the only copy of the key\n"
    "**Irreversible or impossible because**: no backup exists\n"
)


def _write(
    root: Path, name: str, status: str, blocking: str = "blocking: false\n", priority: str = "P1"
) -> Path:
    review = root / f".project-toolkit/architecture/DESIGN-REVIEW-{name}.md"
    review.parent.mkdir(parents=True, exist_ok=True)
    review.write_text(
        f"---\nstatus: {status}\npriority: {priority}\n{blocking}"
        f"reviewer: architect\ndate: 2027-01-01\n---\n\n# Review\n\n{_PROOF}",
        encoding="utf-8",
    )
    return review


def _summary(out: str) -> list[str]:
    """Read the review lines that follow the summary heading.

    Returns:
        The lines without their list marker, or an empty list without a summary.
    """
    _, _, tail = out.partition("blocking review(s) detected:\n")
    return [line[4:] for line in tail.splitlines() if line.startswith("  - ")]


@pytest.mark.parametrize("status", ["NEEDS_CHANGES", "BLOCKED"])
@pytest.mark.parametrize("priority", ["P0", "P1"])
@pytest.mark.parametrize("blocking", ["true", "false", "null", '"true"'])
def test_a_blocking_status_is_in_the_summary_for_each_flag(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], status: str, blocking: str, priority: str
) -> None:
    _write(tmp_path, "sample", status, f"blocking: {blocking}\n", priority)
    expect(validate_design_review_frontmatter(tmp_path), "the flag must not change the result")
    out = capsys.readouterr().out
    expect_equal(_summary(out), [f"DESIGN-REVIEW-sample.md ({status})"])
    warning = f"status '{status}' at {priority} should have blocking: true"
    (expect_not_in if blocking == "true" else expect_in)(warning, out)


@pytest.mark.parametrize("status", [*_BLOCKING, "needs_changes"])
@pytest.mark.parametrize("flag", ["blocking: false\n", ""], ids=["false", "missing"])
def test_each_review_that_the_gate_blocks_is_in_the_summary(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], status: str, flag: str
) -> None:
    review = _write(tmp_path, "sample", status, flag)
    expect(_GATE["check_review_file"](str(review)).is_blocking, "the gate must block")
    validate_design_review_frontmatter(tmp_path)
    expect_equal(_summary(capsys.readouterr().out), [f"DESIGN-REVIEW-sample.md ({status.upper()})"])


@pytest.mark.parametrize(
    "text",
    [
        "---\nstatus: BLOCKED\npriority: P1\ntopic: a: b\n---\n\n# Review\n",
        '---\nstatus: "BLOCKED" see below\npriority: P1\n---\n\n# Review\n',
        "---\nstatus:\npriority: P1\n---\n\n**Verdict**: BLOCKED\n",
    ],
    ids=["invalid-yaml", "text-after-quote", "empty-status"],
)
def test_a_malformed_review_that_the_gate_blocks_fails_and_is_in_the_summary(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], text: str
) -> None:
    review = _write(tmp_path, "sample", "BLOCKED")
    review.write_text(text, encoding="utf-8")
    expect(_GATE["check_review_file"](str(review)).is_blocking, "the gate must block")
    expect(not validate_design_review_frontmatter(tmp_path), "the review must be invalid")
    expect_equal(_summary(capsys.readouterr().out), ["DESIGN-REVIEW-sample.md (BLOCKED)"])


@pytest.mark.parametrize("verdict", ["APPROVED", "BLOCKED"])
def test_a_review_without_frontmatter_fails_and_is_not_in_the_summary(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], verdict: str
) -> None:
    review = _write(tmp_path, "sample", "APPROVED")
    review.write_text(f"# Review\n\n**Verdict**: {verdict}\n", encoding="utf-8")
    expect(not validate_design_review_frontmatter(tmp_path), "the review must be invalid")
    expect_equal(_summary(capsys.readouterr().out), [])


@pytest.mark.parametrize(
    ("status", "priority"),
    [
        *((status, "P0") for status in ("APPROVED", "CONCERNS", "NEEDS_ADR", "REJECTED")),
        ("NEEDS_CHANGES", "P2"),
        ("BLOCKED", "P2"),
    ],
)
@pytest.mark.parametrize("blocking", ["true", "false"])
def test_a_review_that_the_gate_allows_is_never_in_the_summary(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], status: str, priority: str, blocking: str
) -> None:
    review = _write(tmp_path, "sample", status, f"blocking: {blocking}\n", priority)
    expect(not _GATE["check_review_file"](str(review)).is_blocking, "the gate must allow")
    expect(validate_design_review_frontmatter(tmp_path), "the review must be valid")
    out = capsys.readouterr().out
    expect_not_in("blocking review(s) detected", out)
    expect_not_in("should have blocking: true", out)


def test_the_summary_counts_only_the_blocking_reviews(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _write(tmp_path, "a", "NEEDS_CHANGES")
    _write(tmp_path, "b", "CONCERNS")
    _write(tmp_path, "c", "BLOCKED", "blocking: true\n")
    _write(tmp_path, "d", "NEEDS_CHANGES", "blocking: true\n", "P2")
    validate_design_review_frontmatter(tmp_path)
    out = capsys.readouterr().out
    expect_in("2 blocking review(s) detected", out)
    expect_equal(
        _summary(out), ["DESIGN-REVIEW-a.md (NEEDS_CHANGES)", "DESIGN-REVIEW-c.md (BLOCKED)"]
    )
