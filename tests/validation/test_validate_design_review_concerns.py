"""The review validator accepts ``CONCERNS``, which the design review gate passes.

A review that ended at ``CONCERNS`` could not say so in its frontmatter: the
validator refused the word, although the gate lists it as a passing verdict.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from scripts.validation.validate_design_review import validate_design_review_frontmatter
from tests.lib.expectations import expect, expect_in, expect_not_in

if TYPE_CHECKING:
    from pathlib import Path


def _validate(tmp_path: Path, status: str) -> bool:
    review = tmp_path / ".project-toolkit" / "architecture" / "DESIGN-REVIEW-sample.md"
    review.parent.mkdir(parents=True)
    review.write_text(
        f'---\nstatus: {status}\npriority: "P0"\nblocking: false\n'
        'reviewer: "architect"\ndate: "2026-01-17"\n---\n\n# Review\n',
        encoding="utf-8",
    )
    return validate_design_review_frontmatter(tmp_path)


@pytest.mark.parametrize("status", ["CONCERNS", '"CONCERNS"'])
def test_concerns_is_valid_and_does_not_block(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], status: str
) -> None:
    expect(_validate(tmp_path, status), f"{status} must be valid")
    out = capsys.readouterr().out
    expect_in("[PASS] DESIGN-REVIEW-sample.md (status=CONCERNS, blocking=False)\n", out)
    expect_not_in("[WARNING]", out)


@pytest.mark.parametrize("status", ["CONCERN", "concerns", "PASS"])
def test_other_words_stay_invalid(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], status: str
) -> None:
    expect(not _validate(tmp_path, status), f"{status} must be invalid")
    expect_in(
        f"[FAIL] DESIGN-REVIEW-sample.md: invalid status '{status}'\n", capsys.readouterr().out
    )
