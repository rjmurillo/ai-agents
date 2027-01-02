"""Run the design review gate on one sample review."""

from __future__ import annotations

import runpy
from pathlib import Path
from unittest import mock

_REPO_ROOT = Path(__file__).resolve().parents[2]
_GATE = _REPO_ROOT / ".github" / "scripts" / "check_design_review_gate.py"
REVIEW = ".project-toolkit/architecture/DESIGN-REVIEW-sample.md"


def run_gate(base_dir: Path, frontmatter: str, body: str = "") -> int:
    """Write the sample review below ``base_dir`` and run the gate there.

    Returns:
        The exit code of the gate.
    """
    review = base_dir / REVIEW
    review.parent.mkdir(parents=True)
    review.write_text(f"---\n{frontmatter}\n---\n\n# Review\n{body}", encoding="utf-8")
    with mock.patch.dict("os.environ", {"GITHUB_WORKSPACE": str(_REPO_ROOT), "GITHUB_OUTPUT": ""}):
        return runpy.run_path(str(_GATE))["main"](["--base-dir", str(base_dir)])
