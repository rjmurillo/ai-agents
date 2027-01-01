"""The build rule reads a command once, however many words or claims there are (REQ-050 AC-7)."""

from __future__ import annotations

from inspect import getattr_static
from typing import TYPE_CHECKING

import pytest

from scripts.receipts import read_session
from scripts.receipts.builds import find_builds
from scripts.receipts.facts import Evidence
from scripts.receipts.shell import Segment, parse
from tests.lib.expectations import expect, expect_equal
from tests.receipts.transcripts import claude_records, lines

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.receipts.transcripts import TurnSpec

FEW_WORDS = 10
MANY_WORDS = 1_000


@pytest.fixture
def count_reads(monkeypatch: pytest.MonkeyPatch) -> Callable[[str], int]:
    """Count how often the build rule copies the words of a command.

    Returns:
        A function from a command to the number of copies.
    """
    stored = getattr_static(Segment, "argv")

    def count(command: str) -> int:
        reads: list[Segment] = []

        def argv(segment: Segment) -> list[str]:
            reads.append(segment)
            words: list[str] = stored.__get__(segment)
            return words

        segments = parse(command)
        with monkeypatch.context() as patch:
            patch.setattr(Segment, "argv", property(argv))
            find_builds(segments)
        return len(reads)

    return count


@pytest.mark.parametrize(
    "command", ["turbo a", "npm a", "make a", "make -k", "gradle a", "docker a"]
)
def test_more_words_need_no_more_reads(command: str, count_reads: Callable[[str], int]) -> None:
    """Each read copies all words, so one read for each word is slow."""
    program, word = command.split()
    few, many = (
        count_reads(" ".join([program, *[word] * words])) for words in (FEW_WORDS, MANY_WORDS)
    )
    expect(few > 0, "the rule did not read the command")
    expect_equal(many, few)


def test_the_builds_of_a_call_are_found_once() -> None:
    """Many claims can ask for the builds of the same call."""
    turn: TurnSpec = {"calls": [{"run": "make", "out": "ok"}], "reply": "Done."}
    session = read_session(lines(claude_records([turn])))
    item = Evidence(session.turns[0].calls[0])
    expect_equal(len(item.builds.clear), 1)
    expect(item.builds is item.builds, "the call was read twice")
