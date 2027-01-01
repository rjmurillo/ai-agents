"""The claim gate reaches the measured-effect protocol, and the protocol keeps its rules."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
REFERENCE = "references/measured-effect-claims.md"
SKILL_NAME = "ai-agents-external-claims"
LINKING_TREES = ("claude", "codex", "copilot-cli", "cursor", "muse")
CLAUDE_SKILL = REPO_ROOT / "src/claude/skills" / SKILL_NAME
HERMES_SKILL = REPO_ROOT / "src/hermes/project-toolkit-delivery/skills" / SKILL_NAME
METHODOLOGY = REPO_ROOT / ".claude/skills/ai-agents-research-methodology/SKILL.md"

EIGHT_RULES = (
    "Scope the claim before the run",
    "Never one trial",
    "Use two task sets when the claim generalizes",
    "Measure the total bill and the cost per accepted outcome",
    "A tool's own savings counter is never evidence",
    "Put quality beside cost",
    "Decompose the effect",
    "Publish the protocol with the claim",
)


def _flat(text: str) -> str:
    return " ".join(text.split())


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _section(text: str, heading: str) -> str:
    return text.split(f"## {heading}\n", 1)[1].split("\n## ", 1)[0]


@pytest.fixture(scope="module")
def protocol() -> str:
    return _read(CLAUDE_SKILL / REFERENCE)


@pytest.mark.parametrize("tree", LINKING_TREES)
def test_skill_gate_sentence_links_a_protocol_that_ships_beside_it(tree: str) -> None:
    skill_dir = REPO_ROOT / "src" / tree / "skills" / SKILL_NAME

    gate = f"Meet all eight rules in [{REFERENCE}]({REFERENCE}) before it ships."
    assert gate in _read(skill_dir / "SKILL.md")
    assert (skill_dir / REFERENCE).is_file()


def test_hermes_copy_has_no_dangling_link() -> None:
    """Hermes leaves the file out for its file budget, so its skill must not name it."""
    assert not (HERMES_SKILL / REFERENCE).exists()
    assert "measured-effect-claims" not in _read(HERMES_SKILL / "SKILL.md")


@pytest.mark.parametrize("skill_dir", [CLAUDE_SKILL, HERMES_SKILL], ids=["claude", "hermes"])
class TestGateIsWholeInEachCopy:
    """The Hermes renderer drops lines that name an excluded file; the gate must survive."""

    def test_states_the_core_bar(self, skill_dir: Path) -> None:
        text = _flat(_read(skill_dir / "SKILL.md"))

        assert "at least 5 paired trials per arm" in text
        assert "not from the tool's own counter" in text
        assert "crosses zero reads `no measured effect`" in text

    def test_adjunct_mode_does_not_skip_our_own_effect(self, skill_dir: Path) -> None:
        text = _flat(_read(skill_dir / "SKILL.md"))
        adjunct = text[text.index("a measured effect of our own work") :][:300]

        assert "the skip below does not apply" in adjunct
        assert "category `statistic`" in adjunct

    def test_description_routes_our_own_effect_here(self, skill_dir: Path) -> None:
        """A full session cuts each description to 70 characters, so the words come first."""
        match = re.search(r'^description: "(.+)"$', _read(skill_dir / "SKILL.md"), re.M)

        assert match is not None
        assert "our own cost, speed, or quality claims" in match[1][:70]


def test_verification_checklist_names_the_protocol() -> None:
    assert f"`{REFERENCE}`" in _section(_read(CLAUDE_SKILL / "SKILL.md"), "Verification")


def test_research_claim_gate_lists_our_own_measured_effect() -> None:
    text = _flat(_read(REPO_ROOT / "src/claude/skills/research/SKILL.md"))

    assert "A measured cost, speed, or quality effect of our own work goes on the list" in text


def test_methodology_skill_points_to_the_protocol() -> None:
    text = _flat(_read(METHODOLOGY))

    assert f"`{SKILL_NAME}` (`{REFERENCE}`)" in text


def test_protocol_holds_the_eight_rules_in_order(protocol: str) -> None:
    rules = re.findall(r"^\d+\. \*\*(.+?)\.\*\*", _section(protocol, "The eight rules"), re.M)

    assert tuple(rules) == EIGHT_RULES


@pytest.mark.parametrize(
    "requirement",
    [
        "at least 5 paired trials per arm",
        "Never headline the best run",
        "one independent benchmark",
        "State the pass rate per arm, the cost per pass, and the interval",
        "An interval that crosses zero means the claim is `no measured effect`",
        "A claim whose protocol a reader cannot open does not ship",
    ],
)
def test_rules_state_each_binding_requirement(protocol: str, requirement: str) -> None:
    assert requirement in _flat(_section(protocol, "The eight rules"))


@pytest.mark.parametrize(
    ("result", "verdict"),
    [
        ("Fewer than 5 paired trials per arm", "No effect claim"),
        ("The interval crosses zero", "`no measured effect`"),
        ("The two task sets disagree", "No general claim"),
        ('You want to say "no quality loss"', "a margin set before the run"),
    ],
)
def test_verdict_table_refuses_a_weak_result(protocol: str, result: str, verdict: str) -> None:
    rows = [r for r in _section(protocol, "Verdict wording").splitlines() if result in r]

    assert len(rows) == 1
    assert verdict in rows[0]


@pytest.mark.parametrize(
    ("heading", "clause"),
    [
        ("Verdict wording", "on our task set and an independent one"),
        ("Verdict wording", "the pass rate per arm, and the scope from rule 1"),
        ("Verdict wording", "or only one interval excludes zero"),
        ("Verdict wording", "A weak number does not ship in softer words either"),
        ("Verdict wording", "Report it only with at least 5 paired trials per arm"),
        ("Verdict wording", "beside the verdict for a metric that has an interval"),
        ("Verdict wording", "put that metric and its interval in the place of cost"),
        ("Verdict wording", "That is not an empty field. Transcripts then holds the raw run logs"),
        ("Protocol block", "An empty Command, Trials, Pass rate, or Transcripts field blocks"),
        ("Ledger entry", "Never mark it `qualified` and keep the effect"),
        ("Worked example: Caveman", 'and never as "7% cheaper"'),
    ],
)
def test_protocol_closes_each_way_around_the_rules(
    protocol: str, heading: str, clause: str
) -> None:
    assert clause in _flat(_section(protocol, heading))
