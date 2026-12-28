#!/usr/bin/env python3
"""Contract tests for the retirement of `windows-image-updater` (issue #7599).

The skill has no replacement (ADR-131, Amendment 2026-12-28). These tests pin
what a later edit can bring back without another gate noticing: a rendered
tree, a source, a shipped file that names the skill, a routing query that aims
at it, and a Hermes pack that lists it.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest
import yaml

from tests.require_support import require
from tests.skills.fold_contract_support import (
    RENDERED_SKILL_ROOTS,
    REPO_ROOT,
    read_text,
    verify_retired_skill_sources_absent,
    verify_retired_skill_tree_absent,
)

if TYPE_CHECKING:
    from pathlib import Path

_RETIRED = "windows-image-updater"
_PACK = REPO_ROOT / "src" / "hermes" / "project-toolkit-azure-devops"
_RETIRED_ROOTS = (*RENDERED_SKILL_ROOTS, _PACK / "skills", REPO_ROOT / ".agents" / "skills")
_SHIPPED_ROOTS = (REPO_ROOT / "src", REPO_ROOT / "templates")
_TEXT_SUFFIXES = {".md", ".tmpl", ".mustache", ".yaml", ".yml", ".json", ".py"}


def _files_that_name(root: Path, name: str) -> list[Path]:
    """Find each shipped text file under a root that holds a name.

    Args:
        root: The folder to scan.
        name: The text to look for.

    Returns:
        The matching files, sorted.
    """
    files = (path for path in root.rglob("*") if path.is_file() and path.suffix in _TEXT_SUFFIXES)
    return sorted(
        path for path in files if name in path.read_text(encoding="utf-8", errors="replace")
    )


@pytest.mark.parametrize("root", _RETIRED_ROOTS, ids=lambda p: str(p.relative_to(REPO_ROOT)))
def test_retired_skill_tree_is_absent(root: Path) -> None:
    verify_retired_skill_tree_absent(root, _RETIRED)


def test_retired_sources_are_absent() -> None:
    verify_retired_skill_sources_absent(_RETIRED)


@pytest.mark.parametrize("root", _SHIPPED_ROOTS, ids=lambda p: p.name)
def test_no_shipped_file_names_the_retired_skill(root: Path) -> None:
    found = _files_that_name(root, _RETIRED)
    require(not found, f"files name the retired skill: {found}")


def test_the_scan_finds_a_skill_that_ships() -> None:
    found = _files_that_name(REPO_ROOT / "templates", "pipeline-validator")
    require(bool(found), "the scan found no file for a skill that ships, so it proves nothing")


def test_no_routing_query_aims_at_the_retired_skill() -> None:
    rows = json.loads(read_text(REPO_ROOT / "evals" / "skill-description-routing" / "queries.json"))
    require(bool(rows), "the routing query file is empty")
    require(
        all(row["skill"] != _RETIRED for row in rows), "a routing query aims at the retired skill"
    )


def test_azure_devops_pack_keeps_pipeline_validator_only() -> None:
    config = yaml.safe_load(read_text(REPO_ROOT / "templates" / "platforms" / "hermes.yaml"))
    skills = config["artifacts"]["skills"]
    pack = skills["packs"]["azure-devops"]
    require(pack["skills"] == ["pipeline-validator"], f"the pack lists {pack['skills']}")
    shipped = sorted(path.name for path in (_PACK / "skills").iterdir())
    require(shipped == ["pipeline-validator"], f"the rendered pack holds {shipped}")


def test_install_guide_names_the_removal() -> None:
    guide = read_text(REPO_ROOT / "docs" / "training" / "install-on-every-host.md")
    section = guide.split("## Removed skills", 1)[1].split("\n## ", 1)[0]
    require(f"`{_RETIRED}` has no replacement" in section, "the guide lost the removal notice")
