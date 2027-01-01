"""The claim gate reaches the measured-effect protocol, and the protocol keeps its rules."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
REFERENCE = "references/measured-effect-claims.md"
SKILL_NAME = "ai-agents-external-claims"
LINKING_TREES = ("claude", "codex", "copilot-cli", "cursor", "muse")
HERMES_SKILL = REPO_ROOT / "src/hermes/project-toolkit-delivery/skills" / SKILL_NAME


def _flat(path: Path) -> str:
    return " ".join(path.read_text(encoding="utf-8").split())


@pytest.fixture(scope="module")
def protocol() -> str:
    return (REPO_ROOT / "src/claude/skills" / SKILL_NAME / REFERENCE).read_text(encoding="utf-8")


@pytest.mark.parametrize("tree", LINKING_TREES)
def test_skill_links_a_protocol_that_ships_beside_it(tree: str) -> None:
    skill_dir = REPO_ROOT / "src" / tree / "skills" / SKILL_NAME

    assert f"]({REFERENCE})" in (skill_dir / "SKILL.md").read_text(encoding="utf-8")
    assert (skill_dir / REFERENCE).is_file()


def test_hermes_copy_has_no_dangling_link() -> None:
    """Hermes leaves the file out for its file budget, so its skill must not name it."""
    assert not (HERMES_SKILL / REFERENCE).exists()
    assert "measured-effect-claims" not in (HERMES_SKILL / "SKILL.md").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "skill_md",
    [REPO_ROOT / "src/claude/skills" / SKILL_NAME / "SKILL.md", HERMES_SKILL / "SKILL.md"],
    ids=["claude", "hermes"],
)
def test_adjunct_mode_does_not_skip_our_own_measured_effect(skill_md: Path) -> None:
    text = _flat(skill_md)

    assert (
        "Activate too when the artifact states a measured effect of our own work. "
        "Its numbers come from this repository, but the skip below does not apply. "
        "Use category `statistic`."
    ) in text


def test_research_claim_gate_lists_our_own_measured_effect() -> None:
    text = _flat(REPO_ROOT / "src/claude/skills/research/SKILL.md")

    assert "A measured cost, speed, or quality effect of our own work goes on the list too." in text


def test_protocol_holds_eight_numbered_rules(protocol: str) -> None:
    section = protocol.split("## The eight rules\n", 1)[1].split("\n## ", 1)[0]

    assert re.findall(r"^(\d+)\. \*\*", section, re.MULTILINE) == [str(n) for n in range(1, 9)]


@pytest.mark.parametrize(
    "requirement",
    [
        "at least 5 paired trials per arm",
        "Never headline the best run",
        "one independent benchmark",
        "cost per accepted outcome",
        "A tool's own savings counter is never evidence",
        "An interval that crosses zero means the claim is `no measured effect`",
        "A claim whose protocol a reader cannot open does not ship",
    ],
)
def test_protocol_states_each_binding_requirement(protocol: str, requirement: str) -> None:
    assert requirement in " ".join(protocol.split())
