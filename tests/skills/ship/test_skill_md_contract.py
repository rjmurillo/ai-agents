"""ADR-108 template-owned contract for the ship pilot skill; see _template_contract.py."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal
from tests.skills.ship.ship_helpers import ADO, invoke, values

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _template_contract import assert_template_owned_contract


def test_skill_md_matches_its_template() -> None:
    assert_template_owned_contract("ship")


ROOT = Path(__file__).resolve().parents[3]
HARNESS_ROOTS = ("claude", "codex", "copilot-cli", "cursor", "muse")
DRIVER_SCRIPTS = ("ship_detect.py", "ship_preflight.py", "ship_pr.py")
TEMPLATE = ROOT / "templates" / "skills" / "ship.SKILL.md.tmpl"
STOP_ROW = re.compile(r"^\| (.+) \| \[([^]]+)\]\(references/stops.md#([^)]*)\) \|$", re.MULTILINE)


@pytest.mark.parametrize("harness", HARNESS_ROOTS)
def test_every_declared_stop_reason_routes_to_its_reference(scripts, harness):
    directory = ROOT / "src" / harness / "skills" / "ship"
    skill = (directory / "SKILL.md").read_text(encoding="utf-8")
    reference = (directory / "references" / "stops.md").read_text(encoding="utf-8")
    reasons = set(scripts[3].REASONS)
    mapped = []
    for tokens, _, anchor in STOP_ROW.findall(skill):
        names = re.findall(r"`([a-z-]+)`", tokens)
        mapped.extend(names)
        heading = "## " + anchor.replace("-", " ").capitalize() + "\n"
        verify(heading in reference, heading)
        text = reference.split(heading, 1)[1].split("\n## ", 1)[0]
        for name in names:
            verify(f"`{name}`" in text, f"{name} missing from {anchor}")
    verify_equal(sorted(mapped), sorted(reasons))
    verify(not (directory / "references" / "ado-policy-wait.md").exists())
    for script in DRIVER_SCRIPTS:
        verify((directory / "scripts" / script).is_file(), f"missing shipped driver {script}")


def test_description_loads_for_ship_without_review_routing_words():
    for path in (
        TEMPLATE,
        *(ROOT / "src" / host / "skills" / "ship" / "SKILL.md" for host in HARNESS_ROOTS),
    ):
        text = path.read_text(encoding="utf-8")
        match = re.search(r'^description: "(.*)"$', text, re.MULTILINE)
        verify(match is not None, f"no description in {path}")
        description = match.group(1)
        verify(len(description) <= 105, f"{path}: {len(description)} chars")
        verify("ship it" in description and "/ship" in description, description)
        for word in ("verdict", "review-axis"):
            verify(word not in description.lower(), f"{path}: {word}")


def test_tool_grants_name_only_the_three_driver_scripts():
    expected = {
        f"Bash(python3:-I */lib/ptk_run.py skills/ship/scripts/{script}*)"
        for script in DRIVER_SCRIPTS
    }
    for path in (
        TEMPLATE,
        *(ROOT / "src" / host / "skills" / "ship" / "SKILL.md" for host in HARNESS_ROOTS[:3]),
    ):
        text = path.read_text(encoding="utf-8")
        grant_line = next(line for line in text.splitlines() if line.startswith("allowed-tools:"))
        grants = set(grant_line.split(": ", 1)[1].split(", "))
        verify_equal(
            grants,
            expected
            | {
                "Task",
                "Skill",
                "Read",
                "Glob",
                "Grep",
                "Bash(git diff:*)",
                "Bash(git log:*)",
                "Edit(.project-toolkit/scratch/pr-body-*.md)",
            },
        )
        verify("shape: driver" in text)


def test_draft_and_base_validator_rulings():
    text = TEMPLATE.read_text(encoding="utf-8")
    verify("only for a new draft PR or an open PR the host confirms is a draft" in text)
    verify("unknown draft state still requires the marker" in text)
    verify("trusted base branch validator" in text)
    verify("--paths-checked-by-hand" in text)
    verify("--require-axis <axis>" in text)
    verify("{{> always-on-preamble}}" in text)
    verify("{{> boil-the-lake}}" in text)


def test_ado_first_pr_defers_without_a_policy_or_branch_build_query(
    make_repo, fakes, scripts, capsys
):
    make_repo(ADO)
    fakes.no_pr_ado()
    code, lines = invoke(scripts[2], ["--check", "pipeline"], capsys)
    verify_equal(code, 0)
    verify_equal(values(lines, "CHECK"), ["pipeline=DEFERRED no open PR yet"])
    verify_equal(lines[-1], "NEXT: publish-then-discharge")
    verify(
        not any(
            call[1:3] == ["pipelines", "build"] or call[1:4] == ["repos", "pr", "policy"]
            for call in fakes.calls("az")
        )
    )
