"""Verify the installed read-only failure agents cannot execute commands or modify evidence."""

from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
GITHUB_READS = {"actions_list", "actions_get", "get_job_logs", "get_file_contents"}


AGENTS = ("failure-analyst", "failure-mode-judge")
PATHS = [
    f"{root}/{name}{ext}"
    for name in AGENTS
    for root, ext in (
        ("src/claude/agents", ".md"),
        ("src/copilot-cli/agents", ".agent.md"),
        ("src/vs-code-agents", ".agent.md"),
    )
]


@pytest.mark.parametrize("path", PATHS)
def test_only_local_reads_and_github_evidence_tools(path: str) -> None:
    """A shared toolset expansion must not introduce shell, delegation or write grants."""
    text = (ROOT / path).read_text(encoding="utf-8")
    metadata = yaml.safe_load(text.split("---", 2)[1])
    if path.startswith("src/claude/"):
        expected = {"Read", "Glob", "Grep"} | {f"mcp__github__{name}" for name in GITHUB_READS}
    else:
        expected = {"read", "search"} | {f"github/{name}" for name in GITHUB_READS}
    actual = set(metadata["tools"])
    if actual != expected:
        pytest.fail(f"{path}: extra tools {actual - expected}, missing tools {expected - actual}")


@pytest.mark.parametrize("name", AGENTS)
def test_hosts_without_tool_restrictions_omit_agent(name: str) -> None:
    for host in ("codex", "muse"):
        for path in (ROOT / "src" / host / "agents").glob(f"{name}.*"):
            pytest.fail(f"{path} would run without the required tool restrictions")
