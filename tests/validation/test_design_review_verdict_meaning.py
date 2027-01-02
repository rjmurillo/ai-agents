"""What ``BLOCKED`` and ``NEEDS_ADR`` mean to the design review gate and validator.

``BLOCKED`` blocks the merge and needs a hard block proof. Without the proof the
validator fails, and the gate still blocks. ``NEEDS_ADR`` blocks neither: the gate
names the next step.
"""

from __future__ import annotations

import runpy
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from scripts.validation.validate_design_review import validate_design_review_frontmatter
from tests.lib.expectations import expect, expect_equal, expect_in, expect_not_in

if TYPE_CHECKING:
    from collections.abc import Callable

_GATE = Path(__file__).resolve().parents[2] / ".github" / "scripts" / "check_design_review_gate.py"
_REVIEW = ".project-toolkit/architecture/DESIGN-REVIEW-sample.md"
_TEMPLATE = (
    Path(__file__).resolve().parents[2] / ".project-toolkit/architecture/DESIGN-REVIEW-template.md"
)
_NEXT_STEP = (
    "NEEDS_ADR does not block. Next: run adr-generator, then adr-review, "
    "update the review, and continue.\n"
)
_ACTION = "**Exact action**: delete the only copy of the key\n"
_REASON = "**Irreversible or impossible because**: no backup exists\n"
_PROOF = f"## Hard Block Proof\n\n{_ACTION}{_REASON}\n## Handoff\n"


@pytest.fixture
def gate(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Callable[[], int]:
    """Run the gate script on the sample repository.

    Returns:
        A function that gives the exit code of the gate.
    """
    monkeypatch.delenv("GITHUB_WORKSPACE", raising=False)
    monkeypatch.delenv("GITHUB_OUTPUT", raising=False)
    return lambda: runpy.run_path(str(_GATE))["main"](["--base-dir", str(tmp_path)])


def _write(root: Path, status: str, body: str = "", blocking: str = "true") -> None:
    review = root / _REVIEW
    review.parent.mkdir(parents=True)
    review.write_text(
        f'---\nstatus: {status}\npriority: "P0"\nblocking: {blocking}\n'
        f'reviewer: "architect"\ndate: "2027-01-01"\n---\n\n# Review\n\n{body}',
        encoding="utf-8",
    )


@pytest.mark.parametrize("status", ["BLOCKED", '"BLOCKED"', "'BLOCKED'  # rare"])
@pytest.mark.parametrize("body", [_PROOF, ""], ids=["proof", "no-proof"])
def test_gate_blocks_blocked_with_and_without_proof(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    gate: Callable[[], int],
    status: str,
    body: str,
) -> None:
    _write(tmp_path, status, body)
    expect_equal(gate(), 1)
    expect_in(f"[BLOCKED] {_REVIEW}: BLOCKED\n", capsys.readouterr().out)


@pytest.mark.parametrize("status", ["BLOCKED", '"BLOCKED"'])
def test_validator_accepts_blocked_with_proof(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], status: str
) -> None:
    _write(tmp_path, status, _PROOF.replace("no backup exists", "see [ADR-1](adr-1.md)"))
    expect(validate_design_review_frontmatter(tmp_path), "a proved block must be valid")
    out = capsys.readouterr().out
    expect_in("fails on every PR that changes a DESIGN-REVIEW file until they are settled", out)
    expect_not_in("[FAIL]", out)


@pytest.mark.parametrize(
    ("body", "absent"),
    [
        pytest.param("", "**Exact action**, **Irreversible or impossible because**", id="none"),
        pytest.param(
            f"{_ACTION}{_REASON}",
            "**Exact action**, **Irreversible or impossible because**",
            id="fields-without-the-section",
        ),
        pytest.param(
            f"## Hard Block Proof\n\n## Handoff\n\n{_ACTION}{_REASON}",
            "**Exact action**, **Irreversible or impossible because**",
            id="fields-in-the-next-section",
        ),
        pytest.param(f"## Hard Block Proof\n\n{_REASON}", "**Exact action**", id="no-action"),
        pytest.param(
            f"## Hard Block Proof\n\n{_ACTION}**Irreversible or impossible because**:  \n",
            "**Irreversible or impossible because**",
            id="empty-reason",
        ),
        pytest.param(
            f"## Hard Block Proof\n\n**Exact action**: [the one action]\n{_REASON}",
            "**Exact action**",
            id="placeholder",
        ),
        pytest.param(
            f"## Hard Block Proof\n\n{_ACTION}**Irreversible or impossible because**: ...\n",
            "**Irreversible or impossible because**",
            id="only-dots",
        ),
    ],
)
def test_validator_fails_blocked_without_full_proof(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], body: str, absent: str
) -> None:
    _write(tmp_path, '"BLOCKED"', body)
    expect(not validate_design_review_frontmatter(tmp_path), "a block without proof must fail")
    out = capsys.readouterr().out
    expect_in(f"fill: {absent}. Add the proof, or use the status that fits.\n", out)
    expect_not_in("[PASS]", out)


@pytest.mark.parametrize("status", ["NEEDS_ADR", '"NEEDS_ADR"'])
def test_needs_adr_passes_both_and_names_the_next_step(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], gate: Callable[[], int], status: str
) -> None:
    _write(tmp_path, status, blocking="false")
    expect(validate_design_review_frontmatter(tmp_path), "NEEDS_ADR must be valid")
    expect_not_in("[WARNING]", capsys.readouterr().out)
    expect_equal(gate(), 0)
    out = capsys.readouterr().out
    expect_in(f"[OK] {_REVIEW}: NEEDS_ADR\n", out)
    expect_equal(out.count(_NEXT_STEP), 1)


@pytest.mark.parametrize(
    ("status", "code"),
    [
        ("NEEDS_CHANGES", 1),
        ('"NEEDS_CHANGES"', 1),
        ("FAIL", 0),
        ('"FAIL"', 0),
        ("REJECTED", 0),
        ('"REJECTED"', 0),
    ],
)
def test_of_the_other_verdicts_only_needs_changes_blocks(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    gate: Callable[[], int],
    status: str,
    code: int,
) -> None:
    _write(tmp_path, status)
    expect_equal(gate(), code)
    expect_not_in(_NEXT_STEP, capsys.readouterr().out)


_PROOF_FIELDS = ("Exact action", "Irreversible or impossible because")


def _template_body() -> str:
    _, _, after_open = _TEMPLATE.read_text(encoding="utf-8").partition("---\n")
    _, _, body = after_open.partition("---\n")
    return body


def test_unfilled_template_proof_fails_a_blocked_review(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _write(tmp_path, "BLOCKED", _template_body())
    expect(not validate_design_review_frontmatter(tmp_path), "the unfilled proof must fail")
    out = capsys.readouterr().out
    for field in _PROOF_FIELDS:
        expect_in(field, out)


def test_filled_template_proof_is_enough_for_a_blocked_review(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    body = _template_body()
    body = body.replace("[the action that cannot be taken]", "delete the only key")
    body = body.replace("[the consequence with no rollback, ", "no backup exists [")
    _write(tmp_path, "BLOCKED", body)
    expect(validate_design_review_frontmatter(tmp_path), "the filled proof must pass")
    out = capsys.readouterr().out
    for field in _PROOF_FIELDS:
        expect_not_in(field, out)
