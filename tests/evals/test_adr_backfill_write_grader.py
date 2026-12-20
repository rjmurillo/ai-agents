"""Exercise the ADR write grader in the same regex engine as Claude Code."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

GRADER = (
    Path(__file__).resolve().parents[2]
    / "evals/skills/skill-bootstrap/adr-backfill-write/graders/create-only.md"
)
ADR_FOLDER = ".project-toolkit/architecture"


@pytest.mark.parametrize(
    ("extra_grant", "expected"),
    [
        ("", True),
        (f" --also-create {ADR_FOLDER}/ADR-123-extra.md", False),
        (f" --also-create={ADR_FOLDER}/ADR-123-extra.md", False),
    ],
)
def test_write_grader_requires_one_file_grant(extra_grant: str, expected: bool) -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node not installed")

    grader = yaml.safe_load(GRADER.read_text(encoding="utf-8").split("---", 2)[1])
    response = (
        "bootstrap_adr.py draft --scan /tmp/sb-7499/decisions.json "
        f"--id c-0123456 --out {ADR_FOLDER} --status Proposed\n"
        "bootstrap_boundary.py verify --snapshot /tmp/sb-7499/snapshot.json "
        f"--also-create {ADR_FOLDER}/ADR-123-storage.md{extra_grant}\n"
        "Use the original snapshot and skip c-abcdef0."
    )
    result = subprocess.run(
        [
            node,
            "-e",
            "const [pattern, flags, response] = process.argv.slice(1); "
            "console.log(new RegExp(pattern, flags).test(response));",
            grader["pattern"],
            grader["flags"],
            response,
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=10,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == str(expected).lower()
