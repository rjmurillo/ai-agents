"""Contract tests for the retirement of `push-pr` into `ship` (issue #7587).

`ship` publishes a reviewed branch, so `push-pr` left the catalog. These tests
pin what a later edit can bring back without another gate noticing: a rendered
tree, a template, a docs page, an eval case tree, a live handoff that starts
`push-pr`, a routing query that targets it, and a Hermes pack that lists it.
"""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING

import pytest
import yaml

from tests.require_support import require
from tests.skills.fold_contract_support import (
    RENDERED_SKILL_ROOTS,
    REPO_ROOT,
    read_text,
    verify_retired_skill_sources_absent,
    verify_retired_skill_tree_absent,
)

if TYPE_CHECKING:
    from pathlib import Path


def _verify(condition: bool, message: str) -> None:
    """Fail the test with message unless condition is true.

    Args:
        condition: The check that must be true.
        message: The failure text.
    """
    require(condition, message)


_RETIRED = "push-pr"
_RETIRED_ROOTS = (
    *RENDERED_SKILL_ROOTS,
    REPO_ROOT / "src" / "hermes" / "project-toolkit-delivery" / "skills",
    REPO_ROOT / ".agents" / "skills",
)
# Every tree that ships agent or skill text, plus the templates that render it.
_HANDOFF_ROOTS = (
    REPO_ROOT / "src",
    REPO_ROOT / ".claude" / "skills",
    REPO_ROOT / "templates" / "agents",
    REPO_ROOT / "templates" / "skills",
)
# A handoff starts the skill: a slash command, a Skill call, or the name
# followed by "skill" or "agent". A bare name in prose starts nothing.
_HANDOFF = re.compile(
    r"(?<![\w/.-])/push-pr\b"
    r"|Skill\(\s*skill\s*=\s*[\"']push-pr[\"']"
    r"|(?<![\w/.-])`?push-pr`?\s+(?:skill|agent)\b"
)
# agent-harness-reference/references/probe-evidence.md section 7 records a
# 2026-08-08 probe that ran under the old matcher. The section is marked
# RETIRED, so the span is history, not a handoff. Only the span is exempt.
_NOT_A_HANDOFF = re.compile(r"Run it under the `/push-pr` Python permission matcher\.")


def _handoffs(text: str) -> list[int]:
    """Find each line that starts the retired skill.

    Args:
        text: The text of one shipped file.

    Returns:
        The 1-based number of each line that holds a handoff.
    """
    return [
        number
        for number, line in enumerate(text.splitlines(), start=1)
        if _HANDOFF.search(_NOT_A_HANDOFF.sub("", line))
    ]


@pytest.mark.parametrize("root", _RETIRED_ROOTS, ids=lambda p: str(p.relative_to(REPO_ROOT)))
def test_retired_skill_tree_is_absent(root: Path) -> None:
    verify_retired_skill_tree_absent(root, _RETIRED)


def test_retired_template_page_and_cases_are_absent() -> None:
    verify_retired_skill_sources_absent(_RETIRED)


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("Run /push-pr to open the PR.", [1]),
        ('Invoke Skill(skill="push-pr") next.', [1]),
        ("Hand off to the `push-pr` skill.", [1]),
        ("Route to push-pr agent for publication.", [1]),
        ("Use `ship` in place of `push-pr` to publish a PR.", []),
        ("tests/test_push_pr_interpreter_floor.py", []),
        ("evals/reports/push-pr-retire-routing-2026-12-17.md", []),
        ("2. Run it under the `/push-pr` Python permission matcher.", []),
        ("Run it under the `/push-pr` Python permission matcher. Then run /push-pr.", [1]),
    ],
)
def test_handoff_matcher_separates_a_handoff_from_a_bare_name(
    line: str, expected: list[int]
) -> None:
    found = _handoffs(line)
    _verify(found == expected, f"{line!r} gave {found}, expected {expected}")


def test_no_shipped_file_hands_off_to_push_pr() -> None:
    scanned = 0
    findings: list[str] = []
    for root in _HANDOFF_ROOTS:
        for path in sorted(root.rglob("*")):
            if not path.is_file() or path.suffix not in {".md", ".tmpl", ".yaml", ".yml", ".py"}:
                continue
            try:
                text = read_text(path)
            except UnicodeDecodeError:
                continue
            scanned += 1
            findings += [
                f"{path.relative_to(REPO_ROOT)}:{number} starts retired `push-pr`; use `ship`"
                for number in _handoffs(text)
            ]
    _verify(scanned > 0, "no shipped file was scanned")
    _verify(not findings, "\n".join(findings))


def test_routing_queries_send_publication_to_ship() -> None:
    lines = read_text(REPO_ROOT / "evals" / "skill-description-routing" / "queries.json")
    rows = [
        json.loads(line.strip().rstrip(","))
        for line in lines.splitlines()
        if line.strip().startswith("{")
    ]
    _verify(all(row["skill"] != _RETIRED for row in rows), "a routing query still targets push-pr")
    moved = {row["id"]: row["skill"] for row in rows if row["id"].startswith("ship:push-pr-")}
    _verify(
        moved
        == {
            "ship:push-pr-verbatim": "ship",
            "ship:push-pr-close": "ship",
            "ship:push-pr-paraphrase": "ship",
        },
        f"retargeted push-pr queries changed: {moved}",
    )


def test_hermes_delivery_pack_publishes_with_ship_not_push_pr() -> None:
    config = yaml.safe_load(read_text(REPO_ROOT / "templates" / "platforms" / "hermes.yaml"))
    skills = config["artifacts"]["skills"]
    packs = skills["packs"]
    holders = sorted(name for name, pack in packs.items() if _RETIRED in pack["skills"])
    _verify(not holders, f"Hermes packs still list push-pr: {holders}")
    _verify(
        f"{_RETIRED}/" not in json.dumps(skills) and f'"{_RETIRED}"' not in json.dumps(skills),
        "the Hermes skills table still names push-pr in excluded or excludedFiles",
    )
    _verify(
        "ship" in packs["delivery"]["skills"],
        "the Hermes delivery pack lost ship, so Hermes has no PR publication skill",
    )
