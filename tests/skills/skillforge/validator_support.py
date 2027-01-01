"""Shared helpers for the skillforge validator tests on documented frontmatter."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.lib.expectations import expect, expect_in
from tests.lib.python_process import output, run_python

if TYPE_CHECKING:
    from subprocess import CompletedProcess

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = REPO_ROOT / "src" / "claude" / "skills" / "skillforge" / "scripts"

# `-S` skips site-packages, so PyYAML is absent and the fallback parser runs.
WITH_AND_WITHOUT_PYYAML = pytest.mark.parametrize("flags", [(), ("-S",)], ids=["pyyaml", "stdlib"])

TASK_BODY = (
    "# Demo\n\n## Triggers\n\n- `run the demo`\n\n## Process\n\nRun it.\n\n"
    "## Verification\n\n- [ ] It ran\n- [ ] It passed\n"
)
REFERENCE_BODY = "# Demo\n\nThe API uses snake case names.\n"


def validate_demo(
    tmp_path: Path,
    script: str,
    frontmatter: str = "",
    body: str = TASK_BODY,
    flags: tuple[str, ...] = (),
) -> CompletedProcess[str]:
    # Run one validator on a demo skill.
    skill = tmp_path / "demo"
    skill.mkdir()
    (skill / "SKILL.md").write_text(
        "---\nname: demo\ndescription: Demo skill with enough words here.\nlicense: MIT\n"
        f"{frontmatter}---\n\n{body}",
        encoding="utf-8",
    )
    return run_python(*flags, str(SCRIPTS / script), str(skill), cwd=tmp_path)


def expect_accepted(result: CompletedProcess[str]) -> None:
    expect(result.returncode == 0, output(result))


def expect_rejected(result: CompletedProcess[str], message: str) -> None:
    expect(result.returncode != 0, f"accepted: {output(result)}")
    expect_in(message, output(result))
