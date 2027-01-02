"""The design review gate reads a status that only a YAML parser can read.

The gate took ``status: !!str BLOCKED`` for an unknown word, so a review that
ADR-051 blocks passed. PyYAML says what each of the ``_FORMS`` holds.
"""

from __future__ import annotations

import runpy
from pathlib import Path
from string import Template

import pytest
import yaml

from tests.lib.expectations import expect_equal, expect_in

_REPO_ROOT = Path(__file__).resolve().parents[1]
_GATE = _REPO_ROOT / ".github" / "scripts" / "check_design_review_gate.py"
_REVIEW = ".project-toolkit/architecture/DESIGN-REVIEW-sample.md"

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


@pytest.fixture(autouse=True)
def _workflow_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITHUB_WORKSPACE", str(_REPO_ROOT))
    monkeypatch.delenv("GITHUB_OUTPUT", raising=False)


def _run_gate(tmp_path: Path, frontmatter: str, body: str = "") -> int:
    review = tmp_path / _REVIEW
    review.parent.mkdir(parents=True)
    review.write_text(f"---\n{frontmatter}\n---\n\n# Review\n{body}", encoding="utf-8")
    return runpy.run_path(str(_GATE))["main"](["--base-dir", str(tmp_path)])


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
    expect_equal(_run_gate(tmp_path, _fill(form, status, priority), body), 1)
    shown = capsys.readouterr().out
    expect_in(f"[BLOCKED] {_REVIEW}: {status}\n", shown)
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
    expect_equal(_run_gate(tmp_path, _fill(form, status, priority)), 0)
    expect_in(f"[{label}] {_REVIEW}: {status}\n", capsys.readouterr().out)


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
    expect_equal(_run_gate(tmp_path, frontmatter), 1)
    expect_in(f"[BLOCKED] {_REVIEW}: BLOCKED\n", capsys.readouterr().out)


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
    expect_equal(_run_gate(tmp_path, frontmatter), 0)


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
    expect_equal(_run_gate(tmp_path, frontmatter), 0)


@pytest.mark.parametrize(
    "status",
    ["status:", 'status: !!str ""', '"status":', "status: &a\nn: a: b", "status: >-\nn: a: b"],
)
@pytest.mark.parametrize(("body", "expected"), [("BLOCKED", 1), ("APPROVED", 0)])
def test_a_status_without_a_value_leaves_the_verdict_to_the_body(
    tmp_path: Path, status: str, body: str, expected: int
) -> None:
    frontmatter = f'"PR": 1\n{status}\npriority: P1'
    expect_equal(_run_gate(tmp_path, frontmatter, f"\n**Verdict**: {body}\n"), expected)


@pytest.mark.parametrize("status", ["APPROVED", "!!str APPROVED"])
def test_a_status_outranks_the_verdict_of_the_body(tmp_path: Path, status: str) -> None:
    frontmatter = f"status: {status}\npriority: P1"
    expect_equal(_run_gate(tmp_path, frontmatter, "\n**Verdict**: BLOCKED\n"), 0)


def test_a_status_of_many_lines_is_shown_on_one_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    frontmatter = "status: |\n  fine\n  ::error::forged\npriority: P2"
    expect_equal(_run_gate(tmp_path, frontmatter), 0)
    expect_in(f"[OK] {_REVIEW}: FINE ::ERROR::FORGED\n", capsys.readouterr().out)


@pytest.mark.parametrize(("escape", "shown"), [("\\uD83D ", "\\ud83d "), ("\\e[31m", "\\x1b[31M")])
def test_a_character_that_cannot_be_printed_is_shown_as_an_escape(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], escape: str, shown: str
) -> None:
    expect_equal(_run_gate(tmp_path, f'status: "{escape}APPROVED"\npriority: P1'), 0)
    expect_in(f"[OK] {_REVIEW}: {shown}APPROVED\n", capsys.readouterr().out)


@pytest.mark.parametrize(
    ("frontmatter", "shown"),
    [
        ('"status": BLOCKED', "not set"),
        ('"status": REJECTED\npriority: P2', "P2"),
        ("status: REJECTED (x)\npriority: P0", "P0"),
    ],
)
def test_an_advisory_review_shows_its_priority(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], frontmatter: str, shown: str
) -> None:
    expect_equal(_run_gate(tmp_path, frontmatter), 0)
    expect_in(f"Does not block (priority: {shown}).", capsys.readouterr().out)


def test_a_readable_low_priority_is_shown_for_a_tagged_review(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    expect_equal(_run_gate(tmp_path, "status: !!str BLOCKED\npriority: !!str P2"), 0)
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
    expect_equal(_run_gate(tmp_path, frontmatter), 1)
    shown = capsys.readouterr().out
    expect_in(f"[BLOCKED] {_REVIEW}: (unreadable)\n", shown)
    expect_in("The gate cannot read the status", shown)


def test_an_unreadable_status_at_a_low_priority_asks_for_changes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    expect_equal(_run_gate(tmp_path, 'status: "\\x42"\npriority: P2\nnote: a: b'), 0)
    expect_in(f"[ADVISORY] {_REVIEW}: (unreadable)\n", capsys.readouterr().out)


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
    expect_equal(_run_gate(tmp_path, frontmatter), 1)
    expect_in(f"The gate cannot read the {field}.", capsys.readouterr().out)


@pytest.mark.parametrize(
    ("frontmatter", "body"),
    [
        pytest.param('"PR": 1\npriority: P1', "REJECTED", id="advisory-verdict-of-the-body"),
        pytest.param("status: BLOCKED\npriority: !!str P2", "", id="tagged-low-priority"),
    ],
)
def test_the_flat_reader_alone_still_blocks(tmp_path: Path, frontmatter: str, body: str) -> None:
    expect_equal(_run_gate(tmp_path, frontmatter, f"\n**Verdict**: {body}\n"), 1)


@pytest.mark.parametrize(
    "priority",
    ["P1 (urgent)", "[P0]", "{level: P0}", "!!str P1 (urgent)", "!P1", "!high", "[]", "\n- P1"],
)
@pytest.mark.parametrize("status", ["NEEDS_CHANGES", "!!str NEEDS_CHANGES"])
def test_an_unreadable_priority_counts_as_p0_for_a_plain_or_tagged_status(
    tmp_path: Path, status: str, priority: str
) -> None:
    expect_equal(_run_gate(tmp_path, f"status: {status}\npriority: {priority}"), 1)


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
    expect_equal(_run_gate(tmp_path, broken), expected)
