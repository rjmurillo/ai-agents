"""The default install is the full plugin (ADR-064, amendment 2026-12-15).

No shipped skill on the Claude Code tree or the Copilot CLI tree hides from
the model, and each marketplace installs its whole tree.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.lean_build_helpers import KEY, expect, expect_equal, frontmatter_of, make_plugin

REPO = Path(__file__).resolve().parents[1]
PLUGIN = "project-toolkit"
# Host name: (marketplace file, plugin tree), both relative to the repository root.
HOSTS = {
    "claude": (".claude-plugin/marketplace.json", "src/claude"),
    "copilot-cli": (".github/plugin/marketplace.json", "src/copilot-cli"),
}


def hidden_skills(tree: Path) -> list[str]:
    """Name each skill under `tree` whose frontmatter holds the key.

    The value and the letter case of the key do not matter.

    Returns:
        The folder name of each such skill, sorted.
    """
    return sorted(
        skill_md.parent.name
        for skill_md in tree.glob("skills/*/SKILL.md")
        if any(
            str(name).lower() == KEY
            for name in frontmatter_of(skill_md.read_text(encoding="utf-8"))
        )
    )


@pytest.mark.parametrize("host", sorted(HOSTS))
def test_no_shipped_skill_hides_from_the_model(host: str) -> None:
    tree = REPO / HOSTS[host][1]
    expect(f"{tree} has no skills", ok=any(tree.glob("skills/*/SKILL.md")))
    hidden = hidden_skills(tree)
    expect(
        f"{host}: {hidden} set {KEY}. The full plugin is the default install; a hidden "
        "skill needs a new amendment to ADR-064 (amendment 2026-12-15, decision 2)",
        ok=not hidden,
    )


@pytest.mark.parametrize(
    "line", [f"{KEY}: true", f"{KEY}: false", "Disable-Model-Invocation: true"]
)
def test_hidden_skills_finds_the_key_with_any_value_or_case(tmp_path: Path, line: str) -> None:
    tree = make_plugin(
        tmp_path / "plugin",
        {
            "open": "---\nname: open\n---\nbody\n",
            "shut": f"---\nname: shut\n{line}\n---\nbody\n",
        },
    )
    expect_equal(hidden_skills(tree), ["shut"])


@pytest.mark.parametrize("host", sorted(HOSTS))
def test_marketplace_installs_the_whole_tree(host: str) -> None:
    marketplace, tree = HOSTS[host]
    listing = json.loads((REPO / marketplace).read_text(encoding="utf-8"))
    entries = [entry for entry in listing["plugins"] if entry["name"] == PLUGIN]
    expect_equal(len(entries), 1)
    expect_equal(entries[0]["source"], f"./{tree}")
    manifest = json.loads(
        (REPO / tree / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8")
    )
    expect_equal(manifest["name"], PLUGIN)
    # No `skills` field in either file, so the host loads every folder under `skills/`.
    expect("the marketplace entry sets `skills`", ok="skills" not in entries[0])
    expect("the plugin manifest sets `skills`", ok="skills" not in manifest)
