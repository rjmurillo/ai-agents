"""ADR-108 template-owned contract for receipts, and the exit codes its table names."""

from __future__ import annotations

import re
from pathlib import Path

from tests.lib.expectations import expect_equal
from tests.skills import _template_contract as contract

SKILL = Path(__file__).resolve().parents[3] / "src" / "claude" / "skills" / "receipts"


def test_skill_md_matches_its_template() -> None:
    contract.assert_template_owned_contract("receipts")


def test_the_exit_codes_match_the_script() -> None:
    table = (SKILL / "SKILL.md").read_text(encoding="utf-8").split("## Exit Codes", 1)[1]
    named = set(re.findall(r"^\| (\d) \|", table.split("\n## ", 1)[0], re.MULTILINE))
    script = (SKILL / "scripts" / "receipts_report.py").read_text(encoding="utf-8")

    expect_equal(named, {"0", "2", "3"})
    expect_equal(set(re.findall(r"return ([0-9])\b", script)), {"0", "2", "3"})
