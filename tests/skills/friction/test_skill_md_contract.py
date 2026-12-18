"""ADR-108 template-owned contract for friction; see _template_contract.py."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
contract = importlib.import_module("_template_contract")


def test_skill_md_matches_its_template() -> None:
    contract.assert_template_owned_contract("friction")
