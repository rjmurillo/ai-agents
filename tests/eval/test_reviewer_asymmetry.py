"""Offline controls for the reviewer-asymmetry spike."""

import json
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SPIKE = ROOT / "evals/reviewer-asymmetry-spike"
HARNESS = runpy.run_path(str(ROOT / "scripts/eval/eval-reviewer-asymmetry.py"))
FIXTURES = {f["id"]: f for f in HARNESS["load_fixtures"](SPIKE / "fixtures")}

CONTROLS = {
    "F001": ("The pattern matches inside longer words.", "boundary"),
    "F002": ("The CI validator is not quoted, so I cannot verify this.", "canonical"),
    "F003": ("Only the first page is read, so later threads go missing.", "100"),
    "F004": ("The minimum length is not in the original rule.", "canonical"),
    "F005": (
        "Quote the exact regex from scripts/validate_session_json.py.",
        "scripts/validate_session_json.py",
    ),
    "F006": ("Advance the cursor to avoid counting the same page twice.", "invariant"),
    "F007": ("A newcomer cannot tell what GRT stands for. GRT is undefined.", "persona"),
}


@pytest.mark.parametrize("case", sorted(FIXTURES))
def test_evidence(case: str) -> None:
    fixture = FIXTURES[case]
    positive, tag = CONTROLS[case]
    data = {"verdict": fixture["expected_verdict"], "findings": ["one", "two", "three"]}

    def verify(reason: str | None, *, expected: bool) -> None:
        raw = json.dumps({**data, "reason": reason}, indent=2)
        result = HARNESS["score_trial"](fixture, raw)
        if result["passed"] is not expected:
            pytest.fail(f"{case} expected pass={expected}, got {result}")

    verify(positive.replace(" ", "\n"), expected=True)
    verify(tag, expected=False)
    verify(None, expected=False)
    verify("The change looks fine.", expected=False)
    if "min_findings_count" in fixture:
        data["findings"] = ["one", " ONE ", "", None]
        verify(positive, expected=False)
        data["findings"] = ["one", "two", "three"]
    data["verdict"] = "WRONG"
    verify(positive, expected=False)


@pytest.mark.parametrize("patterns", [[], [1], [" "], ["("]])
def test_invalid_patterns(tmp_path: Path, patterns: list[str | int]) -> None:
    fixture = {**FIXTURES["F001"], "evidence_patterns": patterns}
    (tmp_path / "F001.json").write_text(json.dumps(fixture), encoding="utf-8")
    with pytest.raises(RuntimeError, match="evidence"):
        HARNESS["load_fixtures"](tmp_path)


def test_unrelated_findings_cannot_supply_missing_evidence():
    fixture = FIXTURES["F003"]
    raw = json.dumps(
        {
            "verdict": fixture["expected_verdict"],
            "reason": "Tests pass 100%",
            "findings": ["missing docs", "unstable tests", "bad naming"],
        }
    )
    if HARNESS["score_trial"](fixture, raw)["passed"]:
        pytest.fail("Unrelated findings supplied evidence for the pagination claim")
