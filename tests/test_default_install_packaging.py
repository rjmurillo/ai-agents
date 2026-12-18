"""The default install is the full plugin (ADR-064, amendment 2026-12-15).

No shipped skill on the Claude Code tree or the Copilot CLI tree hides from
the model, and each marketplace installs its whole tree.

This file imports nothing from the lean profile tests. A change to the lean
build or to its test helpers cannot move this pin.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
import yaml

from scripts.hook_utilities.frontmatter_block import split_frontmatter

REPO = Path(__file__).resolve().parents[1]
PLUGIN = "project-toolkit"
KEY = "disable-model-invocation"
# Host name: (marketplace file, plugin tree), both relative to the repository root.
HOSTS = {
    "claude": (".claude-plugin/marketplace.json", "src/claude"),
    "copilot-cli": (".github/plugin/marketplace.json", "src/copilot-cli"),
}
# What a read of one `SKILL.md` can raise. PyYAML raises its own error for bad
# syntax, and a plain Python error when it builds a bad value (a date with
# month 13, an empty `!!int`) or meets deep nesting. `ValueError` also covers a
# file that is not UTF-8, and `LookupError` covers `KeyError` and `IndexError`.
UNREADABLE = (
    yaml.YAMLError,
    ArithmeticError,
    AttributeError,
    LookupError,
    RecursionError,
    TypeError,
    ValueError,
)
# The fields of one marketplace entry, or of one plugin manifest.
Fields = dict[str, str | list[str]]


def expect(message: str, *, ok: bool) -> None:
    """Fail the test with `message` when `ok` is false."""
    if not ok:
        pytest.fail(message)


def frontmatter_keys(text: str) -> list[str]:
    """Read the top-level frontmatter key names of one skill file.

    `split_frontmatter` finds the block. It is the fence rule of the
    validators and generators of this repository, so this pin and those gates
    read the same block. PyYAML raises an error for a block that it cannot
    read; `UNREADABLE` lists the classes, and `scan_skills` catches them.

    Returns:
        Each key name in lower case. The list is empty when the file does not
        start with a frontmatter mapping.
    """
    block = split_frontmatter(text)
    mapping = yaml.safe_load(block.raw) if block.found else None
    return [str(name).lower() for name in mapping] if isinstance(mapping, dict) else []


def scan_skills(tree: Path) -> tuple[list[str], list[str]]:
    """Read every skill once, including those in nested plugin folders.

    Returns:
        Hidden and unreadable skill folders, relative to the skills root. A
        folder whose file raised an error carries the class of that error.
    """
    root = tree / "skills"
    paths = sorted(root.rglob("SKILL.md"))
    expect(f"{tree} has no skills", ok=bool(paths))
    hidden: list[str] = []
    unread: list[str] = []
    for path in paths:
        name = path.parent.relative_to(root).as_posix()
        try:
            keys = frontmatter_keys(path.read_text(encoding="utf-8"))
        except UNREADABLE as error:
            # One failure reports every unread folder, so the scan goes on.
            unread.append(f"{name} ({type(error).__name__})")
            continue
        if KEY in keys:
            hidden.append(name)
        if not keys:
            unread.append(name)
    return hidden, unread


def expect_every_skill_listed(host: str, tree: Path) -> None:
    """Fail when a skill of `tree` hides from the model or has no readable frontmatter."""
    hidden, unread = scan_skills(tree)
    expect(f"{host}: no frontmatter read for {unread}", ok=not unread)
    expect(
        f"{host}: {hidden} set {KEY}. The full plugin is the default install; a hidden "
        "skill needs a new amendment to ADR-064 (amendment 2026-12-15, decision 2)",
        ok=not hidden,
    )


@pytest.mark.parametrize("host", sorted(HOSTS))
def test_no_shipped_skill_hides_from_the_model(host: str) -> None:
    expect_every_skill_listed(host, REPO / HOSTS[host][1])


@pytest.mark.parametrize(
    ("error", "line"),
    [
        (yaml.YAMLError, "name: [invalid"),
        (ValueError, "updated: 2001-13-45"),
        (KeyError, "flag: !!bool 'x'"),
        (IndexError, "count: !!int ''"),
        (AttributeError, "updated: !!timestamp 'x'"),
        (RecursionError, "deep: " + "[" * sys.getrecursionlimit()),
    ],
)
def test_bad_frontmatter_fails_with_the_skill_folder(
    tmp_path: Path, error: type[Exception], line: str
) -> None:
    # The line must still raise this error class in the installed PyYAML.
    with pytest.raises(error):
        yaml.safe_load(line)
    skills = {
        "open": "---\nname: open\n---\nbody\n",
        "pack/nested/bad": f"---\nname: bad\n{line}\n---\nbody\n",
    }
    for name, text in skills.items():
        (tmp_path / "skills" / name).mkdir(parents=True)
        (tmp_path / "skills" / name / "SKILL.md").write_text(text, encoding="utf-8")
    with pytest.raises(pytest.fail.Exception) as failure:
        expect_every_skill_listed("fixture", tmp_path)
    message = str(failure.value)
    expect(f"the failure does not name the folder: {message}", ok="pack/nested/bad" in message)
    expect(f"the failure names a readable skill: {message}", ok="'open'" not in message)


@pytest.mark.parametrize(
    "line", [f"{KEY}: true", f"{KEY}: false", "Disable-Model-Invocation: true"]
)
def test_the_scan_finds_the_key_and_names_an_unread_file(tmp_path: Path, line: str) -> None:
    skills = {
        "open": "---\nname: open\n---\nbody\n",
        "shut": f"---\nname: shut\n{line}\n---\nbody\n",
        "pack/nested/shut": f"---\nname: shut\n{line}\n---\nbody\n",
        "pack/nested/broken": "---\nname: [invalid\n---\nbody\n",
        "bare": "A skill file with no frontmatter.\n",
        "broken": "---\nname: [invalid\n---\nbody\n",
    }
    for name, text in skills.items():
        (tmp_path / "skills" / name).mkdir(parents=True)
        (tmp_path / "skills" / name / "SKILL.md").write_text(text, encoding="utf-8")
    found, unread = scan_skills(tmp_path)
    expect(f"unexpected hidden skills: {found}", ok=found == ["pack/nested/shut", "shut"])
    folders = [entry.partition(" ")[0] for entry in unread]
    expect(
        f"unexpected unread skills: {unread}",
        ok=folders == ["bare", "broken", "pack/nested/broken"],
    )
    # `bare` raised no error. Each broken file gives the class of its error.
    classes = [entry.partition(" ")[2] for entry in unread]
    expect(
        f"unexpected error classes: {unread}", ok=classes == ["", "(ParserError)", "(ParserError)"]
    )


def test_a_file_that_is_not_utf8_fails_with_the_skill_folder(tmp_path: Path) -> None:
    (tmp_path / "skills" / "latin").mkdir(parents=True)
    (tmp_path / "skills" / "latin" / "SKILL.md").write_bytes(b"---\nname: caf\xe9\n---\nbody\n")
    with pytest.raises(pytest.fail.Exception) as failure:
        expect_every_skill_listed("fixture", tmp_path)
    message = str(failure.value)
    expect(
        f"the failure does not name the folder: {message}",
        ok="latin (UnicodeDecodeError)" in message,
    )


def test_a_fence_is_a_whole_line() -> None:
    # A value that ends in `---` does not close the frontmatter.
    text = f"---\nname: late\ndescription: ends in ---\n{KEY}: true\n---\nbody\n"
    keys = frontmatter_keys(text)
    expect(f"expected the key {KEY} after the value line, got {keys}", ok=KEY in keys)


def test_the_fence_rule_is_the_rule_of_the_repository_parser() -> None:
    # `split_frontmatter` takes a fence of 3 or more hyphens and trailing spaces.
    text = f"----\nname: wide\n{KEY}: true\n--- \nbody\n"
    keys = frontmatter_keys(text)
    expect(f"expected the key {KEY} between the wide fences, got {keys}", ok=KEY in keys)


def expect_whole_tree_install(
    marketplace: str, tree: str, plugins: list[Fields], manifest: Fields
) -> None:
    """Fail unless `plugins` installs one plugin, and that plugin is the whole of `tree`."""
    names = [entry["name"] for entry in plugins]
    expect(
        f"{marketplace}: the plugins are {names}, not only {PLUGIN}. The full plugin is the "
        "default install; another plugin entry needs a new amendment to ADR-064 "
        "(amendment 2026-12-15, decision 1)",
        ok=names == [PLUGIN],
    )
    entry = plugins[0]
    source = entry["source"]
    expect(f"{marketplace}: source is {source}, not ./{tree}", ok=source == f"./{tree}")
    expect(f"{tree}: the manifest name is {manifest['name']}", ok=manifest["name"] == PLUGIN)
    # No `skills` field in either file, so the host loads every folder under `skills/`.
    expect("the marketplace entry sets `skills`", ok="skills" not in entry)
    expect("the plugin manifest sets `skills`", ok="skills" not in manifest)


@pytest.mark.parametrize("host", sorted(HOSTS))
def test_marketplace_installs_the_whole_tree(host: str) -> None:
    marketplace, tree = HOSTS[host]
    listing = json.loads((REPO / marketplace).read_text(encoding="utf-8"))
    manifest = json.loads(
        (REPO / tree / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8")
    )
    expect_whole_tree_install(marketplace, tree, listing["plugins"], manifest)


WHOLE: Fields = {"name": PLUGIN, "source": "./tree"}
PACK: Fields = {"name": f"{PLUGIN}-pack", "source": "./packs/pack"}


@pytest.mark.parametrize(
    ("plugins", "manifest", "fact"),
    [
        # A split into a core plugin and packs adds entries and keeps this one.
        ([WHOLE, PACK], {"name": PLUGIN}, f"{PLUGIN}-pack"),
        ([WHOLE, WHOLE], {"name": PLUGIN}, "not only"),
        ([PACK], {"name": PLUGIN}, f"{PLUGIN}-pack"),
        ([{**WHOLE, "source": "./tree/core"}], {"name": PLUGIN}, "./tree/core"),
        ([{**WHOLE, "skills": ["./skills/build"]}], {"name": PLUGIN}, "entry sets `skills`"),
        ([WHOLE], {"name": PLUGIN, "skills": ["./skills/build"]}, "manifest sets `skills`"),
        ([WHOLE], {"name": "other"}, "manifest name is other"),
    ],
)
def test_a_changed_install_fails_the_install_check(
    plugins: list[Fields], manifest: Fields, fact: str
) -> None:
    expect_whole_tree_install("fixture", "tree", [WHOLE], {"name": PLUGIN})
    with pytest.raises(pytest.fail.Exception) as failure:
        expect_whole_tree_install("fixture", "tree", plugins, manifest)
    message = str(failure.value)
    expect(f"the failure does not say {fact!r}: {message}", ok=fact in message)
