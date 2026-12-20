"""Compare the shipped scorer to the original project-local catch-rate harness."""

from importlib import import_module
from pathlib import Path

import pytest
import replay_score as score

from tests.require_support import require_equal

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
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[4] / "scripts/eval"))
    stats = import_module("scripts.eval._adr_catch_rate_stats")
    harness = import_module("scripts.eval._code_review_catch_rate_score")

    original = harness.score_response(answer, ("src/app/loader.py",), "error-handling")
    grade = score.grade(answer, EXPECTED)
    require_equal(
        (grade["caught"], grade["near_miss"], grade["extra_findings"]),
        (
            original.caught,
            original.near_miss,
            original.extra,
        ),
    )
    require_equal(score.wilson(5, 7), pytest.approx(stats.wilson_interval(5, 7), abs=0.0001))
