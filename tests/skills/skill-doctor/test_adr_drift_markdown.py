"""How the ADR scan reads Markdown and frontmatter: notes left open on PR #7738."""

from __future__ import annotations

import adr_text
import pytest
from adr_drift_helpers import adr_path, kinds, scan, seeded_repo
from adr_drift_helpers import adr_text as adr_body

from tests.lib.expectations import expect, expect_equal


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
    expect_equal(_live(*lines), live)


@pytest.mark.parametrize("fence", ["```", "~~~"])
def test_a_fence_marker_inside_a_comment_does_not_open_a_fence(fence):
    expect_equal(_live("<!--", fence, "-->", "after"), ["after"])


@pytest.mark.parametrize(
    ("line", "live"),
    [
        ("Example <!-- [old](ADR-009-a.md) --> end", "Example  end"),
        ("a <!-- x --> b <!-- y --> c", "a  b  c"),
        ("Write `<!--` then `-->` here", "Write `<!--` then `-->` here"),
        ("An unclosed <!-- stays text", "An unclosed <!-- stays text"),
        ("a <!-- [old](ADR-009-a.md) ` --> `b", "a  `b"),
        ("a <!-- ` --> b <!-- [old](ADR-009-a.md) --> `c`", "a  b  `c`"),
        ("Write `` <!-- `` then `-->` here", "Write `` <!-- `` then `-->` here"),
        ("Write `` ` <!-- `` then --> here", "Write `` ` <!-- `` then --> here"),
        ("a `` b <!-- x --> ` c", "a `` b  ` c"),
    ],
    ids=[
        "one",
        "two",
        "code-span",
        "unclosed",
        "backtick-inside",
        "backtick-inside-the-first",
        "double-backtick",
        "backtick-in-a-double-span",
        "unpaired-runs",
    ],
)
def test_a_comment_after_visible_text_is_cut_when_it_closes_on_that_line(line, live):
    expect_equal(_live(line, "after"), [live, "after"])


def _status(*lines: str) -> str:
    front, _, start = adr_text.parse_frontmatter(lines)
    return str(adr_text.doc_status(front, lines, start))


def test_a_comment_only_frontmatter_status_is_empty():
    lines = ("---", "status: # Not set here", "---", "## Status", "", "Accepted")
    expect_equal(_status(*lines), "accepted")


@pytest.mark.parametrize(
    ("raw", "value"),
    [
        ('["ADR-001 # prior", "ADR-003"]', ['"ADR-001 # prior"', '"ADR-003"']),
        ("'ADR-001 # it''s' # note", "'ADR-001 # it''s'"),
        ('"ADR-001 \\" # prior" # note', '"ADR-001 \\" # prior"'),
        ("it's done # note", "it's done"),
    ],
    ids=["flow-list", "doubled-quote", "escaped-quote", "apostrophe-in-plain-text"],
)
def test_a_hash_inside_a_quoted_frontmatter_value_is_not_a_comment(raw, value):
    front, _, _ = adr_text.parse_frontmatter(["---", f"supersedes: {raw}", "---"])
    expect_equal(front["supersedes"], value)


def test_frontmatter_longer_than_80_lines_is_still_frontmatter():
    lines = ["---", "status: superseded", *[f"k{i}: v" for i in range(90)], "---", "# Title"]
    front, _, start = adr_text.parse_frontmatter(lines)
    expect_equal((front.get("status"), start), ("superseded", len(lines) - 1))


@pytest.mark.parametrize("padding", [0, 90], ids=["short", "long"])
def test_a_rule_above_a_paragraph_is_not_frontmatter(padding):
    lines = ["---", "", "# ADR-002: Title", "", "We use a queue", *[""] * padding, "---", "After"]
    expect_equal(adr_text.parse_frontmatter(lines), ({}, {}, 0))


def test_a_flow_list_over_several_lines_keeps_the_frontmatter():
    lines = ["---", "status: accepted", "tags: [", "api,", "queue", "]", "---", "# Title"]
    front, _, start = adr_text.parse_frontmatter(lines)
    expect_equal((front.get("status"), start), ("accepted", len(lines) - 1))


@pytest.mark.parametrize(
    ("lines", "status"),
    [
        (["Status: Proposed", "", "## Status", "", "Accepted"], "accepted"),
        (
            ["Status: Proposed", "", "## Status", "", "- Superseded by ADR-5"],
            "- superseded by adr-5",
        ),
        (["Status: Accepted", "", "## Status of the move", "", "Two services remain."], "accepted"),
        (["Status: Accepted", "", "## Status", "", "## Context"], "accepted"),
        (["## Status", "", "Pending review"], "pending review"),
        (["Status: Accepted", "", "## Status codes", "", "Deprecated ones: 410."], "accepted"),
        (["Status: Proposed", "", "## Status: ##", "", "Accepted"], "accepted"),
        (["## Status and date", "", "Accepted"], "accepted"),
        (["Status: Draft", "## Status codes", "410", "## Status", "Accepted"], "accepted"),
        (["Status: Draft", "## Status", "## Status codes", "Rejected ones: 410"], "draft"),
    ],
    ids=[
        "section-wins",
        "bulleted",
        "prose-section",
        "empty-section",
        "section-only",
        "other-topic",
        "closed-heading",
        "longer-heading-only",
        "other-topic-first",
        "other-topic-after-empty-section",
    ],
)
def test_a_status_section_wins_over_an_inline_status(lines, status):
    expect_equal(_status(*lines), status)


@pytest.mark.parametrize(
    ("status", "checked"),
    [
        ('"❌ Superseded"', False),
        ('"❌"', False),
        ('"✅ Accepted"', True),
        ('"<span>Accepted</span>"', True),
        ('"<b>Superseded</b>"', False),
        ('""', True),
    ],
    ids=[
        "emoji-superseded",
        "symbol-only",
        "emoji-accepted",
        "tag-accepted",
        "tag-superseded",
        "blank",
    ],
)
def test_only_a_blank_or_active_status_has_its_citations_checked(tmp_path, capsys, status, checked):
    text = adr_body(1, status=status, body="See `src/gone.py`.").split("## Status")[0]
    text += "## Context\n\nSee `src/gone.py`.\n"
    repo = seeded_repo(tmp_path / "repo", {adr_path(1): text, "src/keep.py": "x\n"})

    expect_equal(bool(kinds(scan(capsys, repo), "adr-cited-path-missing")), checked)


@pytest.mark.parametrize(
    ("citing", "fix"),
    [
        ("docs/adr", "Point the link at docs/adr/ADR-001-mine.md, the file that holds ADR-1."),
        (
            "docs/architecture",
            (
                "Several files hold ADR-1: docs/adr/ADR-001-mine.md,"
                " docs/decisions/ADR-001-other.md. Point the link at the record the text means."
            ),
        ),
    ],
    ids=["linked-folder", "ambiguous"],
)
def test_a_broken_link_fix_never_picks_another_folders_record_by_order(
    tmp_path, capsys, citing, fix
):
    files = {
        "docs/decisions/ADR-001-other.md": adr_body(1),
        "docs/adr/ADR-001-mine.md": adr_body(1),
        f"{citing}/ADR-002-citing.md": adr_body(2, body="[x](ADR-001-old.md)"),
    }

    (found,) = kinds(scan(capsys, seeded_repo(tmp_path / "repo", files)), "adr-broken-link")

    expect_equal(found["suggested_fix"], fix)


@pytest.mark.parametrize(
    "line",
    [
        "[Decision](<ADR-002-use queue.md>)",
        '[Decision](<ADR-002-use queue.md> "title")',
        "[Decision]: <ADR-002-use queue.md>",
    ],
    ids=["inline", "titled", "reference"],
)
def test_an_angle_bracket_destination_may_hold_spaces(line):
    expect_equal(adr_text.link_targets(line), ["ADR-002-use queue.md"])
    expect_equal(adr_text.adr_refs(line, include_paths=False), [(2, "ADR-002-use queue.md")])


@pytest.mark.parametrize("h1", ["#\tADR-002: Title", "#\t2. Title"], ids=["adr", "numbered"])
def test_an_h1_with_a_tab_after_the_marker_is_checked(tmp_path, capsys, h1):
    repo = seeded_repo(tmp_path / "repo", {adr_path(1): adr_body(1, h1=h1)})

    found = kinds(scan(capsys, repo), "adr-title-number-mismatch")
    expect(found, "the H1 names another number, so the scan reports it")
