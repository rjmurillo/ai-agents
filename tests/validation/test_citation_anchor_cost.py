"""A long citation line is scanned a fixed number of times (issue #7904).

``_same_line_segment`` and ``_anchor_candidates`` run once per citation. Each
used to run ``_BACKTICK_SPAN`` over the whole line again, so 160 citations on
one line took about 20 seconds. The scan counts below are the real guard. The
wall-clock budget is loose on purpose, so a busy runner does not fail it.
"""

from __future__ import annotations

import re
import time
from collections.abc import Iterator

import pytest

# Imported first: it puts scripts/validation on sys.path for citation_anchors.
from scripts.validation import check_citation_freshness  # noqa: F401
from scripts.validation import citation_anchors as anchors
from tests.validation.citation_freshness_helpers import TARGET

CITATIONS = 160
BUDGET_SECONDS = 5.0


class _CountingPattern:
    """Delegate to a compiled pattern and count each whole-text pass."""

    def __init__(self, pattern: re.Pattern[str]) -> None:
        self._pattern = pattern
        self.passes = 0

    def finditer(self, text: str) -> Iterator[re.Match[str]]:
        self.passes += 1
        return self._pattern.finditer(text)

    def sub(self, replacement: str, text: str) -> str:
        self.passes += 1
        return self._pattern.sub(replacement, text)


@pytest.fixture(autouse=True)
def _cold_caches() -> Iterator[None]:
    anchors._split_tokens.cache_clear()
    anchors._line_harvest.cache_clear()
    yield
    anchors._split_tokens.cache_clear()
    anchors._line_harvest.cache_clear()


@pytest.fixture
def backtick_passes(monkeypatch: pytest.MonkeyPatch) -> _CountingPattern:
    counter = _CountingPattern(anchors._BACKTICK_SPAN)
    monkeypatch.setattr(anchors, "_BACKTICK_SPAN", counter)
    return counter


def _crafted_line(count: int) -> str:
    """Give each citation a backtick run of its own length, so no run closes."""
    return "".join(f"{TARGET}:{i} {'`' * i} token_{i} " for i in range(1, count + 1))


def _segments(line: str) -> list[str]:
    matches = list(anchors._CITATION.finditer(line))
    return [anchors._same_line_segment(line, matches, i) for i in range(len(matches))]


@pytest.mark.parametrize("count", [2, 7, 40])
def test_segments_scan_the_line_once_for_any_citation_count(
    backtick_passes: _CountingPattern, count: int
) -> None:
    segments = _segments(_crafted_line(count))

    assert len(segments) == count
    assert backtick_passes.passes == 1


def test_one_citation_needs_no_scan(backtick_passes: _CountingPattern) -> None:
    line = _crafted_line(1)

    assert _segments(line) == [line]
    assert backtick_passes.passes == 0


def test_a_neighbor_line_is_harvested_once_for_every_citation(
    backtick_passes: _CountingPattern,
) -> None:
    neighbor = _crafted_line(20)

    harvests = [
        anchors._anchor_candidates([neighbor], f"{TARGET}:{number}") for number in range(1, 21)
    ]

    assert all("token_7" in harvest for harvest in harvests)
    # One pass collects the spans and one masks them.
    assert backtick_passes.passes == 2


def test_cached_harvest_still_drops_only_the_citation_being_checked() -> None:
    """The cache holds raw spans; the per-citation filter must stay outside it."""
    line = f'see "{TARGET}" and `magic_token`'

    assert anchors._anchor_candidates([line], TARGET) == ["magic_token"]
    assert anchors._anchor_candidates([line], "magic_token") == []


def test_segments_rejoin_to_the_line_and_keep_their_own_citation() -> None:
    line = _crafted_line(40)
    segments = _segments(line)

    assert "".join(segments) == line
    for number, segment in enumerate(segments, start=1):
        assert f"{TARGET}:{number} " in segment


def test_many_citations_on_adjacent_lines_finish_inside_the_budget() -> None:
    line = _crafted_line(CITATIONS)
    matches = list(anchors._CITATION.finditer(line))

    started = time.perf_counter()
    for index, match in enumerate(matches):
        segment = anchors._same_line_segment(line, matches, index)
        anchors._anchor_candidates([line, segment, line], match.group(0))
    elapsed = time.perf_counter() - started

    assert len(matches) == CITATIONS
    assert elapsed < BUDGET_SECONDS
