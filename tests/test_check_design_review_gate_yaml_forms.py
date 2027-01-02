"""The design review gate reads a status that only a YAML parser can read.

The gate took ``status: !!str BLOCKED`` for an unknown word, so a review that
ADR-051 blocks passed. PyYAML says what each of the ``_FORMS`` holds.
"""

from __future__ import annotations

from string import Template
from typing import TYPE_CHECKING

import pytest
import yaml

from tests.lib.design_review_gate import REVIEW, run_gate
from tests.lib.expectations import expect_equal, expect_in

if TYPE_CHECKING:
    from pathlib import Path

_FORMS = {
    "tag": "status: !!str $S\npriority: $P",
    "tag-and-quotes": 'status: !!str "$S"\npriority: $P',
    "tag-and-comment": "status: !!str $S  # APPROVED | NEEDS_CHANGES | BLOCKED\npriority: $P",
    "non-specific-tag": "status: ! $S\npriority: $P",
    "both-tagged": "status: !!str $S\npriority: !!str $P",
    "anchor": "status: &s $S\npriority: $P",
    "alias": "was: &s $S\nstatus: *s\npriority: $P",
    "alias-to-a-key": "{&s $S : 1, status: *s, priority: $P}",
    "next-line": "status:\n  $S\npriority: $P",
    "folded": "status: >-\n  $S\npriority: $P",
    "literal": "status: |\n  $S\npriority: $P",
    "escaped-line-break": 'status: "$S\\\n  "\npriority: $P',
    "quoted-key": '"status": $S\npriority: $P',
    "explicit-key": "? status\n: $S\npriority: $P",
    "indented-block": "  status: $S\n  priority: $P",
    "flow-mapping": "{status: $S, priority: $P}",
    "merge-key": "base: &b\n  status: $S\n<<: *b\npriority: $P",
}

_BODIES = {"no-body-verdict": "", "approving-body": "\n**Verdict**: APPROVED\n"}


def _fill(form: str, status: str, priority: str) -> str:
    text = Template(form).substitute(S=status, P=priority)
    loaded = yaml.safe_load(text)
    expect_equal((loaded["status"].strip(), loaded["priority"]), (status, priority))
    return text


@pytest.mark.parametrize("body", _BODIES.values(), ids=_BODIES)
@pytest.mark.parametrize("verdict", [("BLOCKED", "P1"), ("NEEDS_CHANGES", "P0")], ids="-".join)
@pytest.mark.parametrize("form", _FORMS.values(), ids=_FORMS)
def test_a_blocking_status_blocks_in_each_yaml_form(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    form: str,
    verdict: tuple[str, str],
    body: str,
) -> None:
    status, priority = verdict
    expect_equal(run_gate(tmp_path, _fill(form, status, priority), body), 1)
    shown = capsys.readouterr().out
    expect_in(f"[BLOCKED] {REVIEW}: {status}\n", shown)
    expect_in("The gate cannot read the status", shown)


@pytest.mark.parametrize(
    "case",
    [("APPROVED", "P1", "OK"), ("REJECTED", "P0", "ADVISORY"), ("BLOCKED", "P2", "ADVISORY")],
    ids="-".join,
)
@pytest.mark.parametrize("form", _FORMS.values(), ids=_FORMS)
def test_a_review_that_adr_051_lets_through_passes_in_each_yaml_form(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    form: str,
    case: tuple[str, str, str],
) -> None:
    status, priority, label = case
    expect_equal(run_gate(tmp_path, _fill(form, status, priority)), 0)
    expect_in(f"[{label}] {REVIEW}: {status}\n", capsys.readouterr().out)


@pytest.mark.parametrize(
    "frontmatter",
    [
        pytest.param('status: "BLO\\\n  CKED"\npriority: P1', id="split-word"),
        pytest.param('status: "BLOCK\\x45D"\npriority: P1', id="escaped-letter"),
        pytest.param("status: !!str blocked\npriority: p1", id="lower-case"),
        pytest.param("status: APPROVED\nstatus: BLOCKED\npriority: P1", id="last-key-wins"),
        # safe_load rejects these two, but each still says BLOCKED at P1.
        pytest.param("status: !verdict BLOCKED\npriority: P1", id="unknown-tag"),
        pytest.param("status: !!str BLOCKED\npriority: P1\ndate: 2027-13-45", id="impossible-date"),
        pytest.param("status: BLOCKED (see below)\npriority: P1", id="text-after-the-word"),
        pytest.param("status: [BLOCKED]\npriority: P1", id="list"),
        pytest.param("status:\n- BLOCKED\npriority: P1", id="list-at-column-1"),
        pytest.param("status: [APPROVED, BLOCKED]\npriority: P1", id="later-list-item"),
        pytest.param("status: {verdict: BLOCKED}\npriority: P1", id="mapping"),
        pytest.param("status: &a [*a, BLOCKED]\npriority: P1", id="list-inside-itself"),
        pytest.param("status: !BLOCKED\npriority: P1", id="word-as-a-tag"),
        pytest.param('status: !BLOCKED ""\npriority: P1', id="word-as-a-tag-of-nothing"),
        pytest.param("status: !BLOCKED (see below)\npriority: P1", id="word-as-a-tag-of-a-note"),
        pytest.param('"status": &BLOCKED\npriority: P1', id="word-as-an-anchor"),
        pytest.param("status: !pass\n- BLOCKED\npriority: P1", id="tag-before-a-list"),
        pytest.param("status: &pass\n- BLOCKED\npriority: P1", id="anchor-before-a-list"),
        pytest.param('status: APPROVED\n"status":\n- BLOCKED\npriority: P1', id="last-list-wins"),
        pytest.param("status: __BLOCKED__\npriority: P1", id="underscores"),
        pytest.param("status: **BLOCKED**\npriority: P1", id="markdown-bold"),
        pytest.param("status: *BLOCKED*\npriority: P1", id="markdown-italic"),
        pytest.param("status: ''BLOCKED''\npriority: P1", id="two-single-quotes"),
        pytest.param("Status: BLOCKED\nPriority: P1", id="capital-keys"),
        pytest.param("status: !!str BLOCKED\nStatus: APPROVED\npriority: P1", id="two-statuses"),
        pytest.param(
            "status: APPROVED\nStatus: BLOCKED\npriority: P1", id="second-of-two-statuses"
        ),
        pytest.param("status: !!str BLOCKED\npriority: P1\nPriority: P3", id="two-priorities"),
        pytest.param("reviewer: architect\n  status: BLOCKED\npriority: P1", id="indented-key"),
        pytest.param("status: BLOCKED\n  priority: P1", id="indented-priority"),
        pytest.param('status: !!str BLOCKED\npriority: !P1 ""', id="priority-as-a-tag"),
        pytest.param("- status: BLOCKED\n- priority: P1", id="list-of-fields"),
        pytest.param(
            "status: !!str BLOCKED\npriority: P1\nn: " + "[" * 3000 + "]" * 3000, id="deep-nesting"
        ),
        pytest.param("[status: BLOCKED, priority: P1]", id="flow-list-of-fields"),
        pytest.param("[priority: P1, status: BLOCKED]", id="flow-list-priority-first"),
        pytest.param("status: [REJECTED, BLOCKED]\npriority: P1", id="worst-list-item-wins"),
        pytest.param("status: !!str BLOCKED\npriority: P2 or P0", id="two-word-priority"),
        pytest.param("status: blocked (see x)\npriority: P1", id="lower-case-and-a-note"),
        pytest.param('status: !review:blocked ""\npriority: P1', id="last-word-of-a-tag"),
        pytest.param("status: {BLOCKED: reason}\npriority: P1", id="word-as-a-mapping-key"),
        pytest.param('"status ": BLOCKED\npriority: P1', id="space-in-the-key"),
        pytest.param(
            "status: !!str BLOCKED\npriority: P2\nPriority: very high",
            id="second-of-two-priorities",
        ),
        pytest.param("status: !!str # c\n  &BLOCKED x\npriority: P1", id="anchor-after-a-comment"),
        pytest.param("? [a]\n: x\nstatus: !!str BLOCKED\npriority: P1", id="list-as-a-key"),
        pytest.param(
            "base: &b {status: BLOCKED}\n<<: [*b, 5]\npriority: P1", id="merge-key-that-fails"
        ),
    ],
)
def test_other_spellings_of_a_blocking_status_block(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], frontmatter: str
) -> None:
    expect_equal(run_gate(tmp_path, frontmatter), 1)
    expect_in(f"[BLOCKED] {REVIEW}: BLOCKED\n", capsys.readouterr().out)


@pytest.mark.parametrize(
    "frontmatter",
    [
        pytest.param(
            "status: !!str APPROVED\npriority: P1\nexample: {status: BLOCKED}", id="nested-status"
        ),
        pytest.param(
            "status: APPROVED (round 2)\npriority: P1\nprevious: BLOCKED", id="another-field"
        ),
        pytest.param('status: APPROVED\n"PR": 1\npriority: P2\nprevious: BLOCKED', id="quoted-key"),
        pytest.param("status: !!str APPROVED  # was: BLOCKED\npriority: P1", id="comment"),
        pytest.param("status: BLOCKED\nstatus: APPROVED\npriority: P0", id="last-key-wins"),
        pytest.param("status: !!str BLOCKED", id="no-priority"),
        pytest.param("status: APPROVED (was BLOCKED)\npriority: P1", id="later-word"),
    ],
)
def test_a_blocking_word_elsewhere_does_not_block(tmp_path: Path, frontmatter: str) -> None:
    expect_equal(run_gate(tmp_path, frontmatter), 0)


@pytest.mark.parametrize(
    "frontmatter",
    [
        pytest.param("status: APPROVED\npriority: P1\nn: !!int x", id="wrong-number"),
        pytest.param(
            "status: !!str APPROVED\npriority: P1\ndate: !!timestamp soon", id="wrong-date"
        ),
        pytest.param(
            '"title": Design review: caching\n"status": "APPROVED"\npriority: P1', id="colon"
        ),
        pytest.param(
            "status: Accepted (round 2)\npriority: P1\nnote: a: b", id="text-after-the-word"
        ),
        pytest.param("status:\n- APPROVED\npriority: P1\nnote: a: b", id="list"),
        pytest.param("status: **APPROVED**\npriority: P1", id="markdown-bold"),
        pytest.param("status: APPROVED in C:\\x\npriority: P1", id="backslash"),
        pytest.param("status: BLOCKED\npriority: 'P2'", id="quoted-low-priority"),
        pytest.param(
            "status: !!str  # !BLOCKED\n  APPROVED\npriority: P1", id="comment-after-a-tag"
        ),
        pytest.param('status: !!str ""\npriority: P1', id="tag-of-nothing"),
        pytest.param('"status":\npriority: P1', id="no-value"),
        pytest.param("status: UNREADABLE\npriority: P1", id="unknown-word"),
        pytest.param("status: !!str BLOCKED\npriority: P2\nPriority:", id="empty-second-priority"),
        pytest.param('"status":\npriority: P1\nnote: a: b', id="no-value-in-bad-yaml"),
        pytest.param('"priority": P1\nnote: a: b\nstatus:', id="no-value-at-the-end"),
    ],
)
def test_a_review_without_a_blocking_status_passes_in_odd_yaml(
    tmp_path: Path, frontmatter: str
) -> None:
    expect_equal(run_gate(tmp_path, frontmatter), 0)


@pytest.mark.parametrize(
    "status",
    ["status:", 'status: !!str ""', '"status":', "status: &a\nn: a: b", "status: >-\nn: a: b"],
)
@pytest.mark.parametrize(("body", "expected"), [("BLOCKED", 1), ("APPROVED", 0)])
def test_a_status_without_a_value_leaves_the_verdict_to_the_body(
    tmp_path: Path, status: str, body: str, expected: int
) -> None:
    frontmatter = f'"PR": 1\n{status}\npriority: P1'
    expect_equal(run_gate(tmp_path, frontmatter, f"\n**Verdict**: {body}\n"), expected)


@pytest.mark.parametrize("status", ["APPROVED", "!!str APPROVED"])
def test_a_status_outranks_the_verdict_of_the_body(tmp_path: Path, status: str) -> None:
    frontmatter = f"status: {status}\npriority: P1"
    expect_equal(run_gate(tmp_path, frontmatter, "\n**Verdict**: BLOCKED\n"), 0)
