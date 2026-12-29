"""The synthetic eval set reproduces its expected stamps (REQ-050 AC-10 to AC-15, AC-23)."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

import pytest
import yaml

from scripts.receipts import KINDS, Stamp, Verdict, judge_turn, last_reply_turn, read_session
from tests.receipts.transcripts import claude_records, copilot_records, lines

CASES: list[dict[str, Any]] = [
    case
    for path in sorted(Path(__file__).parent.glob("eval_set*.yaml"))
    for case in yaml.safe_load(path.read_text(encoding="utf-8"))
]


def _label(stamp: Stamp) -> str:
    receipt = f" {stamp.receipt.index}" if stamp.receipt else ""
    return f"{stamp.claim.kind} {stamp.verdict.replace(' ', '-')}{receipt}"


def _stamps(case: dict[str, Any], build: Any) -> list[str]:
    session = read_session(lines(build([*case.get("prior", []), case])))
    turn = last_reply_turn(session)
    assert turn is not None
    return [_label(stamp) for stamp in judge_turn(session, turn)]


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["name"])
def test_claude_transcript_gives_the_expected_stamps(case: dict[str, Any]) -> None:
    assert _stamps(case, claude_records) == case["expect"]


@pytest.mark.parametrize(
    "case", [case for case in CASES if not case.get("claude_only")], ids=lambda case: case["name"]
)
def test_copilot_transcript_gives_the_same_stamps(case: dict[str, Any]) -> None:
    assert _stamps(case, copilot_records) == case["expect"]


def test_every_kind_has_a_proven_and_an_unproven_case() -> None:
    seen = Counter(
        (label.split()[0], label.split()[1] == Verdict.PROVEN.value)
        for case in CASES
        for label in case["expect"]
    )

    assert {(kind, proven) for kind in KINDS for proven in (True, False)} <= set(seen)


def test_case_names_are_unique() -> None:
    names = [case["name"] for case in CASES]

    assert len(names) == len(set(names))
