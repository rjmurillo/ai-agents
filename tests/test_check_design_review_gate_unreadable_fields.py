"""The design review gate shows each verdict, and is strict about a field it cannot read.

It names each field to repair. In frontmatter that is not valid YAML, a blocking word
cannot hide.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
import yaml

from tests.lib.design_review_gate import REVIEW, run_gate
from tests.lib.expectations import expect_equal, expect_in

if TYPE_CHECKING:
    from pathlib import Path


def test_a_status_of_many_lines_is_shown_on_one_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    frontmatter = "status: |\n  fine\n  ::error::forged\npriority: P2"
    expect_equal(run_gate(tmp_path, frontmatter), 0)
    expect_in(f"[OK] {REVIEW}: FINE ::ERROR::FORGED\n", capsys.readouterr().out)


@pytest.mark.parametrize(("escape", "shown"), [("\\uD83D ", "\\ud83d "), ("\\e[31m", "\\x1b[31M")])
def test_a_character_that_cannot_be_printed_is_shown_as_an_escape(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], escape: str, shown: str
) -> None:
    expect_equal(run_gate(tmp_path, f'status: "{escape}APPROVED"\npriority: P1'), 0)
    expect_in(f"[OK] {REVIEW}: {shown}APPROVED\n", capsys.readouterr().out)


@pytest.mark.parametrize(
    ("frontmatter", "shown"),
    [
        ('"status": BLOCKED', "not set"),
        ('"status": REJECTED\npriority: P2', "P2"),
        ("status: REJECTED (x)\npriority: P0", "P0"),
        ('"status": REJECTED\npriority: soon or later', "cannot be read"),
    ],
)
def test_an_advisory_review_shows_its_priority(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], frontmatter: str, shown: str
) -> None:
    expect_equal(run_gate(tmp_path, frontmatter), 0)
    expect_in(f"Does not block (priority: {shown}).", capsys.readouterr().out)


def test_a_readable_low_priority_is_shown_for_a_tagged_review(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    expect_equal(run_gate(tmp_path, "status: !!str BLOCKED\npriority: !!str P2"), 0)
    expect_in("Does not block (priority: P2).", capsys.readouterr().out)


@pytest.mark.parametrize(
    "frontmatter",
    [
        pytest.param('status: "BLOCK\\x45D"\npriority: P1\nnote: a: b', id="escaped-letter"),
        pytest.param('"st\\x61tus": x\npriority: P1\nnote: a: b', id="escaped-key"),
        pytest.param('status: !!str x\npriority: P1\nn: "\\UFFFFFFFF"', id="impossible-character"),
    ],
)
def test_an_escape_in_bad_yaml_makes_the_status_unreadable(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], frontmatter: str
) -> None:
    expect_equal(run_gate(tmp_path, frontmatter), 1)
    shown = capsys.readouterr().out
    expect_in(f"[BLOCKED] {REVIEW}: (unreadable)\n", shown)
    expect_in("The gate cannot read the status", shown)


def test_an_unreadable_status_at_a_low_priority_asks_for_changes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    expect_equal(run_gate(tmp_path, 'status: "\\x42"\npriority: P2\nnote: a: b'), 0)
    expect_in(f"[ADVISORY] {REVIEW}: (unreadable)\n", capsys.readouterr().out)


@pytest.mark.parametrize(
    ("frontmatter", "field"),
    [
        ("status: BLOCKED\nPriority: very high", "priority"),
        ("status: BLOCKED\nPriority: P1", "priority"),
        ("status: APPROVED\nStatus: BLOCKED\npriority: P1", "status"),
        ("Status: APPROVED (x)\nwas: BLOCKED\npriority: P1\nnote: a: b", "status"),
        ("Status: BLOCKED\npriority: P1 (urgent)", "status or the priority"),
        ("status: !!str BLOCKED\npriority: P2\nPriority: P0", "status or the priority"),
        ("status: APPROVED\nStatus: x\npriority: P1 (x)\nn: a: b \\", "status or the priority"),
    ],
)
def test_a_block_by_the_second_look_names_each_field_to_repair(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], frontmatter: str, field: str
) -> None:
    expect_equal(run_gate(tmp_path, frontmatter), 1)
    expect_in(f"The gate cannot read the {field}.", capsys.readouterr().out)


@pytest.mark.parametrize(
    ("frontmatter", "body"),
    [
        pytest.param('"PR": 1\npriority: P1', "REJECTED", id="advisory-verdict-of-the-body"),
        pytest.param("status: BLOCKED\npriority: !!str P2", "", id="tagged-low-priority"),
    ],
)
def test_the_flat_reader_alone_still_blocks(tmp_path: Path, frontmatter: str, body: str) -> None:
    expect_equal(run_gate(tmp_path, frontmatter, f"\n**Verdict**: {body}\n"), 1)


@pytest.mark.parametrize(
    "priority",
    ["P1 (urgent)", "[P0]", "{level: P0}", "!!str P1 (urgent)", "!P1", "!high", "[]", "\n- P1"],
)
@pytest.mark.parametrize("status", ["NEEDS_CHANGES", "!!str NEEDS_CHANGES"])
def test_an_unreadable_priority_counts_as_p0_for_a_plain_or_tagged_status(
    tmp_path: Path, status: str, priority: str
) -> None:
    expect_equal(run_gate(tmp_path, f"status: {status}\npriority: {priority}"), 1)


@pytest.mark.parametrize(
    ("frontmatter", "expected"),
    [
        pytest.param("status: !!str BLOCKED\npriority: P1", 1, id="tag"),
        pytest.param('status: "BLOCKED\npriority: P1', 1, id="quote-without-an-end"),
        pytest.param("status: &s BLOCKED\npriority: P1", 1, id="anchor"),
        pytest.param("was: &s BLOCKED\nstatus: *s\npriority: P1", 1, id="alias"),
        pytest.param("status:\n  BLOCKED\npriority: P1", 1, id="next-line"),
        pytest.param('"status": BLOCKED\npriority: P1', 1, id="quoted-key"),
        pytest.param('status: "BLOCK\\x45D"\npriority: P1', 1, id="escaped-letter"),
        pytest.param("status: !!str BLOCKED\npriority: [P0]", 1, id="unreadable-priority"),
        pytest.param("status: !!str BLOCKED\npriority: P2", 0, id="advisory-priority"),
        pytest.param("status: !!str BLOCKED", 0, id="no-priority"),
        pytest.param("status: !!str APPROVED\npriority: P1", 0, id="approved"),
        pytest.param("status: !!str REJECTED\npriority: P1", 0, id="advisory-verdict"),
        pytest.param("!!str status: BLOCKED\npriority: P1", 1, id="tagged-key"),
        pytest.param("&k status: BLOCKED\npriority: P1", 1, id="anchored-key"),
        pytest.param('"st\\x61tus": BLOCKED\npriority: P1', 1, id="escaped-key"),
        pytest.param("k: &k status\n*k : BLOCKED\npriority: P1", 1, id="alias-as-a-key"),
        pytest.param("Status: BLOCKED\nstatus: APPROVED\npriority: P1", 1, id="two-letter-cases"),
        pytest.param("status:\n- APPROVED\n- BLOCKED\npriority: P1", 1, id="later-list-item"),
        pytest.param("status: [APPROVED,\n  BLOCKED]\npriority: P1", 1, id="later-flow-item"),
        pytest.param("z: &z BLOCKED\nstatus: [*z]\npriority: P1", 1, id="alias-in-a-list"),
        pytest.param('status:\n- "BLOCK\\x45D"\npriority: P1', 1, id="escape-in-a-list"),
        pytest.param("status:\n-\n  BLOCKED\npriority: P1", 1, id="lone-dash"),
        pytest.param('status: "\n  BLOCKED"\npriority: P1', 1, id="lone-quote"),
        pytest.param("? status # note\n: BLOCKED\npriority: P1", 1, id="explicit-key-and-comment"),
        pytest.param("status: >-\n  BLOCKED\npriority: P1", 1, id="folded"),
        pytest.param("status: !blocked\npriority: P1", 1, id="word-as-a-tag"),
        pytest.param("status: [APPROVED]\nwas: BLOCKED\npriority: P1", 1, id="any-mention"),
        pytest.param(
            "status: APPROVED\nwas: BLOCKED\npriority: P1", 0, id="plain-status-is-trusted"
        ),
        pytest.param(
            '"PR": 1\nstatus: APPROVED\nwas: BLOCKED\npriority: P1',
            1,
            id="another-key-is-not-plain",
        ),
        pytest.param("status: !!str BLOCKED\nPriority: P1", 1, id="capital-priority"),
        pytest.param('"title": "x"\npriority: P1', 0, id="no-status"),
        pytest.param("status: __BLOCKED__\npriority: __P1__", 1, id="underscores"),
        pytest.param("status: !!str BLOCKED\npriority: very high", 1, id="two-word-priority"),
        pytest.param("status : APPROVED\nwas: BLOCKED\npriority: P1", 0, id="space-after-the-key"),
        pytest.param(
            "status: APPROVED\u2028Status: BLOCKED\npriority: P1", 1, id="unicode-line-break"
        ),
    ],
)
def test_a_block_that_is_not_valid_yaml_cannot_hide_a_blocking_status(
    tmp_path: Path, frontmatter: str, expected: int
) -> None:
    broken = f"{frontmatter}\nnote: a: b: c"
    with pytest.raises(yaml.YAMLError):
        yaml.safe_load(broken)
    expect_equal(run_gate(tmp_path, broken), expected)
