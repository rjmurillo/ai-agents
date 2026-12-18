"""ADR-108 template-owned contract for friction; see _template_contract.py."""

from __future__ import annotations

from tests.skills import _template_contract as contract


def test_skill_md_matches_its_template() -> None:
    contract.assert_template_owned_contract("friction")
