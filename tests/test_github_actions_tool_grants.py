"""Agents grant the GitHub Actions tools the MCP server registers (issue #8130).

GitHub MCP Server v2.3.0 registers ``actions_list``, ``actions_get``,
``actions_run_trigger``, and ``get_job_logs``. The older names, such as
``list_workflow_runs``, are values of the ``method`` argument. A host matches a
grant against the registered name, so a method name in a grant list gives no tool.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]

# The `actionsMethod*` constants of pkg/github/actions.go at v2.3.0, plus the
# pre-consolidation names in pkg/github/deprecated_tool_aliases.go at v2.3.0.
ACTIONS_METHOD_NAMES = frozenset(
    {
        "list_workflows",
        "list_workflow_runs",
        "list_workflow_jobs",
        "list_workflow_run_artifacts",
        "get_workflow",
        "get_workflow_run",
        "get_workflow_job",
        "get_workflow_run_usage",
        "get_workflow_run_logs",
        "get_workflow_run_logs_url",
        "get_workflow_job_logs",
        "download_workflow_run_artifact",
        "run_workflow",
        "rerun_workflow_run",
        "rerun_failed_jobs",
        "cancel_workflow_run",
        "delete_workflow_run_logs",
    }
)
ACTIONS_READ_TOOLS = frozenset({"actions_list", "actions_get", "get_job_logs"})

# Found on disk, so the checks cover a new host tree without an edit here. The
# `.claude/agents` and `.github/agents` entries are links to these files.
AGENT_FILES = tuple(
    sorted(
        path
        for tree in (REPO_ROOT / "src").rglob("*agents")
        for path in tree.glob("*")
        if path.suffix in {".md", ".toml"}
    )
)
ANALYST_FILES = tuple(path for path in AGENT_FILES if path.name.startswith("analyst."))
# A Cursor agent has no `tools` list: it inherits the tools of the session.
GRANTING_ANALYST_FILES = tuple(
    path for path in ANALYST_FILES if path.parent != REPO_ROOT / "src/cursor/agents"
)
TOOLSET_FILES = (REPO_ROOT / "templates/toolsets.yaml", REPO_ROOT / ".vscode/toolsets.jsonc")

_GRANT = re.compile(r"(?:mcp__github__|\bgithub/)(\w+)")
_TRIGGER = re.compile(r"(?:mcp__github__|(?<![.\w])github/)(?:actions_run_trigger|\*)")


def _relative(path: Path) -> str:
    return path.relative_to(REPO_ROOT).as_posix()


def _split(text: str) -> tuple[str, str]:
    """Split an agent file.

    Returns:
        The frontmatter and the body.
    """
    _, frontmatter, body = text.split("---\n", 2)
    return frontmatter, body


def _github_grants(frontmatter: str) -> set[str]:
    """Read the ``tools`` list, which a host stores as a YAML list or a comma string.

    Returns:
        The bare names of the granted GitHub MCP tools.
    """
    tools = (yaml.safe_load(frontmatter) or {}).get("tools") or []
    entries = tools.split(",") if isinstance(tools, str) else tools
    return {match[1] for entry in entries if (match := _GRANT.fullmatch(str(entry).strip()))}


def _dead_names(text: str) -> set[str]:
    """Find method names that the text spells as GitHub MCP tools.

    Returns:
        The Actions method names in use as tool names.
    """
    return set(_GRANT.findall(text)) & ACTIONS_METHOD_NAMES


def test_the_analyst_trees_are_the_known_ones() -> None:
    """An empty scan would pass every check below, and a new tree needs a grant decision."""
    trees = {path.parent.relative_to(REPO_ROOT).as_posix() for path in ANALYST_FILES}
    expected = {
        "src/claude/agents",
        "src/copilot-cli/agents",
        "src/cursor/agents",
        "src/vs-code-agents",
    }
    if trees != expected:
        pytest.fail(f"the analyst ships in {sorted(trees)}")


@pytest.mark.parametrize("path", [*AGENT_FILES, *TOOLSET_FILES], ids=_relative)
def test_no_method_name_is_named_as_a_tool(path: Path) -> None:
    dead = _dead_names(path.read_text(encoding="utf-8"))
    if dead:
        pytest.fail(f"{_relative(path)} names Actions methods as tools: {sorted(dead)}")


@pytest.mark.parametrize("path", GRANTING_ANALYST_FILES, ids=_relative)
def test_analyst_grants_the_actions_read_tools(path: Path) -> None:
    frontmatter, _ = _split(path.read_text(encoding="utf-8"))
    missing = ACTIONS_READ_TOOLS - _github_grants(frontmatter)
    if missing:
        pytest.fail(f"{_relative(path)} does not grant {sorted(missing)}")


@pytest.mark.parametrize(
    ("tool", "method"),
    [("actions_get", "get_workflow_run"), ("actions_list", "list_workflow_runs")],
)
@pytest.mark.parametrize("path", ANALYST_FILES, ids=_relative)
def test_analyst_routing_table_names_the_method(path: Path, tool: str, method: str) -> None:
    _, body = _split(path.read_text(encoding="utf-8"))
    rows = [line for line in body.splitlines() if line.startswith("|") and tool in line]
    if not any(f"`method`: `{method}`" in row for row in rows):
        pytest.fail(f"{_relative(path)} routes no URL to {tool} with method {method}")


@pytest.mark.parametrize("path", [*AGENT_FILES, *TOOLSET_FILES], ids=_relative)
def test_no_agent_or_toolset_grants_the_trigger_tool(path: Path) -> None:
    """``actions_run_trigger`` can cancel a run and delete its logs. A wildcard grants it too."""
    if _TRIGGER.search(path.read_text(encoding="utf-8")):
        pytest.fail(f"{_relative(path)} grants actions_run_trigger")


@pytest.mark.parametrize(
    ("text", "grants_trigger"),
    [
        ("mcp__github__actions_run_trigger", True),
        ("- github/actions_run_trigger", True),
        ("mcp__github__*", True),
        ("- github/*", True),
        ("- github/actions_list", False),
        ("`.github/*`", False),
    ],
)
def test_the_trigger_pattern(text: str, *, grants_trigger: bool) -> None:
    if bool(_TRIGGER.search(text)) is not grants_trigger:
        pytest.fail(f"{text!r}: expected a trigger grant to be {grants_trigger}")


@pytest.mark.parametrize("path", TOOLSET_FILES, ids=_relative)
@pytest.mark.parametrize("toolset", ["github-oversight", "github-cicd"])
def test_shared_toolset_grants_the_actions_reads(path: Path, toolset: str) -> None:
    # JSON is valid YAML, so one parser reads both files once the `//` lines are gone.
    text = re.sub(r"(?m)^\s*//.*$", "", path.read_text(encoding="utf-8"))
    tools = yaml.safe_load(text)[toolset]["tools"]
    missing = {"github/actions_list", "github/actions_get"} - set(tools)
    if missing:
        pytest.fail(f"{toolset} in {_relative(path)} does not grant {sorted(missing)}")


@pytest.mark.parametrize(
    ("text", "dead"),
    [
        ("  - mcp__github__get_workflow_run\n", {"get_workflow_run"}),
        ('"github/list_workflow_runs",', {"list_workflow_runs"}),
        ("- github/run_workflow", {"run_workflow"}),
        ("mcp__github__actions_get", set()),
        ("github/actions_run_trigger", set()),
        ("`method`: `get_workflow_run`", set()),
    ],
)
def test_only_a_method_name_grant_is_dead(text: str, dead: set[str]) -> None:
    if _dead_names(text) != dead:
        pytest.fail(f"{text!r} gives {_dead_names(text)}, expected {dead}")
