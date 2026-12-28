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


RENDERED = sorted(
    path.relative_to(ROOT).as_posix()
    for name in AGENTS
    for path in (ROOT / "src").glob(f"**/{name}*.md")
)


def test_every_known_agent_copy_is_found() -> None:
    """The checks below read what the glob finds, so an empty glob must not pass them."""
    known = {*PATHS, *(f"src/cursor/agents/{name}.md" for name in AGENTS)}
    if missing := known - set(RENDERED):
        pytest.fail(f"the glob misses {sorted(missing)}")


@pytest.mark.parametrize("path", RENDERED)
def test_a_large_pool_needs_a_supplied_draw(path: str) -> None:
    """Neither agent has a random source, so neither may pick its own sample (issue #8285)."""
    text = " ".join((ROOT / path).read_text(encoding="utf-8").split())
    exit_step = "for that group and omit it" if "failure-mode-judge" in path else "and stop"
    rule = (
        "Above 25, use a supplied draw only if it states the same N and gives 25 distinct "
        f"positions from 0 to N-1. Otherwise report NOT SAMPLED {exit_step}"
    )
    if rule not in text or "you have no random source" not in text:
        pytest.fail(f"{path} does not require a supplied draw above 25 runs")
    if "draw 25" in text.lower():
        pytest.fail(f"{path} tells the agent to draw its own sample")


@pytest.mark.parametrize("path", [p for p in RENDERED if "failure-analyst" in p])
def test_only_a_readable_log_supplies_a_first_cause(path: str) -> None:
    """An incomplete log can miss the first error, so it cannot name the cause."""
    text = " ".join((ROOT / path).read_text(encoding="utf-8").split())
    if "trace each readable log's first causal error" not in text:
        pytest.fail(f"{path} takes a first cause from an incomplete log")
