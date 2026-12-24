"""Bind the skill-bootstrap SKILL.md contract to the shipped script and files.

The SKILL.md documents triggers, a portable script path, bundled references,
the phase order, and exit codes. These tests read the rendered SKILL.md from
every shipped root, so prose drift goes red. The exit-code behavior itself is
asserted in test_plan.py, test_snapshot.py, and test_verify.py.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _template_contract import assert_template_owned_contract

from scripts.validation.md_anchors import anchors_in

REPO_ROOT = Path(__file__).resolve().parents[3]
SKILL_REL = Path("skills") / "skill-bootstrap"
SHIPPED_ROOTS = (".claude", "src/claude", "src/copilot-cli", "src/codex")
TRIGGERS = (
    "bootstrap skills",
    "capture project workflow knowledge",
    "build this repo's skill library",
    "project skill library",
)
BUNDLED = (
    "scripts/__init__.py",
    "scripts/bootstrap_boundary.py",
    "scripts/bootstrap_replay.py",
    "scripts/replay_mine.py",
    "scripts/replay_split.py",
    "scripts/replay_snapshot.py",
    "scripts/replay_score.py",
    "scripts/replay_aggregate.py",
    "references/replay-eval.md",
    "references/discovery.md",
    "references/hosted-platforms.md",
    "references/authoring-and-gates.md",
    "references/review-and-report.md",
    "references/scripts.md",
)
SCRIPT_DIR = "skills/skill-bootstrap/scripts"
_BUILD_SCRIPTS = str(REPO_ROOT / "build" / "scripts")
sys.path.insert(0, _BUILD_SCRIPTS)
try:
    import plugin_run_launcher
finally:
    sys.path.remove(_BUILD_SCRIPTS)

find_locators = plugin_run_launcher.find_locators

LINK_RE = re.compile(r"\]\((references/[^)#\s]+)(?:#[^)]*)?\)")


def _skill_dir(root: str) -> Path:
    return REPO_ROOT / root / SKILL_REL


def _skill_md(root: str = ".claude") -> str:
    return (_skill_dir(root) / "SKILL.md").read_text(encoding="utf-8")


def test_skill_md_is_template_owned() -> None:
    assert_template_owned_contract("skill-bootstrap")


@pytest.mark.parametrize("root", SHIPPED_ROOTS)
def test_root_ships_the_skill_md_and_bundled_files(root: str) -> None:
    # The skill is shipped, not repo-local, so every root carries all of it.
    # A missing bundled file means the build mirror is stale.
    skill_dir = _skill_dir(root)
    text = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
    assert text.startswith("---\nname: skill-bootstrap\n")
    for rel in BUNDLED:
        assert (skill_dir / rel).is_file(), f"{root}: {rel}"


@pytest.mark.parametrize("root", SHIPPED_ROOTS)
def test_triggers_are_present(root: str) -> None:
    text = _skill_md(root)
    for trigger in TRIGGERS:
        assert trigger in text, f"{root}: {trigger}"


@pytest.mark.parametrize("root", SHIPPED_ROOTS)
def test_reference_links_resolve(root: str) -> None:
    links = LINK_RE.findall(_skill_md(root))
    assert links, "SKILL.md links no references"
    for link in links:
        assert (_skill_dir(root) / link).is_file(), f"{root}: {link}"


ANCHOR_LINK_RE = re.compile(r"\]\((references/[^)#\s]+)#([^)\s]+)\)")
GATES_REFERENCE = "references/review-and-report.md"


@pytest.mark.parametrize("root", SHIPPED_ROOTS)
def test_reference_link_anchors_resolve(root: str) -> None:
    links = ANCHOR_LINK_RE.findall(_skill_md(root))
    assert links, "SKILL.md links no reference section"
    for link, anchor in links:
        anchors = anchors_in((_skill_dir(root) / link).read_text(encoding="utf-8"))
        assert anchor in anchors, f"{root}: {link}#{anchor}"


SECTION_ANCHORS = (
    ("## Process", "process-flow"),
    ("### Phase 2:", "anti-patterns"),
    ("### Phase 6:", "verification-checklist"),
    ("### Phase 6:", "bootstrap-report"),
    ("## Limits", "skill-limits"),
    ("## Anti-Patterns", "anti-patterns"),
    ("## Extension Points", "extension-points"),
    ("## Verification", "verification-checklist"),
)


def _section(text: str, heading: str) -> str:
    """Return the text under ``heading`` up to the next heading of the same or a higher level."""
    depth = len(heading.split(" ", 1)[0])
    body = text.split(f"\n{heading}", 1)[1]
    return re.split(rf"\n#{{1,{depth}}} ", body, maxsplit=1)[0]


@pytest.mark.parametrize("root", SHIPPED_ROOTS)
def test_skill_md_points_at_each_gates_section(root: str) -> None:
    text = _skill_md(root)
    for heading, anchor in SECTION_ANCHORS:
        assert f"({GATES_REFERENCE}#{anchor})" in _section(text, heading), f"{root}: {heading}"
    assert "Limits row" in _section(text, "### Phase 2:")


@pytest.mark.parametrize("root", SHIPPED_ROOTS)
def test_delivery_requires_the_verification_checklist(root: str) -> None:
    delivery = _section(_skill_md(root), "### Phase 6:")
    link = f"({GATES_REFERENCE}#verification-checklist)"
    assert delivery.index(link) < delivery.index("Deliver the report")
    assert "Route each failed item as that section says" in delivery
    assert "Never deliver a run with a failed item as accepted" in delivery
    assert "`NOT RUN`" in delivery
    reference = (_skill_dir(root) / GATES_REFERENCE).read_text(encoding="utf-8")
    checklist = _section(reference, "## Verification checklist")
    assert checklist.count("- [ ]") >= 11
    assert "fix the draft" in checklist
    assert "rerun every later phase through Phase 6" in checklist
    assert "deliver the run as not accepted" in checklist
    assert "Rerun nothing" in checklist
    assert "report's Limits row" in checklist
    assert "Keep the Phase 1 boundary snapshot" in checklist
    assert "`not accepted` in the Limits row" in delivery
    assert "never takes this route" in checklist


def locator_calls(text: str) -> set[tuple[str, str]]:
    """Return ``(script name, first argument)`` for every ADR-121 locator in ``text``."""
    calls: set[tuple[str, str]] = set()
    for line in text.splitlines():
        for match in find_locators(line):
            assert match.script_rel is not None, match.problem
            calls.add((match.script_rel.rsplit("/", 1)[1], match.args.split(" ", 1)[0]))
            assert match.script_rel.startswith(SCRIPT_DIR + "/"), match.script_rel
    return calls


@pytest.mark.parametrize("root", SHIPPED_ROOTS)
def test_script_path_is_portable(root: str) -> None:
    """Every documented command is the ADR-121 locator, never the legacy nested form."""
    text = _skill_md(root)
    assert "COPILOT_PLUGIN_ROOT:-" not in text
    calls = locator_calls(text)
    for subcommand in ("snapshot", "plan", "verify"):
        assert ("bootstrap_boundary.py", subcommand) in calls


def test_context_optimizer_stage_precedes_skillopt_in_process() -> None:
    text = _skill_md()
    process = text[text.index("## Process") :]
    heading = re.search(r"^### Phase 5: .*$", process, re.MULTILINE)
    assert heading is not None
    title = heading.group(0)
    assert "context-optimizer" in title
    assert "skillopt" in title
    assert title.index("context-optimizer") < title.index("skillopt")


def test_skill_md_documents_exit_codes_in_a_table_with_one_row_per_script() -> None:
    skill_md = _skill_md()
    assert "Exit code 0 means success and exit code 1 means findings" in skill_md
    assert "references/scripts.md" in skill_md
    # The per-script table lives in the reference SKILL.md points to.
    text = (_skill_dir(".claude") / "references" / "scripts.md").read_text(encoding="utf-8")
    header = "| Script | Exit 2: configuration | Exit 3: external |"
    assert header in text
    rows = text.split(header, 1)[1].split("\n\n", 1)[0].splitlines()[2:]
    named = {row.split("|")[1].strip().strip("`") for row in rows}
    assert named == {
        "bootstrap_mine.py",
        "bootstrap_sweep.py",
        "replies_audit.py",
        "bootstrap_forms.py",
        "bootstrap_eval.py",
        "bootstrap_replay.py",
        "bootstrap_drift.py",
        "bootstrap_boundary.py",
        "bootstrap_adr.py",
    }


def test_documented_plan_help_runs_from_unrelated_directory(tmp_path: Path) -> None:
    script = _skill_dir(".claude") / "scripts" / "bootstrap_boundary.py"

    result = subprocess.run(
        [sys.executable, str(script), "plan", "--help"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )

    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("root", SHIPPED_ROOTS[1:])
def test_shipped_script_is_byte_identical_to_dogfood_copy(root: str) -> None:
    for rel in BUNDLED:
        source = (_skill_dir(".claude") / rel).read_bytes()
        assert (_skill_dir(root) / rel).read_bytes() == source, f"{root}: {rel}"
