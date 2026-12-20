"""Contract checks for agent and skill verdict cases."""

import re
from pathlib import Path
from typing import ClassVar

import pytest
import yaml

from scripts.eval import convert_skill_scenarios as conv

_REPO = Path(__file__).resolve().parents[2]


def parse(text: str) -> tuple[dict, str]:
    head, _, body = text.removeprefix("---\n").partition("\n---\n")
    return yaml.safe_load(head), body.removeprefix("\n")


class TestVerdict:
    ROW: ClassVar[dict[str, str | list[str]]] = {
        "id": "V1", "desc": "d", "input": "ctx", "verdict_options": ["stop", "go"],
        "expected_verdict": "STOP", "expected_reason_contains": "a.b (c)", "rationale": "r",
    }  # fmt: skip

    def test_prefix_framing_and_graders(self) -> None:
        case = conv.convert_verdict("skill-doctor", dict(self.ROW))
        assert case.case_id == "verdict-V1"
        fm, body = parse(case.prompt)
        assert "corpus:verdict" in fm["tags"]
        assert "Scenario: d\n\nContext:\nctx\n\nBased on your instructions" in body
        assert "labels (uppercase, no extra words): STOP, GO." in body
        label, _ = parse(case.graders["verdict-label"])
        assert re.search(label["pattern"], '{"verdict": "STOP", "reason": "x"}', re.IGNORECASE)
        assert not re.search(label["pattern"], '{"verdict": "GO"}', re.IGNORECASE)
        if "reason-contains" in case.graders or "a.b (c)" in case.graders["judge"]:
            pytest.fail("The reason signal leaked into a scored grader")
        if case.extra_json["reason-signal"] != "a.b (c)":
            pytest.fail("The reason signal must preserve punctuation")

    def test_stale_reason_grader_refused(self, tmp_path: Path) -> None:
        case = conv.convert_verdict("skill-doctor", dict(self.ROW))
        legacy = tmp_path / case.rel_dir / "graders/reason-contains.md"
        legacy.parent.mkdir(parents=True)
        legacy.write_text("old", encoding="utf-8")
        with pytest.raises(conv.ConversionError, match="stale keyword grader"):
            conv.write_cases([case], tmp_path)

    @staticmethod
    def test_no_committed_keyword_grader() -> None:
        root = _REPO / "evals"
        for group in ("agents", "skills"):
            for label in (root / group).glob("*/*/graders/verdict-label.md"):
                judge = label.with_name("judge.md").read_text(encoding="utf-8")
                if "Judge by meaning" not in judge or not re.search(r"Rationale: \S", judge):
                    pytest.fail(f"{label} has no semantic rationale")
                for grader in label.parent.glob("*.md"):
                    meta, _ = parse(grader.read_text(encoding="utf-8"))
                    if meta["type"] == "regex" and grader != label:
                        pytest.fail(f"{grader} scores text outside the verdict contract")

    def test_missing_options_use_other_fallback(self) -> None:
        row = {k: v for k, v in self.ROW.items() if k != "verdict_options"}
        _, body = parse(conv.convert_verdict("s", row).prompt)
        if "STOP, OTHER." not in body or "Use OTHER only if no other label fits." not in body:
            pytest.fail(f"Missing OTHER fallback in {body!r}")

    def test_expected_not_in_options_fails(self) -> None:
        with pytest.raises(conv.ConversionError, match="not in the options"):
            conv.convert_verdict("s", {**self.ROW, "expected_verdict": "NOPE"})

    def test_unknown_verdict_key_fails(self) -> None:
        with pytest.raises(conv.ConversionError, match="unknown verdict keys"):
            conv.convert_verdict("s", {**self.ROW, "extra": 1})
