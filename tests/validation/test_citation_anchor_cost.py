"""A long citation line is scanned a fixed number of times (issue #7904).

The gate reads a line's tokens and anchors once per citation. Each read used to
scan the whole line again, so 160 citations on one line took about 20 seconds.
These tests count scans and read no clock, so a busy runner cannot fail them.
"""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

import pytest

from tests.lib.expectations import expect_equal
from tests.validation.citation_freshness_helpers import TARGET, stale_citations_in_doc

if TYPE_CHECKING:
    import re
    from collections.abc import Iterator
    from pathlib import Path

# One pass splits the line, one collects its spans, and one masks them.
PASSES_PER_LINE = 3
# Each line is then a neighbor of another one, so each line is harvested whole.
LINES = 3


class _CountingPattern:
    """Delegate to a compiled pattern and record the length of each scanned text."""

    def __init__(self, pattern: re.Pattern[str]) -> None:
        self.pattern = pattern
        self.scanned: list[int] = []

    def finditer(self, text: str) -> Iterator[re.Match[str]]:
        self.scanned.append(len(text))
        return self.pattern.finditer(text)

    def sub(self, replacement: str, text: str) -> str:
        self.scanned.append(len(text))
        return self.pattern.sub(replacement, text)


@pytest.fixture
def backtick_scans(monkeypatch: pytest.MonkeyPatch) -> _CountingPattern:
    # The checker imports this module by its bare name, so patch that object.
    anchors = sys.modules["citation_anchors"]
    counter = _CountingPattern(vars(anchors)["_BACKTICK_SPAN"])
    monkeypatch.setattr(anchors, "_BACKTICK_SPAN", counter)
    return counter


def _crafted_line(count: int, tag: str) -> str:
    # Each citation gets a backtick run of its own length, so no run closes. The
    # tag makes the line unique, so no other test left it in the cache.
    return tag + "".join(f" {TARGET}:3 {'`' * i} magic_token" for i in range(1, count + 1))


@pytest.mark.parametrize("citations", [2, 10, 40])
def test_a_line_is_scanned_a_fixed_number_of_times_for_any_citation_count(
    backtick_scans: _CountingPattern, tmp_path: Path, citations: int
) -> None:
    text = [_crafted_line(citations, f"{tmp_path.name}x{number}") for number in range(LINES)]

    stale_citations_in_doc(tmp_path, "\n".join(text) + "\n")

    whole_line_scans = [size for size in backtick_scans.scanned if size >= len(text[0])]
    expect_equal(len(whole_line_scans), PASSES_PER_LINE * LINES)


def test_each_citation_on_a_long_line_keeps_its_own_anchor(tmp_path: Path) -> None:
    """Every second citation names a token that is not at the cited line."""
    names = ["magic_token", "wrong_token"] * 20
    line = " ".join(f"{TARGET}:3 `{name}`." for name in names)

    findings = stale_citations_in_doc(tmp_path, line + "\n")

    expect_equal(len(findings), names.count("wrong_token"))
