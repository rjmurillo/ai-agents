#!/usr/bin/env python3
"""Zero-token Claude Code smoke: the CLI discovers every shipped skill and agent.

``claude --plugin-dir <dir> plugin details project-toolkit`` makes no model call
and needs no login. Its component inventory prints one row per component kind,
such as ``Skills (65)  adr-generator, adr-review, ...``. This smoke reads the
``Skills`` and ``Agents`` rows and compares them with the tree under
``src/claude``: one skill per directory that holds a ``SKILL.md``, one agent per
``agents/*.md`` file stem. A skill or agent the CLI skips at load time is then a
failure, not a shorter list nobody reads.

The negative control copies the plugin, removes one skill and one agent, and
expects the inventory to lose exactly those two names. So the positive test
cannot pass from a cached or hardcoded listing.

Run locally:

    RUN_CLI_E2E=1 uv run pytest tests/e2e/test_claude_plugin_discovery_smoke.py \\
        -m "smoke and claude" -v
"""

from __future__ import annotations

import os
import re
import shutil
from typing import TYPE_CHECKING

import pytest
from test_claude_hook_discovery_smoke import PLUGIN_SRC, run_plugin_details

from tests.lib.cli_smoke_workflow import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

REMOVED_SKILL = "sync"
REMOVED_AGENT = "roadmap"
TAIL_CHARS = 600

_RUN = os.environ.get("RUN_CLI_E2E") == "1"
requires_claude = pytest.mark.skipif(
    not (_RUN and shutil.which("claude")),
    reason="needs RUN_CLI_E2E=1 and the claude CLI on PATH (no login or credits needed)",
)


def parse_inventory_row(text: str, label: str) -> tuple[int, set[str]] | None:
    """Read one component-inventory row.

    ``[ \\t]`` and not ``\\s`` separates the parts, so a zero-count row such as
    ``LSP servers (0)`` does not swallow the next line. Names stop at the first
    ``(``, which starts the note the CLI appends to some rows.

    Returns:
        ``(count, names)``, or None when the row is absent.
    """
    pattern = re.compile(rf"^[ \t]*{re.escape(label)}[ \t]*\((\d+)\)[ \t]*(.*)$", re.MULTILINE)
    match = pattern.search(text)
    if match is None:
        return None
    names_part = match.group(2).split("(", 1)[0]
    return int(match.group(1)), {name.strip() for name in names_part.split(",") if name.strip()}


def shipped_skills(plugin_dir: Path) -> set[str]:
    return {path.parent.name for path in (plugin_dir / "skills").glob("*/SKILL.md")}


def shipped_agents(plugin_dir: Path) -> set[str]:
    return {path.stem for path in (plugin_dir / "agents").glob("*.md")}


def plugin_details_stdout(plugin_dir: Path, tmp_path: Path) -> str:
    """Run ``plugin details`` under an empty home. Fails on a bad exit.

    The runner and its pinned-down environment come from the hook discovery
    smoke, so both smokes run the CLI the same way.

    Returns:
        The standard output of the command.
    """
    home = tmp_path / "home"
    cwd = tmp_path / "userland"
    home.mkdir(exist_ok=True)
    cwd.mkdir(exist_ok=True)
    run = run_plugin_details(plugin_dir, home, cwd)
    expect(
        run.returncode == 0,
        f"stdout={run.stdout[-TAIL_CHARS:]!r} stderr={run.stderr[-TAIL_CHARS:]!r}",
    )
    return run.stdout


def inventory(stdout: str, label: str) -> set[str]:
    """Read the names of one row. Fails when the row is absent or its count and names disagree.

    Returns:
        The component names on the row.
    """
    parsed = parse_inventory_row(stdout, label)
    if parsed is None:
        pytest.fail(f"no {label} row in output: {stdout[-TAIL_CHARS:]!r}")
    count, names = parsed
    if count != len(names):
        pytest.fail(f"{label} row count {count} differs from {len(names)} names")
    return names


@pytest.mark.smoke
@pytest.mark.claude
@requires_claude
def test_cli_discovers_every_shipped_skill_and_agent(tmp_path: Path) -> None:
    expected_skills = shipped_skills(PLUGIN_SRC)
    expected_agents = shipped_agents(PLUGIN_SRC)
    expect(bool(expected_skills), "no skill in the tree, so this would pass vacuously")
    expect(bool(expected_agents), "no agent in the tree, so this would pass vacuously")

    stdout = plugin_details_stdout(PLUGIN_SRC, tmp_path)

    skills = inventory(stdout, "Skills")
    agents = inventory(stdout, "Agents")
    expect(
        skills == expected_skills,
        f"not discovered: {sorted(expected_skills - skills)}; "
        f"not shipped: {sorted(skills - expected_skills)}",
    )
    expect(
        agents == expected_agents,
        f"not discovered: {sorted(expected_agents - agents)}; "
        f"not shipped: {sorted(agents - expected_agents)}",
    )


@pytest.mark.smoke
@pytest.mark.claude
@requires_claude
def test_cli_inventory_loses_a_removed_skill_and_agent(tmp_path: Path) -> None:
    """Negative control: the inventory follows the tree it is pointed at."""
    plugin = tmp_path / "plugin"
    shutil.copytree(PLUGIN_SRC, plugin, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.rmtree(plugin / "skills" / REMOVED_SKILL)
    (plugin / "agents" / f"{REMOVED_AGENT}.md").unlink()

    stdout = plugin_details_stdout(plugin, tmp_path)

    expect_equal(inventory(stdout, "Skills"), shipped_skills(PLUGIN_SRC) - {REMOVED_SKILL})
    expect_equal(inventory(stdout, "Agents"), shipped_agents(PLUGIN_SRC) - {REMOVED_AGENT})


def test_parse_inventory_row_reads_count_and_names() -> None:
    text = "Component inventory\n  Skills (2)  build, plan\n  Agents (1)  qa\n"
    expect_equal(parse_inventory_row(text, "Skills"), (2, {"build", "plan"}))
    expect_equal(parse_inventory_row(text, "Agents"), (1, {"qa"}))


def test_parse_inventory_row_zero_row_does_not_swallow_the_next_line() -> None:
    text = "  LSP servers (0)\n  Skills (1)  build\n"
    expect_equal(parse_inventory_row(text, "LSP servers"), (0, set()))


def test_parse_inventory_row_drops_the_trailing_note() -> None:
    text = "  Hooks (2)  Stop, UserPromptSubmit  (harness-only, no model context cost)\n"
    expect_equal(parse_inventory_row(text, "Hooks"), (2, {"Stop", "UserPromptSubmit"}))


@pytest.mark.parametrize("text", ["", "Component inventory\n", "  Skillset (3)  a, b, c\n"])
def test_parse_inventory_row_returns_none_without_the_row(text: str) -> None:
    expect_equal(parse_inventory_row(text, "Skills"), None)


def test_inventory_fails_when_the_count_and_the_names_disagree() -> None:
    with pytest.raises(pytest.fail.Exception, match="differs from"):
        inventory("  Skills (3)  build, plan\n", "Skills")


def test_the_removed_names_exist_in_the_shipped_tree() -> None:
    expect(REMOVED_SKILL in shipped_skills(PLUGIN_SRC), f"no shipped skill {REMOVED_SKILL}")
    expect(REMOVED_AGENT in shipped_agents(PLUGIN_SRC), f"no shipped agent {REMOVED_AGENT}")
