"""The skillopt text for instruction changes agrees with change_record.py."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = REPO_ROOT / "src/claude/skills/skillopt/scripts"
sys.path.insert(0, str(SCRIPTS))
try:
    import change_record
finally:
    sys.path.remove(str(SCRIPTS))

ROOTS = (
    ".claude",
    "src/claude",
    "src/copilot-cli",
    "src/codex",
    "src/cursor",
    "src/muse",
    "src/hermes/project-toolkit-authoring",
)
REFERENCE = "references/instruction-changes.md"
ITEM = re.compile(r'f?"((?:carrier|live-carrier|retired|verification)-[a-z]+|unreadable)\b')


def _skill(root: str) -> Path:
    return REPO_ROOT / root / "skills" / "skillopt"


def _section(text: str, heading: str) -> str:
    body = text.split(f"\n## {heading}\n", 1)[1]
    return body.split("\n## ", 1)[0]


@pytest.mark.parametrize("root", ROOTS)
def test_every_root_ships_the_path_and_its_script(root: str) -> None:
    for name in (
        "scripts/change_record.py",
        "scripts/_change_sweep.py",
        "scripts/_change_text.py",
        REFERENCE,
    ):
        shipped = (_skill(root) / name).read_bytes()
        assert shipped == (_skill("src/claude") / name).read_bytes(), name


@pytest.mark.parametrize("root", ROOTS)
def test_the_skill_names_each_type_the_check_and_the_open_status(root: str) -> None:
    section = _section((_skill(root) / "SKILL.md").read_text("utf-8"), "Instruction changes")
    for change_type in change_record.TYPES:
        assert f"`{change_type}`" in section, change_type
    assert REFERENCE in section
    assert "change_record.py check --repo . --record" in section
    assert "`CHANGED_NOT_PROPAGATED`" in section
    assert "No record, no edit." in " ".join(section.split())


@pytest.mark.parametrize("root", ROOTS)
def test_the_gate_rules_do_not_forbid_the_path(root: str) -> None:
    text = (_skill(root) / "SKILL.md").read_text("utf-8")
    intro = " ".join(text.split("\n> ", 1)[1].split("\n\n", 1)[0].replace("\n> ", " ").split())
    assert intro.startswith("In the Process, a candidate lands only when")
    assert intro.endswith("Instruction changes needs evidence on record instead.")
    preconditions = _section(text, "Preconditions (hard stop if unmet)")
    assert "Instruction changes needs none of these outside the Process." in preconditions
    assert "Instruction changes is exempt outside the Process." in _section(text, "Limits")


def test_an_eval_set_runs_before_and_after_for_every_type() -> None:
    page = _skill("src/claude") / REFERENCE
    text = " ".join(page.read_text(encoding="utf-8").split())
    assert "run that set on the old and the new text for every type" in text
    assert (
        "A `failure-rule` or `gate-threshold` edit to such a target also runs the Process" in text
    )


def test_a_trigger_row_leads_to_the_section() -> None:
    text = (_skill("src/claude") / "SKILL.md").read_text("utf-8")
    triggers = _section(text, "Triggers")
    assert "Follow Instruction changes" in triggers


def test_the_type_table_matches_the_evidence_kinds_in_the_script() -> None:
    table = _section((_skill("src/claude") / REFERENCE).read_text("utf-8"), "Types")
    rows = re.findall(r"^\| `([a-z-]+)` \| ([^:|]+):", table, re.MULTILINE)
    documented = {name: frozenset(re.findall(r"`([a-z]+)`", kinds)) for name, kinds in rows}
    assert documented == change_record.TYPES


def test_the_open_item_table_matches_the_script() -> None:
    table = _section((_skill("src/claude") / REFERENCE).read_text("utf-8"), "Open items")
    rows = [line.split("|")[1] for line in table.splitlines() if line.startswith("| `")]
    documented = set(re.findall(r"`([a-z-]+)`", " ".join(rows)))
    names = ("change_record.py", "_change_sweep.py")
    source = "".join((SCRIPTS / name).read_text("utf-8") for name in names)
    assert documented == set(ITEM.findall(source))


def test_the_example_record_is_valid() -> None:
    section = _section((_skill("src/claude") / REFERENCE).read_text("utf-8"), "Change record")
    example = section.split("```json\n", 1)[1].split("```", 1)[0]
    assert change_record.validate(json.loads(example))["type"] == "ruling-reversal"


def test_the_shipped_copy_runs_from_another_folder(tmp_path: Path) -> None:
    script = _skill(".claude") / "scripts" / "change_record.py"
    done = subprocess.run(
        [sys.executable, str(script), "--help"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert done.returncode == 0
    assert "1 CHANGED_NOT_PROPAGATED" in done.stdout
