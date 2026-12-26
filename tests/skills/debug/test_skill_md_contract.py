"""ADR-108 template-owned contract for debug, and the skills its table names."""

from __future__ import annotations

import re
from pathlib import Path

from tests.lib.expectations import expect, expect_equal
from tests.skills import _template_contract as contract

SKILLS = Path(__file__).resolve().parents[3] / "src" / "claude" / "skills"
FEWEST_ROWS = 10
SKILL_MD = SKILLS / "debug" / "SKILL.md"


def test_skill_md_matches_its_template() -> None:
    contract.assert_template_owned_contract("debug")


def test_every_skill_in_the_routing_table_ships() -> None:
    text = SKILL_MD.read_text(encoding="utf-8")
    table = text.split("## Which skill does what", 1)[1].split("\nIn the ai-agents", 1)[0]
    rows = [line.split("|")[2] for line in table.splitlines() if line.startswith("|")][2:]
    named = {name for row in rows for name in re.findall(r"`([a-z][a-z0-9-]*)`", row)}
    expect(len(named) >= FEWEST_ROWS, f"the table names only {sorted(named)}")
    missing = sorted(name for name in named if not (SKILLS / name / "SKILL.md").is_file())
    expect_equal(missing, [])
