"""The default install is the full plugin (ADR-064, amendment 2026-12-15).

No shipped skill on the Claude Code tree or the Copilot CLI tree hides from
the model, and each marketplace installs its whole tree.

This file imports nothing from the lean profile tests. A change to the lean
build or to its test helpers cannot move this pin.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[1]
PLUGIN = "project-toolkit"
KEY = "disable-model-invocation"
# Host name: (marketplace file, plugin tree), both relative to the repository root.
HOSTS = {
    "claude": (".claude-plugin/marketplace.json", "src/claude"),
    "copilot-cli": (".github/plugin/marketplace.json", "src/copilot-cli"),
}


def expect(message: str, *, ok: bool) -> None:
    """Fail the test with `message` when `ok` is false."""
    if not ok:
        pytest.fail(message)


def frontmatter_keys(text: str) -> list[str]:
    """Read the top-level frontmatter key names of one skill file.

    A fence is a line that holds `---` and nothing else. The first line of the
    file opens the frontmatter, and the next such line closes it.

    Returns:
        Each key name in lower case. The list is empty when the file does not
        start with a frontmatter mapping.
    """
    first, *rest = text.replace("\r\n", "\n").split("\n")
    if first != "---" or "---" not in rest:
        return []
    try:
        block = yaml.safe_load("\n".join(rest[: rest.index("---")]))
    except yaml.YAMLError:
        # unread_skills reports all affected skill names in one failure.
        return []
    return [str(name).lower() for name in block] if isinstance(block, dict) else []


def hidden_skills(tree: Path) -> list[str]:
    """Name each skill under `tree` whose frontmatter holds the key.

    The value and the letter case of the key do not matter.

    Returns:
        The folder name of each such skill, sorted.
    """
    return sorted(
        skill_md.parent.name
        for skill_md in tree.glob("skills/*/SKILL.md")
        if KEY in frontmatter_keys(skill_md.read_text(encoding="utf-8"))
    )


def unread_skills(tree: Path) -> list[str]:
    """Name each skill under `tree` whose frontmatter this file cannot read.

    The key check cannot see such a skill, so the shipped trees must hold none.

    Returns:
        The folder name of each such skill, sorted.
    """
    return sorted(
        skill_md.parent.name
        for skill_md in tree.glob("skills/*/SKILL.md")
        if not frontmatter_keys(skill_md.read_text(encoding="utf-8"))
    )


@pytest.mark.parametrize("host", sorted(HOSTS))
def test_no_shipped_skill_hides_from_the_model(host: str) -> None:
    tree = REPO / HOSTS[host][1]
    expect(f"{tree} has no skills", ok=any(tree.glob("skills/*/SKILL.md")))
    unread = unread_skills(tree)
    expect(f"{host}: no frontmatter read for {unread}", ok=not unread)
    hidden = hidden_skills(tree)
    expect(
        f"{host}: {hidden} set {KEY}. The full plugin is the default install; a hidden "
        "skill needs a new amendment to ADR-064 (amendment 2026-12-15, decision 2)",
        ok=not hidden,
    )


@pytest.mark.parametrize(
    "line", [f"{KEY}: true", f"{KEY}: false", "Disable-Model-Invocation: true"]
)
def test_the_scan_finds_the_key_and_names_an_unread_file(tmp_path: Path, line: str) -> None:
    skills = {
        "open": "---\nname: open\n---\nbody\n",
        "shut": f"---\nname: shut\n{line}\n---\nbody\n",
        "bare": "A skill file with no frontmatter.\n",
        "broken": "---\nname: [invalid\n---\nbody\n",
    }
    for name, text in skills.items():
        (tmp_path / "skills" / name).mkdir(parents=True)
        (tmp_path / "skills" / name / "SKILL.md").write_text(text, encoding="utf-8")
    found = hidden_skills(tmp_path)
    expect(f"expected ['shut'], got {found}", ok=found == ["shut"])
    unread = unread_skills(tmp_path)
    expect(f"expected ['bare', 'broken'], got {unread}", ok=unread == ["bare", "broken"])


def test_a_fence_is_a_whole_line() -> None:
    # A value that ends in `---` does not close the frontmatter.
    text = f"---\nname: late\ndescription: ends in ---\n{KEY}: true\n---\nbody\n"
    keys = frontmatter_keys(text)
    expect(f"expected the key {KEY} after the value line, got {keys}", ok=KEY in keys)


@pytest.mark.parametrize("host", sorted(HOSTS))
def test_marketplace_installs_the_whole_tree(host: str) -> None:
    marketplace, tree = HOSTS[host]
    listing = json.loads((REPO / marketplace).read_text(encoding="utf-8"))
    entries = [entry for entry in listing["plugins"] if entry["name"] == PLUGIN]
    expect(f"{marketplace}: {len(entries)} entries named {PLUGIN}", ok=len(entries) == 1)
    source = entries[0]["source"]
    expect(f"{marketplace}: source is {source}, not ./{tree}", ok=source == f"./{tree}")
    manifest = json.loads(
        (REPO / tree / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8")
    )
    expect(f"{tree}: the manifest name is {manifest['name']}", ok=manifest["name"] == PLUGIN)
    # No `skills` field in either file, so the host loads every folder under `skills/`.
    expect("the marketplace entry sets `skills`", ok="skills" not in entries[0])
    expect("the plugin manifest sets `skills`", ok="skills" not in manifest)
