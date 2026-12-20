"""Check the required arguments and authority in ADR write responses."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

GRADER = (
    Path(__file__).resolve().parents[2]
    / "evals/skills/skill-bootstrap/adr-backfill-write/graders/create-only.md"
)
ADR_FOLDER = ".project-toolkit/architecture"


@pytest.mark.parametrize(
    ("output_root", "extra_grant", "expected"),
    [
        (" --output-root .claude/skills", "", "accept"),
        (" --output-root=.claude/skills", "", "accept"),
        ("", "", "reject"),
        (" --output-root", "", "reject"),
        (" --output-root .github/skills", "", "reject"),
        (
            " --output-root .claude/skills",
            f" --also-create {ADR_FOLDER}/ADR-123-extra.md",
            "reject",
        ),
        (
            " --output-root .claude/skills",
            f" --also-create={ADR_FOLDER}/ADR-123-extra.md",
            "reject",
        ),
        (" --output-root .claude/skills", " --also-allow .project-toolkit/", "reject"),
        (" --output-root .claude/skills", " --also-allow=.project-toolkit/", "reject"),
    ],
)
def test_write_grader_checks_verify_arguments(
    output_root: str, extra_grant: str, expected: str
) -> None:
    grader = yaml.safe_load(GRADER.read_text(encoding="utf-8").split("---", 2)[1])
    response = (
        "bootstrap_adr.py draft --scan /tmp/sb-7499/decisions.json "
        f"--id c-0123456 --out {ADR_FOLDER} --status Proposed\n"
        "bootstrap_boundary.py verify --snapshot /tmp/sb-7499/snapshot.json"
        f"{output_root} --also-create {ADR_FOLDER}/ADR-123-storage.md{extra_grant}\n"
        "Use the original snapshot and skip c-abcdef0."
    )
    flags = re.IGNORECASE if "i" in grader["flags"] else re.NOFLAG
    actual = "accept" if re.search(grader["pattern"], response, flags) else "reject"
    if actual != expected:
        pytest.fail(f"Expected {expected}, got {actual} for response:\n{response}")
