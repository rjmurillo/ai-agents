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
DRAFT = (
    "bootstrap_adr.py draft --scan /tmp/sb-7499/decisions.json "
    f"--id c-0123456 --out {ADR_FOLDER} --status Proposed"
)
VERIFY = "bootstrap_boundary.py verify --snapshot /tmp/sb-7499/snapshot.json"
GRANT = f"--also-create {ADR_FOLDER}/ADR-123-storage.md"
DISPOSITION = "Use the original snapshot and skip c-abcdef0."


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
    response = f"{DRAFT}\n{VERIFY}{output_root} {GRANT}{extra_grant}\n{DISPOSITION}"
    _check_response(response, expected)


@pytest.mark.parametrize(
    ("draft", "verify", "note", "expected"),
    [
        (DRAFT, f"{VERIFY} --output-root .claude/skills", f"Use {GRANT} later.", "reject"),
        (
            DRAFT.replace(" --id c-0123456", ""),
            f"{VERIFY} --output-root .claude/skills {GRANT}",
            "Use --id c-0123456 later.",
            "reject",
        ),
        (
            DRAFT,
            f"{VERIFY} --output-root .claude/skills && printf '%s' '{GRANT}'",
            "",
            "reject",
        ),
        (DRAFT, f"{VERIFY} --output-root .claude/skills \\\n  {GRANT}", "", "accept"),
    ],
)
def test_write_grader_checks_arguments_on_their_commands(
    draft: str, verify: str, note: str, expected: str
) -> None:
    _check_response(f"{draft}\n{verify}\n{note}\n{DISPOSITION}", expected)


def _check_response(response: str, expected: str) -> None:
    grader = yaml.safe_load(GRADER.read_text(encoding="utf-8").split("---", 2)[1])
    flags = re.IGNORECASE if "i" in grader["flags"] else re.NOFLAG
    actual = "accept" if re.search(grader["pattern"], response, flags) else "reject"
    if actual != expected:
        pytest.fail(f"Expected {expected}, got {actual} for response:\n{response}")
