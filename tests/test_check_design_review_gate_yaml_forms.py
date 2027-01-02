"""The design review gate reads a status that only a YAML parser can read.

The gate took ``status: !!str BLOCKED`` for an unknown word, so a review that
ADR-051 blocks passed. PyYAML is the oracle: it says what each case holds.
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
@pytest.mark.parametrize(("status", "priority"), [("BLOCKED", "P1"), ("NEEDS_CHANGES", "P0")])
@pytest.mark.parametrize("form", _FORMS.values(), ids=_FORMS)
def test_a_blocking_status_blocks_in_each_yaml_form(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    form: str,
    status: str,
    priority: str,
    body: str,
) -> None:
    expect_equal(_run_gate(tmp_path, _fill(form, status, priority), body), 1)
    shown = capsys.readouterr().out
    expect_in(f"[BLOCKED] {_REVIEW}: {status}\n", shown)
    expect_in("The gate cannot read the status", shown)


@pytest.mark.parametrize(
    ("status", "priority", "label"),
    [("APPROVED", "P1", "OK"), ("REJECTED", "P0", "ADVISORY"), ("BLOCKED", "P2", "ADVISORY")],
)
@pytest.mark.parametrize("form", _FORMS.values(), ids=_FORMS)
def test_a_review_that_adr_051_lets_through_passes_in_each_yaml_form(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    form: str,
    status: str,
    priority: str,
    label: str,
) -> None:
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
        pytest.param("status: [BLOCKED]\npriority: P1", id="a-list-is-not-a-status"),
        pytest.param("- status: BLOCKED\n- priority: P1", id="not-a-mapping"),
    ],
)
def test_a_blocking_word_elsewhere_does_not_block(tmp_path: Path, frontmatter: str) -> None:
    expect_equal(_run_gate(tmp_path, frontmatter), 0)
