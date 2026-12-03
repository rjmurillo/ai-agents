"""The Graduate step must not claim the skillbook CLI turns observations into policies.

Owner decision D4 removed the `skillbook` agent. The `skillbook` CLI that stays
(`scripts/skillbook.py`) only retiers policies already in the registry from eval
evidence. These tests tie the two templates that describe the observation loop
to the real CLI subcommands, so a claim the CLI cannot back fails here.
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
RESEARCH_FRONTIER = REPO_ROOT / "templates" / "skills" / "ai-agents-research-frontier.SKILL.md.tmpl"
ARCHITECTURE_CONTRACT = (
    REPO_ROOT / "templates" / "skills" / "ai-agents-architecture-contract.SKILL.md.tmpl"
)
PROGRAM_3_REFERENCE = (
    REPO_ROOT
    / ".claude"
    / "skills"
    / "ai-agents-research-frontier"
    / "references"
    / "program3-self-improving-loop.md"
)
SKILLBOOK_CLI = REPO_ROOT / "scripts" / "skillbook.py"
# Phrases that say the CLI or the removed agent creates a policy from an observation.
OVERSTATEMENTS = (
    re.compile(r"Graduate via the\s+`?skillbook", re.IGNORECASE),
    re.compile(r"`skillbook`\s+CLI\s+graduates", re.IGNORECASE),
    re.compile(r"skillbook\s+agent\s+graduates", re.IGNORECASE),
)


def _cli_subcommands() -> set[str]:
    spec = importlib.util.spec_from_file_location("skillbook_cli_under_test", SKILLBOOK_CLI)
    if spec is None or spec.loader is None:
        pytest.fail(f"cannot load {SKILLBOOK_CLI}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    usage = " ".join(module.build_parser().format_usage().split())
    match = re.search(r"\{([a-z,]+)\}", usage)
    if match is None:
        pytest.fail(f"skillbook usage lists no subcommands: {usage}")
    return set(match.group(1).split(","))


def _program_3_section() -> str:
    text = RESEARCH_FRONTIER.read_text(encoding="utf-8")
    return text.split("## Program 3: Self-Improving Loop", 1)[1].split("\n---", 1)[0]


@pytest.mark.parametrize(
    "path", [RESEARCH_FRONTIER, ARCHITECTURE_CONTRACT, PROGRAM_3_REFERENCE], ids=lambda p: p.name
)
def test_template_does_not_say_the_skillbook_graduates_observations(path: Path) -> None:
    text = " ".join(path.read_text(encoding="utf-8").split())
    found = [p.pattern for p in OVERSTATEMENTS if p.search(text)]
    if found:
        pytest.fail(f"{path.name} overstates what skillbook does: {found}")


def test_research_frontier_names_only_real_skillbook_subcommands() -> None:
    section = " ".join(_program_3_section().split())
    match = re.search(r"retiers policies[^()]*\(([^)]*)\)", section)
    if match is None:
        pytest.fail("Program 3 does not list the CLI subcommands it relies on")
    named = set(re.findall(r"`([a-z]+)`", match.group(1)))
    if not named:
        pytest.fail("Program 3 lists no subcommands")
    unknown = named - _cli_subcommands()
    if unknown:
        pytest.fail(f"unknown subcommands: {sorted(unknown)}")


def test_research_frontier_says_graduation_is_by_hand() -> None:
    section = " ".join(_program_3_section().split())
    missing = [p for p in ("Graduate has no producer", "by hand") if p not in section]
    if missing:
        pytest.fail(f"Program 3 omits: {missing}")


def test_architecture_contract_says_a_human_graduates_the_pattern() -> None:
    text = " ".join(ARCHITECTURE_CONTRACT.read_text(encoding="utf-8").split())
    missing = [
        p
        for p in ("a human graduates a pattern", "only retiers policies already in the registry")
        if p not in text
    ]
    if missing:
        pytest.fail(f"architecture contract omits: {missing}")
