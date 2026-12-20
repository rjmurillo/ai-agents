"""Compare the shipped scorer to the original project-local catch-rate harness."""

from importlib import import_module
from pathlib import Path

import pytest
import replay_score as score

from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

EXPECTED = {
    "defect_files": ["src/app/loader.py"],
    "defect_class": "error-handling",
    "blame_lines": [{"file": "src/app/loader.py", "lines": [40]}],
}
HIT = "FINDING: src/app/loader.py:42 | error-handling | swallows the error"
NEAR = "FINDING: loader.py:42 | logic-error | wrong branch"
MISS = "NO FINDINGS"


@pytest.mark.parametrize("answer", [HIT, MISS, NEAR, "\n".join([NEAR] * 4 + [HIT])])
def test_scoring_matches_the_catch_rate_harness(
    answer: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[4] / "scripts/eval"))
    stats = import_module("scripts.eval._adr_catch_rate_stats")
    harness = import_module("scripts.eval._code_review_catch_rate_score")

    original = harness.score_response(answer, ("src/app/loader.py",), "error-handling")
    grade = score.grade(answer, EXPECTED)
    verify_equal(
        (grade["caught"], grade["near_miss"], grade["extra_findings"]),
        (
            original.caught,
            original.near_miss,
            original.extra,
        ),
    )
    verify_equal(score.wilson(5, 7), pytest.approx(stats.wilson_interval(5, 7), abs=0.0001))


# ---------------------------------------------------------------- one review


def test_parse_findings_reads_paths_lines_and_classes() -> None:
    found = score.parse_findings(
        "- **FINDING**: `./a/b.py:12` | Edge Case | x\nprose\nFINDING: c.py:? | security | y"
    )
    verify_equal(
        found,
        [
            {"path": "a/b.py", "line": 12, "klass": "edge-case"},
            {"path": "c.py", "line": None, "klass": "security"},
        ],
    )


@pytest.mark.parametrize(
    ("a", "b", "same"),
    [
        ("x/y.py", "x/y.py", True),
        ("y.py", "x/y.py", True),
        ("ab", "x/ab", False),
        ("y.py", "xy.py", False),
        ("", "x", False),
    ],
)
def test_same_file(a: str, b: str, *, same: bool) -> None:
    verify(score.same_file(a, b) is same)


def test_grade_caught_near_miss_and_miss() -> None:
    caught = score.grade(HIT, EXPECTED)
    verify(caught["caught"])
    verify(caught["line_hit"])
    verify(caught["file_hit"])
    near = score.grade(NEAR, EXPECTED)
    verify(near["near_miss"])
    verify(near["file_hit"])
    verify(not near["caught"])
    verify(not score.grade(MISS, EXPECTED)["file_hit"])


def test_grade_rejects_more_than_five_findings() -> None:
    noise = "\n".join(f"FINDING: other{i}.py:1 | logic-error | x" for i in range(5))
    graded = score.grade(noise + "\n" + HIT, EXPECTED)
    verify(not graded["valid_review"])
    verify(not graded["caught"])
    verify_equal(graded["extra_findings"], 1)


def test_a_far_line_is_caught_but_not_a_line_hit() -> None:
    graded = score.grade(HIT.replace(":42", ":400"), EXPECTED)
    verify(graded["caught"])
    verify(not graded["line_hit"])


def test_wilson_interval() -> None:
    verify(score.wilson(0, 0) is None)
    interval = score.wilson(5, 7)
    if interval is None:
        pytest.fail("Wilson interval missing for 5 hits in 7 trials")
    low, high = interval
    low_min, low_max = 0.35, 0.37
    high_min, high_max = 0.91, 0.93
    verify(low_min < low < low_max)
    verify(high_min < high < high_max)
