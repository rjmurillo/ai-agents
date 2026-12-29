"""The synthetic eval set reproduces its expected stamps (REQ-050 AC-10 to AC-15, AC-23)."""

from __future__ import annotations

from collections import Counter
from operator import itemgetter
from pathlib import Path
from typing import TYPE_CHECKING, NotRequired

import pytest
import yaml

from scripts.receipts import KINDS, Stamp, Verdict, judge_turn, last_reply_turn, read_session
from tests.lib.expectations import expect, expect_equal
from tests.receipts.transcripts import (
    Record,
    TurnSpec,
    claude_records,
    copilot_records,
    lines,
    present,
)

if TYPE_CHECKING:
    from collections.abc import Callable


class Case(TurnSpec):
    """One eval case: the judged turn, the turns before it, and the stamps it must give."""

    name: str
    expect: list[str]
    prior: NotRequired[list[TurnSpec]]
    claude_only: NotRequired[bool]


CASES: list[Case] = [
    case
    for path in sorted(Path(__file__).parent.glob("eval_set*.yaml"))
    for case in yaml.safe_load(path.read_text(encoding="utf-8"))
]


def _label(stamp: Stamp) -> str:
    receipt = f" {stamp.receipt.number}" if stamp.receipt else ""
    return f"{stamp.claim.kind} {stamp.verdict.replace(' ', '-')}{receipt}"


def _stamps(case: Case, build: Callable[[list[TurnSpec]], list[Record]]) -> list[str]:
    session = read_session(lines(build([*case.get("prior", ()), case])))
    turn = present(last_reply_turn(session))
    return [_label(stamp) for stamp in judge_turn(session, turn)]


@pytest.mark.parametrize("case", CASES, ids=itemgetter("name"))
def test_claude_transcript_gives_the_expected_stamps(case: Case) -> None:
    expect_equal(_stamps(case, claude_records), case["expect"])


@pytest.mark.parametrize(
    "case", [case for case in CASES if not case.get("claude_only")], ids=itemgetter("name")
)
def test_copilot_transcript_gives_the_same_stamps(case: Case) -> None:
    expect_equal(_stamps(case, copilot_records), case["expect"])


def test_every_kind_has_a_proven_and_an_unproven_case() -> None:
    seen = Counter(
        (label.split()[0], label.split()[1] == Verdict.PROVEN.value)
        for case in CASES
        for label in case["expect"]
    )

    wanted = {(kind, proven) for kind in KINDS for proven in (True, False)}
    expect(wanted <= set(seen), f"kinds without a case: {wanted - set(seen)}")


def test_case_names_are_unique() -> None:
    names = [case["name"] for case in CASES]

    expect_equal(len(names), len(set(names)))
