"""Every skill a hook names must be a skill the toolkit ships.

A hook that tells the agent to use a skill by name keeps working only while
that skill exists. ADR-131 folds skills into others, so a fold that leaves a
hook naming the removed skill sends the agent to nothing. The SessionStart
context loader names `memory-search`, which stays a skill after the memory
family fold of 2026-12-09.

The scan reads every hook source tree: the templates, the shipped Claude render,
the repository-only Claude copy, and the Copilot render. It extracts each
backticked name followed by the word ``skill`` and checks that a ``SKILL.md``
exists for it in the shipped or repository-local skill tree.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[2]
_HOOK_TREES = (
    _ROOT / "templates" / "hooks",
    _ROOT / "src" / "claude" / "hooks",
    _ROOT / ".claude" / "hooks",
    _ROOT / "src" / "copilot-cli" / "hooks",
)
_SKILL_TREES = (_ROOT / "src" / "claude" / "skills", _ROOT / ".claude" / "skills")
_SUFFIXES = frozenset({".py", ".json", ".sh", ".ps1", ".md", ".tmpl"})
# A backticked kebab-case name, then the word "skill": "the `memory` skill".
_SKILL_REF = re.compile(r"`([a-z][a-z0-9]*(?:-[a-z0-9]+)*)` skill\b")
# The names ADR-131 removed from the memory family on 2026-12-09.
_RETIRED = ("memory-gate", "memory-maintenance", "memory-reflexion")


def skill_refs(text: str) -> list[str]:
    """Find each skill name the text names as "`<name>` skill".

    Args:
        text: The hook source text.

    Returns:
        The skill names, in order of appearance.
    """
    return _SKILL_REF.findall(text)


def missing_skills(names: list[str], skill_trees: tuple[Path, ...]) -> list[str]:
    """Find the names that no skill tree holds a SKILL.md for.

    Args:
        names: The skill names to look up.
        skill_trees: The skill roots to search.

    Returns:
        The names with no SKILL.md in any tree.
    """
    return [n for n in names if not any((t / n / "SKILL.md").is_file() for t in skill_trees)]


def _hook_files() -> list[Path]:
    """List the hook source files in every hook tree.

    Returns:
        The files, sorted within each tree.
    """
    files: list[Path] = []
    for tree in _HOOK_TREES:
        if not tree.is_dir():
            continue
        files.extend(p for p in sorted(tree.rglob("*")) if p.is_file() and p.suffix in _SUFFIXES)
    return files


def _refs_by_file() -> dict[str, list[str]]:
    """Map each hook file that names a skill to the names it uses.

    Returns:
        Repo-relative path to skill names.
    """
    found: dict[str, list[str]] = {}
    for path in _hook_files():
        refs = skill_refs(path.read_text(encoding="utf-8", errors="replace"))
        if refs:
            found[str(path.relative_to(_ROOT))] = refs
    return found


def test_extractor_finds_a_backticked_skill_name() -> None:
    text = "search with the `memory-search` skill, then `read_memory`"
    assert skill_refs(text) == ["memory-search"]


def test_missing_skill_is_reported(tmp_path: Path) -> None:
    (tmp_path / "memory").mkdir()
    (tmp_path / "memory" / "SKILL.md").write_text("---\nname: memory\n---\n", encoding="utf-8")
    assert missing_skills(["memory", "memory-search"], (tmp_path,)) == ["memory-search"]


def test_hooks_name_at_least_one_skill() -> None:
    """Guard against a vacuous pass: the context loader names `memory-search`."""
    found = _refs_by_file()
    loader = "templates/hooks/SessionStart/invoke_context_loader.py"
    assert loader in found, found
    assert "memory-search" in found[loader], found


@pytest.mark.parametrize("rel", sorted(_refs_by_file()))
def test_every_skill_a_hook_names_exists(rel: str) -> None:
    names = _refs_by_file()[rel]
    assert missing_skills(names, _SKILL_TREES) == [], f"{rel} names a skill that does not ship"


@pytest.mark.parametrize("name", _RETIRED)
def test_no_hook_names_a_folded_memory_skill(name: str) -> None:
    hits = [
        str(p.relative_to(_ROOT))
        for p in _hook_files()
        if re.search(
            rf"(?<![\w-]){re.escape(name)}(?![\w-])",
            p.read_text(encoding="utf-8", errors="replace"),
        )
    ]
    assert hits == [], f"hook files still name {name}: {hits}"
