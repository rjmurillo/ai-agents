"""The factory changes its instructions through skillopt and skill-bootstrap.

The factory page holds only repository facts. The two skills own the procedure.
These tests fail when a factory document stops naming the route, or when the
page and the skills stop agreeing on the change types.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SKILLS = ROOT / "src" / "claude" / "skills"
sys.path.insert(0, str(SKILLS / "skillopt" / "scripts"))

import change_record  # noqa: E402

FACTORY = ".project-toolkit/factory"
PAGE = f"{FACTORY}/instruction-changes.md"
HYPOTHESIZE = f"{FACTORY}/improvement-loop/prompts/hypothesize.md"
CANDIDATE = f"{FACTORY}/improvement-loop/prompts/candidate.md"
JUDGE = ".project-toolkit/operations/friction-judge/README.md"
WIRED = (
    HYPOTHESIZE,
    CANDIDATE,
    JUDGE,
    f"{FACTORY}/director.md",
    f"{FACTORY}/threads.md",
)
# Each page that dispatcher.md links is part of the pinned dispatcher config. The
# route is not, so the dispatcher names the skill and does not link the page.
DISPATCHER = f"{FACTORY}/dispatcher/dispatcher.md"
LINK = re.compile(r"\]\(([^)#\s]+)(#[^)\s]+)?\)")


def _read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def _flat(relative: str) -> str:
    return " ".join(_read(relative).split())


def _section(relative: str, heading: str) -> str:
    return _read(relative).split(f"\n## {heading}\n", 1)[1].split("\n## ", 1)[0]


def _type_rows() -> list[tuple[str, str, str]]:
    section = _section(PAGE, "The six types in this repository")
    return re.findall(r"^\| `([a-z-]+)` \| (.+?) \| (.+?) \|$", section, re.MULTILINE)


def _links_to_page(relative: str) -> bool:
    folder = (ROOT / relative).parent
    targets = (match.group(1) for match in LINK.finditer(_read(relative)))
    return any(
        (folder / target).resolve() == (ROOT / PAGE).resolve()
        for target in targets
        if "://" not in target
    )


@pytest.mark.parametrize("relative", WIRED)
def test_each_factory_document_links_the_route(relative: str) -> None:
    assert _links_to_page(relative)


@pytest.mark.parametrize("relative", [*WIRED, DISPATCHER, f"{FACTORY}/dispatcher/README.md"])
def test_each_document_that_directs_a_change_names_the_skill(relative: str) -> None:
    assert "`skillopt`" in _read(relative)


def test_the_dispatcher_sends_a_rule_defect_down_the_route() -> None:
    section = " ".join(_section(DISPATCHER, "Retry budget").split())
    assert "changes this rule by the `skillopt` skill, Instruction changes." in section


@pytest.mark.parametrize(
    ("skill", "heading"),
    [("skillopt", "Instruction changes"), ("skill-bootstrap", "Repeated instruction changes")],
)
def test_the_page_names_a_section_that_the_skill_has(skill: str, heading: str) -> None:
    assert f"[`{skill}`](../../src/claude/skills/{skill}/SKILL.md), {heading} |" in _read(PAGE)
    assert f"\n## {heading}\n" in (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8")


def test_the_page_lists_the_types_the_checker_accepts() -> None:
    assert [row[0] for row in _type_rows()] == list(change_record.TYPES)


@pytest.mark.parametrize("row", _type_rows(), ids=lambda row: row[0])
def test_each_type_has_two_merged_instances_and_a_guard_that_exists(
    row: tuple[str, str, str],
) -> None:
    _, instances, guards = row
    assert len(set(re.findall(r"#(\d+)", instances))) >= 2
    paths = re.findall(r"`(tests/[^`]+)`", guards)
    assert paths
    assert [path for path in paths if not (ROOT / path).exists()] == []


def test_every_relative_link_on_the_page_resolves() -> None:
    folder = (ROOT / PAGE).parent
    targets = [match.group(1) for match in LINK.finditer(_read(PAGE))]
    assert targets
    assert [target for target in targets if not (folder / target).exists()] == []


def test_the_command_on_the_page_reaches_the_checker(tmp_path: Path) -> None:
    command = re.search(r"python (\S+change_record\.py) (check)", _read(PAGE))
    assert command is not None
    assert (ROOT / command.group(1)).resolve() == Path(change_record.__file__).resolve()
    missing = str(tmp_path / "change.json")
    assert change_record.main([command.group(2), "--repo", str(ROOT), "--record", missing]) == 2


def test_the_hypothesis_names_the_type_the_evidence_and_the_carriers() -> None:
    text = _flat(HYPOTHESIZE)
    step = text.split("3. Write the hypothesis", 1)[1].split(" 4. ", 1)[0]
    assert "Add the change type, its evidence, and each carrier" in step


def test_the_candidate_checks_the_record_after_it_measures() -> None:
    text = _flat(CANDIDATE)
    assert text.index("4. Run the same eval command") < text.index("5. For an instruction change")


def test_the_route_leaves_the_loop_gate_and_path_limits_alone() -> None:
    assert "It does not replace the merge gate." in _flat(CANDIDATE)
    assert "A carrier in `protected_paths` means that the fix needs that path" in _flat(CANDIDATE)
    assert "does not change who may edit a path, any gate, or any wait" in _flat(PAGE)
    assert "Do not run a second one." in _flat(PAGE)


def test_a_second_uncovered_filing_goes_to_skill_bootstrap() -> None:
    assert "the second filing names `skill-bootstrap` as the next step" in _flat(PAGE)
    assert "`skill-bootstrap` route" in _flat(JUDGE)


def test_an_unread_live_copy_is_reported_and_never_called_done() -> None:
    record = " ".join(_section(PAGE, "Change record here").split())
    assert "Report `CHANGED_NOT_PROPAGATED`" in record
    assert "name the unread copy and its owner to June" in record


def test_the_worker_brief_names_the_type_and_the_route() -> None:
    text = (ROOT / DISPATCHER).read_text(encoding="utf-8")
    brief = text.split("\n## Worker brief\n", 1)[1].split("\n### ", 1)[0]
    words = " ".join(brief.split())
    assert "the brief names the change type and its evidence" in words
    assert "The worker follows the `skillopt` skill, Instruction changes." in words
