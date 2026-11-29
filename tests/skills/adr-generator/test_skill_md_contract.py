"""ADR-108 template contract for adr-generator; see _template_contract.py."""

from __future__ import annotations

import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _template_contract import assert_template_owned_contract


def test_skill_md_matches_its_template() -> None:
    assert_template_owned_contract("adr-generator")


def test_open_debate_edits_belong_to_adr_review() -> None:
    root = Path(__file__).resolve().parents[3] / "src" / "claude" / "skills"
    generator = yaml.safe_load(
        (root / "adr-generator" / "SKILL.md").read_text(encoding="utf-8").split("---", 2)[1]
    )
    review = yaml.safe_load(
        (root / "adr-review" / "SKILL.md").read_text(encoding="utf-8").split("---", 2)[1]
    )

    redirect = generator["description"].split("Do NOT use", 1)[1]
    assert "open-debate findings" in redirect
    assert "(use adr-review)" in redirect
    purpose, exclusion = review["description"].split("Do NOT use", 1)
    assert "apply open-debate findings" in purpose
    assert "outside a debate" in exclusion
    assert "(use adr-generator)" in exclusion
