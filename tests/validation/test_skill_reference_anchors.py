"""Check that reference section links in a shipped SKILL.md resolve in every root.

check_md_links.py scans only src/claude, so the generated copies need this.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from scripts.validation.md_anchors import anchors_in

REPO_ROOT = Path(__file__).resolve().parents[2]
SHIPPED_ROOTS = (
    ".claude",
    "src/claude",
    "src/copilot-cli",
    "src/codex",
    "src/cursor",
    "src/muse",
    "src/hermes/project-toolkit-authoring",
)
SECTION_LINK = re.compile(r"\]\((references/[^)#\s]+)#([^)\s]+)\)")


@pytest.mark.parametrize("root", SHIPPED_ROOTS)
def test_skill_bootstrap_reference_anchors_resolve(root: str) -> None:
    skill = REPO_ROOT / root / "skills" / "skill-bootstrap"
    links = SECTION_LINK.findall((skill / "SKILL.md").read_text(encoding="utf-8"))
    if not links:
        pytest.fail(f"{root}: SKILL.md links no reference section")
    for link, anchor in links:
        if anchor not in anchors_in((skill / link).read_text(encoding="utf-8")):
            pytest.fail(f"{root}: {link}#{anchor} does not resolve")
