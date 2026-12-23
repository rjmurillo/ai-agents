"""Hostile reviewer output must grade as an invalid review, never raise."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest
import replay_score as score

from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

EXPECTED = {
    "defect_files": ["src/app/loader.py"],
    "defect_class": "error-handling",
    "blame_lines": [{"file": "src/app/loader.py", "lines": [40]}],
}
HUGE = "9" * 5000


@pytest.mark.parametrize("digits", [HUGE, "9" * (score.MAX_LINE_DIGITS + 1)])
def test_oversized_line_number_is_an_invalid_review(digits: str) -> None:
    output = f"FINDING: src/app/loader.py:{digits} | error-handling | swallows the error"
    result = score.grade(output, EXPECTED)
    verify_equal((result["valid_review"], result["caught"]), (False, False))


def test_normal_line_numbers_and_no_findings_grade_as_before() -> None:
    hit = score.grade("FINDING: src/app/loader.py:42 | error-handling | swallows", EXPECTED)
    verify_equal((hit["valid_review"], hit["caught"], hit["line_hit"]), (True, True, True))
    wide = "9" * score.MAX_LINE_DIGITS
    big = score.grade(f"FINDING: src/app/loader.py:{wide} | error-handling | x", EXPECTED)
    verify_equal((big["valid_review"], big["caught"], big["line_hit"]), (True, True, False))
    verify(score.grade("NO FINDINGS", EXPECTED)["valid_review"])


def test_load_results_survives_an_oversized_line_number(tmp_path: Path) -> None:
    output = f"FINDING: src/app/loader.py:{HUGE} | error-handling | swallows the error"
    path = tmp_path / "rows.jsonl"
    row = {"case_id": "C1", "condition": "baseline", "output": output}
    path.write_text(json.dumps(row) + "\n", encoding="utf-8")
    cases = {"C1": {"expected_finding": EXPECTED}}
    rows = score.load_results(str(path), cases)
    verify(not rows[0]["grade"]["valid_review"])
