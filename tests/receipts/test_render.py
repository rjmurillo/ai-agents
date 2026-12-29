"""Stamp text: bounded, printable, and free of tool output."""

from __future__ import annotations

import pytest

from scripts.receipts import Claim, Receipt, Stamp, Values, Verdict, advisory_message, stamp_lines
from scripts.receipts.render import MAX_CLAIM_CHARS


def _stamp(verdict: Verdict, text: str = "36 tests pass", tool: str = "Bash") -> Stamp:
    claim = Claim("tests", text, (0, len(text)), Values(), text)
    receipt = None if verdict is Verdict.NO_RECEIPT else Receipt(4, tool)
    return Stamp(claim, verdict, receipt, "the reason")


def test_a_line_names_kind_verdict_receipt_and_reason() -> None:
    assert stamp_lines([_stamp(Verdict.PROVEN), _stamp(Verdict.NO_RECEIPT)]) == [
        'proven: tests, "36 tests pass", call 4 (Bash): the reason',
        'no receipt: tests, "36 tests pass", no call: the reason',
    ]


def test_claim_text_is_cut_and_printable() -> None:
    (line,) = stamp_lines([_stamp(Verdict.PROVEN, "a\x1b[31m\n\u202e" + "b" * 500)])
    text = line.split('"')[1]

    assert text.isprintable()
    assert len(text) == MAX_CLAIM_CHARS


@pytest.mark.parametrize("tool", ["bad tool", "x" * 49, "a\nb", ""])
def test_an_odd_tool_name_is_not_printed(tool: str) -> None:
    (line,) = stamp_lines([_stamp(Verdict.PROVEN, tool=tool)])

    assert "call 4 (tool)" in line


def test_the_advisory_is_empty_without_a_settled_stamp() -> None:
    assert advisory_message([]) == ""
    assert advisory_message([_stamp(Verdict.NO_RECEIPT)]) == ""


def test_the_advisory_puts_contradicted_first_and_drops_no_receipt() -> None:
    stamps = [_stamp(verdict) for verdict in (Verdict.PROVEN, Verdict.NO_RECEIPT)]

    message = advisory_message([*stamps, _stamp(Verdict.CONTRADICTED)]).splitlines()

    assert message[0] == "Receipts for your last reply: 1 proven, 1 contradicted."
    assert [line.split(":")[0] for line in message[1:]] == ["- contradicted", "- proven"]


def test_a_settled_stamp_needs_a_receipt() -> None:
    claim = Claim("tests", "x", (0, 1), Values(), "x")

    with pytest.raises(ValueError, match="receipt"):
        Stamp(claim, Verdict.PROVEN, None, "why")
