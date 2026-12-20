"""Compare the shipped scorer to the original project-local catch-rate harness."""

from pathlib import Path

import pytest
import replay_score as score

EXPECTED = {
    "defect_files": ["src/app/loader.py"],
    "defect_class": "error-handling",
    "blame_lines": [{"file": "src/app/loader.py", "lines": [40]}],
}
HIT = "FINDING: src/app/loader.py:42 | error-handling | swallows the error"
NEAR = "FINDING: loader.py:42 | logic-error | wrong branch"
MISS = "NO FINDINGS"


@pytest.mark.parametrize("answer", [HIT, MISS, NEAR, "\n".join([NEAR] * 5 + [HIT])])
def test_scoring_matches_the_catch_rate_harness(
    answer: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[3] / "scripts/eval"))
    from scripts.eval._adr_catch_rate_stats import wilson_interval
    from scripts.eval._code_review_catch_rate_score import score_response

    original = score_response(answer, ("src/app/loader.py",), "error-handling")
    grade = score.grade(answer, EXPECTED)
    assert (grade["caught"], grade["near_miss"], grade["extra_findings"]) == (
        original.caught,
        original.near_miss,
        original.extra,
    )
    assert score.wilson(5, 7) == pytest.approx(wilson_interval(5, 7), abs=0.0001)
