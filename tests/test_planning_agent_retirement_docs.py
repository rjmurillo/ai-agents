"""Live docs must not route to the four retired planning and documentation agents.

milestone-planner, task-decomposer, explainer, and issue-feature-review left the
toolkit on 2026-12-01 (Refs D4). These cases cover the review threads on PR 7965:
the agent system guide, the VS Code workflow table, the IDE upgrade step, and the
file the ``plan`` skill writes.
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path

import pytest

from evals.workflow_value.forge.runner import CommandResult, run_command

REPO_ROOT = Path(__file__).resolve().parent.parent
RETIRED = (
    "milestone-planner",
    "task-decomposer",
    "explainer",
    "issue-feature-review",
    "negotiation",
)
RETIRED_PATTERN = re.compile(r"\b(" + "|".join(re.escape(name) for name in RETIRED) + r")\b")
GUIDE = REPO_ROOT / "docs" / "training" / "install-on-every-host.md"
IDE_HEADING = "### Install on VS Code and Visual Studio"
VS_CODE_TREE = REPO_ROOT / "src" / "vs-code-agents"
SKILLS_TREE = REPO_ROOT / "src" / "claude" / "skills"
MIN_TABLE_CELLS = 2
MIN_WORKFLOW_STEPS = 6
RETIRE_BLOCKS = 1


@pytest.mark.parametrize(
    "relative",
    [".agents/AGENT-SYSTEM.md", ".agents/AGENT-INSTRUCTIONS.md"],
)
def test_agent_guides_name_no_retired_agent(relative: str) -> None:
    text = (REPO_ROOT / relative).read_text(encoding="utf-8")

    hits = [
        f"{relative}:{number}: {line.strip()[:80]}"
        for number, line in enumerate(text.splitlines(), 1)
        if RETIRED_PATTERN.search(line)
    ]

    if hits:
        pytest.fail("retired agents named in a live guide:\n" + "\n".join(hits))


def _workflow_path_steps() -> list[tuple[str, str]]:
    text = (VS_CODE_TREE / "copilot-instructions.md").read_text(encoding="utf-8")
    section = text.split("### Workflow Paths", 1)[1].split("\n### ", 1)[0]
    steps: list[tuple[str, str]] = []
    for line in section.splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        is_row = line.startswith("|") and len(cells) >= MIN_TABLE_CELLS
        if is_row and not set(cells[0]) <= {"-", " "} and cells[0] != "Path":
            steps.extend((cells[0], step.strip()) for step in cells[1].split("→"))
    return steps


def test_vs_code_workflow_paths_route_only_to_shipped_agents() -> None:
    """A VS Code install ships agents and no skills, so every step must be an agent file."""
    shipped = {path.name.removesuffix(".agent.md") for path in VS_CODE_TREE.glob("*.agent.md")}
    steps = _workflow_path_steps()
    if len(steps) < MIN_WORKFLOW_STEPS:
        pytest.fail(f"the workflow table parse found only {len(steps)} steps")

    missing = [f"{path}: {step}" for path, step in steps if step not in shipped]

    if missing:
        pytest.fail("steps with no agent file in src/vs-code-agents: " + "; ".join(missing))


def test_vs_code_instructions_address_every_skill_step_the_agent_files_name() -> None:
    """The tree ships no skills, so the instructions must tell agents to skip each skill step."""
    instructions = (VS_CODE_TREE / "copilot-instructions.md").read_text(encoding="utf-8")
    skills = sorted(path.name for path in SKILLS_TREE.iterdir() if path.is_dir())
    skill_step = re.compile(
        r"(?<![\w./-])/(?:" + "|".join(re.escape(name) for name in skills) + r")(?![\w/.-])"
    )
    named = {
        match.group(0)
        for path in VS_CODE_TREE.glob("*.agent.md")
        for match in skill_step.finditer(path.read_text(encoding="utf-8"))
    }
    addressed = {match.group(0) for match in skill_step.finditer(instructions)}
    if not named:
        pytest.fail("no agent file names a skill step; the check has nothing to cover")

    unaddressed = sorted(named - addressed)

    if unaddressed:
        pytest.fail(f"agent files name {unaddressed} but the instructions never address them")
    if "no skills" not in instructions or "Skip each of those steps" not in instructions:
        pytest.fail("the instructions do not tell agents to skip the skill steps")


def _ide_retire_block() -> str:
    text = GUIDE.read_text(encoding="utf-8")
    section = text.split(IDE_HEADING, 1)[1].split("\n### ", 1)[0]
    blocks = [
        "\n".join(line.removeprefix("   ") for line in block.splitlines())
        for block in re.findall(r"```bash\n(.*?)```", section, flags=re.DOTALL)
    ]
    retire = [block for block in blocks if "retired agent" in block]
    if len(retire) != RETIRE_BLOCKS:
        pytest.fail(f"expected one retire block in the IDE section, found {len(retire)}")
    return retire[0]


def _ide_retire_names() -> list[str]:
    match = re.search(r"for name in ([^;\n]+); do", _ide_retire_block())
    if match is None:
        pytest.fail("the retire block has no name list")
    return match.group(1).split()


def _run_retire_block(cwd: Path) -> CommandResult:
    return run_command(["bash", "-euo", "pipefail", "-c", _ide_retire_block()], cwd=cwd)


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash is required")
def test_ide_upgrade_moves_retired_agents_aside_and_keeps_other_agents(tmp_path: Path) -> None:
    agents = tmp_path / ".github" / "agents"
    agents.mkdir(parents=True)
    names = _ide_retire_names()
    for name in names:
        (agents / f"{name}.agent.md").write_text(f"local {name}", encoding="utf-8")
    custom = agents / "my-own-agent.agent.md"
    custom.write_text("mine", encoding="utf-8")
    kept = agents / "analyst.agent.md"
    kept.write_text("shipped", encoding="utf-8")

    result = _run_retire_block(tmp_path)

    if result.returncode != 0:
        pytest.fail(result.stderr)
    (backup,) = (tmp_path / ".github").glob("agent-backup-*")
    for name in names:
        if (agents / f"{name}.agent.md").exists():
            pytest.fail(f"{name} is still in the folder the IDE reads")
        if (backup / f"{name}.agent.md").read_text(encoding="utf-8") != f"local {name}":
            pytest.fail(f"{name} was not kept in the backup folder")
        if f"moved retired agent {name} to" not in result.stdout:
            pytest.fail(f"the block did not report the move of {name}")
    untouched = {custom: "mine", kept: "shipped"}
    for path, body in untouched.items():
        if not path.is_file() or path.read_text(encoding="utf-8") != body:
            pytest.fail(f"{path.name} is not retired and must stay in place")


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash is required")
def test_ide_upgrade_block_changes_nothing_on_a_fresh_install(tmp_path: Path) -> None:
    (tmp_path / ".github" / "agents").mkdir(parents=True)

    result = _run_retire_block(tmp_path)

    if result.returncode != 0:
        pytest.fail(result.stderr)
    if list((tmp_path / ".github").glob("agent-backup-*")):
        pytest.fail("a fresh install must not create a backup folder")


def test_ide_retire_list_contains_the_four_agents_and_the_tree_ships_none() -> None:
    names = _ide_retire_names()
    shipped = {path.name.removesuffix(".agent.md") for path in VS_CODE_TREE.glob("*.agent.md")}

    if not set(RETIRED) <= set(names):
        pytest.fail(f"the IDE retire list misses {sorted(set(RETIRED) - set(names))}")
    if shipped & set(names):
        pytest.fail(f"the VS Code tree ships a retired agent: {sorted(shipped & set(names))}")


def _plan_folder() -> str:
    """Return the folder the plan skill saves to, read from its execution-plans reference.

    Returns:
        The folder path that the reference copies TEMPLATE.md into.
    """
    reference = (
        REPO_ROOT / "src" / "claude" / "skills" / "plan" / "references" / "execution-plans.md"
    )
    template = reference.read_text(encoding="utf-8")
    saved = re.search(r"Copy TEMPLATE\.md to `([^`{]+)\{slug\}\.md`", template)
    if saved is None:
        pytest.fail("the plan skill's execution-plans reference no longer names the folder")
    return saved.group(1)


def test_ideation_workflow_puts_the_plan_skill_output_where_plan_saves_it() -> None:
    """The plan skill persists through its execution-plans reference, which names the folder."""
    folder = _plan_folder()

    doc = (REPO_ROOT / "docs" / "ideation-workflow.md").read_text(encoding="utf-8")
    row = next(line for line in doc.splitlines() if line.startswith("| `plan` skill |"))

    if folder not in row:
        pytest.fail(f"the plan skill row does not name {folder}: {row}")
    if "planning/tasks-" in doc:
        pytest.fail("a work breakdown path under planning/tasks- is left in the doc")


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash is required")
def test_ide_upgrade_moves_a_dangling_symlink_without_touching_its_target(tmp_path: Path) -> None:
    agents = tmp_path / ".github" / "agents"
    agents.mkdir(parents=True)
    name = _ide_retire_names()[0]
    link = agents / f"{name}.agent.md"
    link.symlink_to(tmp_path / "missing-target.md")

    result = _run_retire_block(tmp_path)

    if result.returncode != 0:
        pytest.fail(result.stderr)
    (backup,) = (tmp_path / ".github").glob("agent-backup-*")
    if link.is_symlink():
        pytest.fail("the dangling symlink is still in the folder the IDE reads")
    if not (backup / f"{name}.agent.md").is_symlink():
        pytest.fail("the dangling symlink was not kept in the backup folder")


def test_agent_system_artifact_table_puts_plan_output_where_plan_saves_it() -> None:
    folder = _plan_folder()

    guide = (REPO_ROOT / ".agents" / "AGENT-SYSTEM.md").read_text(encoding="utf-8")
    rows = [
        line
        for line in guide.splitlines()
        if line.startswith("| `.project-toolkit/") and "`/plan` skill" in line
    ]

    if not rows:
        pytest.fail("the artifact table has no row owned by the plan skill")
    wrong = [row for row in rows if folder not in row]
    if wrong:
        pytest.fail(f"a plan skill row names a folder other than {folder}: {wrong}")
