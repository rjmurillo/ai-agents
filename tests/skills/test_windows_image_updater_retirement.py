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

from tests.require_support import require as verify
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
# A skill that an earlier change retired. Both cleanup loops list it.
_EARLIER_RETIRED = "analysis-provenance"
_CLEANUP_LOOPS = 2
_PACK = REPO_ROOT / "src" / "hermes" / "project-toolkit-azure-devops"
_RETIRED_ROOTS = (*RENDERED_SKILL_ROOTS, _PACK / "skills", REPO_ROOT / ".agents" / "skills")
_SHIPPED_ROOTS = (REPO_ROOT / "src", REPO_ROOT / "templates")
# Its install block moves old copies of retired skills aside, so it must name them.
# tests/test_muse_install_steps.py replays that block.
_MUSE_README = REPO_ROOT / "src" / "muse" / "README.md"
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


def _install_guide() -> str:
    """Read the guide that tells an installed user which skills are gone.

    Returns:
        The text of the guide.
    """
    return read_text(REPO_ROOT / "docs" / "training" / "install-on-every-host.md")


@pytest.mark.parametrize("root", _RETIRED_ROOTS, ids=lambda p: str(p.relative_to(REPO_ROOT)))
def test_retired_skill_tree_is_absent(root: Path) -> None:
    verify_retired_skill_tree_absent(root, _RETIRED)


def test_retired_sources_are_absent() -> None:
    verify_retired_skill_sources_absent(_RETIRED)


@pytest.mark.parametrize("root", _SHIPPED_ROOTS, ids=lambda p: p.name)
def test_no_shipped_file_names_the_retired_skill(root: Path) -> None:
    found = [path for path in _files_that_name(root, _RETIRED) if path != _MUSE_README]
    verify(not found, f"files name the retired skill: {found}")


def test_muse_readme_names_the_retired_skill_only_in_its_cleanup_loop() -> None:
    lines = [line for line in read_text(_MUSE_README).splitlines() if _RETIRED in line]
    verify(len(lines) == 1, f"the Muse README names the retired skill in {len(lines)} lines")
    verify(lines[0].startswith("for name in "), f"not a cleanup loop: {lines[0]}")


def test_the_scan_finds_a_skill_that_ships() -> None:
    found = _files_that_name(REPO_ROOT / "templates", "pipeline-validator")
    verify(bool(found), "the scan found no file for a skill that ships, so it proves nothing")


def test_no_routing_query_aims_at_the_retired_skill() -> None:
    rows = json.loads(read_text(REPO_ROOT / "evals" / "skill-description-routing" / "queries.json"))
    verify(bool(rows), "the routing query file is empty")
    verify(
        all(row["skill"] != _RETIRED for row in rows), "a routing query aims at the retired skill"
    )


def test_azure_devops_pack_lists_pipeline_validator_and_not_the_retired_skill() -> None:
    config = yaml.safe_load(read_text(REPO_ROOT / "templates" / "platforms" / "hermes.yaml"))
    skills = config["artifacts"]["skills"]
    pack = skills["packs"]["azure-devops"]
    verify("pipeline-validator" in pack["skills"], f"the pack lists {pack['skills']}")
    verify(_RETIRED not in pack["skills"], f"the pack lists {pack['skills']}")


def test_install_guide_names_the_removal() -> None:
    section = _install_guide().split("## Removed skills", 1)[1].split("\n## ", 1)[0]
    verify(f"`{_RETIRED}` has no replacement" in section, "the guide lost the removal notice")


def test_install_guide_cleanup_loops_move_the_retired_skill() -> None:
    """An upgraded Muse install keeps a stale copy when a loop omits the name."""
    loops = [
        line.split("for name in ", 1)[1].split(";", 1)[0].split()
        for line in _install_guide().splitlines()
        if "for name in " in line and _EARLIER_RETIRED in line
    ]
    verify(len(loops) == _CLEANUP_LOOPS, f"found {len(loops)} skill cleanup loops")
    verify(all(_RETIRED in names for names in loops), "a cleanup loop omits the retired skill")
