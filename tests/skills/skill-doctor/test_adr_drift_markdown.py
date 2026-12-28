"""How the ADR scan reads Markdown and frontmatter: notes left open on PR #7738."""

from __future__ import annotations

import adr_text
import pytest


def _live(*lines: str) -> list[str]:
    return [text for _, text in adr_text.prose_lines(lines)]


@pytest.mark.parametrize(
    ("lines", "live"),
    [
        (["````", "```", "[x](ADR-009-a.md)", "```", "````", "after"], ["after"]),
        (["````", "```", "inside", "````", "after"], ["after"]),
        (["```", "~~~", "inside", "```", "after"], ["after"]),
        (["```", "```python", "inside", "```", "after"], ["after"]),
        (["~~~", "inside", "~~~~", "after"], ["after"]),
        (["``` a `tick` ```", "after"], ["``` a `tick` ```", "after"]),
    ],
    ids=["example", "shorter", "other-char", "info-string", "longer-close", "one-line-code"],
)
def test_a_fence_closes_only_on_a_matching_fence(lines, live):
    assert _live(*lines) == live


@pytest.mark.parametrize("fence", ["```", "~~~"])
def test_a_fence_marker_inside_a_comment_does_not_open_a_fence(fence):
    assert _live("<!--", fence, "-->", "after") == ["after"]


@pytest.mark.parametrize(
    ("line", "live"),
    [
        ("Example <!-- [old](ADR-009-a.md) --> end", "Example  end"),
        ("a <!-- x --> b <!-- y --> c", "a  b  c"),
        ("Write `<!--` then `-->` here", "Write `<!--` then `-->` here"),
        ("An unclosed <!-- stays text", "An unclosed <!-- stays text"),
    ],
    ids=["one", "two", "code-span", "unclosed"],
)
def test_a_comment_after_visible_text_is_cut_when_it_closes_on_that_line(line, live):
    assert _live(line, "after") == [live, "after"]
