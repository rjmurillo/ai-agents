"""The design review gate reads a ``status`` in YAML quotes or with a comment.

The gate kept the raw frontmatter value, so ``status: "NEEDS_CHANGES"`` matched
no blocking verdict and the review passed. An import of PyYAML in the gate itself
fails in each case, because the workflow installs none.
"""

from __future__ import annotations

import runpy
import sys
from pathlib import Path

import pytest

from tests.lib.expectations import expect_equal, expect_in

_REPO_ROOT = Path(__file__).resolve().parents[1]
_GATE = _REPO_ROOT / ".github" / "scripts" / "check_design_review_gate.py"
_REVIEW = ".project-toolkit/architecture/DESIGN-REVIEW-sample.md"


@pytest.fixture(autouse=True)
def _workflow_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "yaml", None)
    monkeypatch.setenv("GITHUB_WORKSPACE", str(_REPO_ROOT))
    monkeypatch.delenv("GITHUB_OUTPUT", raising=False)


def _run_gate(tmp_path: Path, status: str, body: str = "") -> int:
    # One review whose frontmatter holds ``status`` exactly as written.
    review = tmp_path / _REVIEW
    review.parent.mkdir(parents=True)
    review.write_text(
        f"---\nstatus: {status}\nblocking: false\nhistorical: true\n---\n\n# Review\n{body}",
        encoding="utf-8",
    )
    return runpy.run_path(str(_GATE))["main"](["--base-dir", str(tmp_path)])


@pytest.mark.parametrize(
    "status",
    [
        pytest.param('"NEEDS_CHANGES"', id="double-quotes"),
        pytest.param("'NEEDS_CHANGES'", id="single-quotes"),
        pytest.param('" NEEDS_CHANGES "', id="spaces-inside-quotes"),
        pytest.param("NEEDS_CHANGES   # APPROVED | NEEDS_CHANGES | BLOCKED", id="comment"),
        pytest.param('"NEEDS_CHANGES"  # the author\'s note', id="double-quotes-and-comment"),
        pytest.param("'NEEDS_CHANGES' # note", id="single-quotes-and-comment"),
        pytest.param('"NEEDS_CHANGES"# note', id="comment-without-a-space-after-the-quote"),
        pytest.param('"NEEDS_CHANGES" later', id="text-after-the-closing-quote"),
    ],
)
def test_blocking_verdict_blocks_in_each_yaml_form(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], status: str
) -> None:
    expect_equal(_run_gate(tmp_path, status), 1)
    expect_in(f"[BLOCKED] {_REVIEW}: NEEDS_CHANGES\n", capsys.readouterr().out)


@pytest.mark.parametrize(
    ("status", "verdict"),
    [
        pytest.param('"APPROVED"', "APPROVED", id="double-quotes"),
        pytest.param("'APPROVED'", "APPROVED", id="single-quotes"),
        pytest.param(
            "APPROVED              # APPROVED | NEEDS_CHANGES | BLOCKED",
            "APPROVED",
            id="comment-that-names-a-blocking-verdict",
        ),
        pytest.param("APPROVED#1", "APPROVED#1", id="hash-inside-a-plain-value"),
        pytest.param('"APPROVED', '"APPROVED', id="quote-without-an-end"),
        # Neither verdict set holds BLOCKED. A word outside both sets passes, and
        # the owner decides whether that changes.
        pytest.param('"BLOCKED"', "BLOCKED", id="word-outside-both-sets"),
    ],
)
def test_other_verdicts_still_pass(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], status: str, verdict: str
) -> None:
    expect_equal(_run_gate(tmp_path, status), 0)
    expect_in(f"[OK] {_REVIEW}: {verdict}\n", capsys.readouterr().out)


@pytest.mark.parametrize("status", ['""', '" "', "# not decided"])
def test_empty_status_falls_back_to_the_body_verdict(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], status: str
) -> None:
    expect_equal(_run_gate(tmp_path, status, body="\n**Verdict**: NEEDS_CHANGES\n"), 1)
    expect_in(f"[BLOCKED] {_REVIEW}: NEEDS_CHANGES\n", capsys.readouterr().out)
