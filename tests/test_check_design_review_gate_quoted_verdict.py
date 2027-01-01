"""The design review gate reads a ``status`` in YAML quotes or with a comment.

The gate kept the raw frontmatter value, so ``status: "NEEDS_CHANGES"`` matched
no blocking verdict and the review passed. Each case runs the script as its own
process without site packages, because the workflow installs none.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[1]
_GATE = _REPO_ROOT / ".github" / "scripts" / "check_design_review_gate.py"


def _run_gate(tmp_path: Path, status: str, body: str = "") -> subprocess.CompletedProcess[str]:
    """Run the gate on one review whose frontmatter holds ``status`` as written."""
    reviews = tmp_path / ".project-toolkit" / "architecture"
    reviews.mkdir(parents=True)
    (reviews / "DESIGN-REVIEW-sample.md").write_text(
        f"---\nstatus: {status}\nblocking: false\nhistorical: true\n---\n\n# Review\n{body}",
        encoding="utf-8",
    )
    env = {k: v for k, v in os.environ.items() if k != "GITHUB_OUTPUT"}
    env["GITHUB_WORKSPACE"] = str(_REPO_ROOT)
    return subprocess.run(
        [sys.executable, "-I", "-S", str(_GATE), "--base-dir", str(tmp_path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=60,
        check=False,
    )


def _assert_blocked(result: subprocess.CompletedProcess[str]) -> None:
    """Exit 1 alone also fits a crash, so the verdict line must be there too."""
    assert result.returncode == 1, result.stdout + result.stderr
    assert "[BLOCKED] .project-toolkit/architecture/DESIGN-REVIEW-sample.md: NEEDS_CHANGES\n" in (
        result.stdout
    )


@pytest.mark.parametrize(
    "status",
    [
        pytest.param('"NEEDS_CHANGES"', id="double-quotes"),
        pytest.param("'NEEDS_CHANGES'", id="single-quotes"),
        pytest.param('" NEEDS_CHANGES "', id="spaces-inside-quotes"),
        pytest.param("NEEDS_CHANGES   # APPROVED | NEEDS_CHANGES | BLOCKED", id="comment"),
        pytest.param('"NEEDS_CHANGES"  # the author\'s note', id="double-quotes-and-comment"),
        pytest.param("'NEEDS_CHANGES' # note", id="single-quotes-and-comment"),
    ],
)
def test_blocking_verdict_blocks_in_each_yaml_form(tmp_path: Path, status: str) -> None:
    _assert_blocked(_run_gate(tmp_path, status))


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
        # Neither verdict set holds BLOCKED. A word outside both sets passes, and
        # the owner decides whether that changes.
        pytest.param('"BLOCKED"', "BLOCKED", id="word-outside-both-sets"),
    ],
)
def test_other_verdicts_still_pass(tmp_path: Path, status: str, verdict: str) -> None:
    result = _run_gate(tmp_path, status)

    assert result.returncode == 0, result.stdout + result.stderr
    assert f"[OK] .project-toolkit/architecture/DESIGN-REVIEW-sample.md: {verdict}\n" in (
        result.stdout
    )


@pytest.mark.parametrize("status", ['""', '" "', "# not decided"])
def test_empty_status_falls_back_to_the_body_verdict(tmp_path: Path, status: str) -> None:
    result = _run_gate(tmp_path, status, body="\n**Verdict**: NEEDS_CHANGES\n")

    _assert_blocked(result)
