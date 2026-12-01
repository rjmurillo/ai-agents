"""Agent receipts: `receipt-write --agent-file` and the two hashes.

ADR-057 Amendment 2026-12-01 item 3.
"""

from __future__ import annotations

import hashlib
import importlib
import json
import os
import sys
from typing import TYPE_CHECKING

import pytest

from tests.validation.skill_rewrite_helpers import git, write

if TYPE_CHECKING:
    from pathlib import Path

# The helpers put the skillopt scripts on sys.path when they import the gate modules.
rc = importlib.import_module("_skillopt_evidence_receipt")
agent_surface = importlib.import_module("_skillopt_agent_surface")
skillopt = importlib.import_module("skillopt")
SkillOptError = skillopt.SkillOptError

AGENT = "qa"
RECEIPT_SCHEMA = 2
EXIT_REFUSED = 2
FILES = {
    ".claude-plugin/plugin.json": "{}",
    f"agents/{AGENT}.md": "qa agent\n",
    "agents/critic.md": "critic agent\n",
    "skills/demo/SKILL.md": "demo skill\n",
}


@pytest.fixture
def plugin(tmp_path: Path) -> Path:
    """Build a real git repository whose `src/claude` holds two agents, a skill, and a manifest.

    Returns:
        The `src/claude` directory.
    """
    root = tmp_path / "repo"
    for rel, text in FILES.items():
        write(root, f"src/claude/{rel}", text)
    git(tmp_path, "init", "-q", str(root))
    git(root, "add", "-A")
    return root / "src/claude"


def _agent_file(plugin: Path, name: str = AGENT) -> Path:
    return plugin / "agents" / f"{name}.md"


def _tree(plugin: Path, name: str = AGENT) -> str:
    return agent_surface.agent_tree_sha256(plugin, _agent_file(plugin, name))


def test_the_surface_is_one_row_relative_to_the_agents_directory(plugin: Path) -> None:
    digest = hashlib.sha256(b"qa agent\n").hexdigest()
    expected = rc.canonical_sha256([["qa.md", digest]])
    if agent_surface.agent_prompt_surface_sha256(_agent_file(plugin)) != expected:
        pytest.fail("surface hash is not the single row [['qa.md', sha256]]")


def test_an_edit_to_the_agent_file_moves_the_surface_and_leaves_the_tree(plugin: Path) -> None:
    agent = _agent_file(plugin)
    surface, tree = agent_surface.agent_prompt_surface_sha256(agent), _tree(plugin)
    agent.write_text("qa agent, edited\n", encoding="utf-8")
    if agent_surface.agent_prompt_surface_sha256(agent) == surface:
        pytest.fail("an agent edit did not change prompt_surface_sha256")
    if _tree(plugin) != tree:
        pytest.fail("an agent edit changed skill_tree_sha256")


def test_an_edit_to_a_sibling_agent_changes_the_tree_and_not_the_surface(plugin: Path) -> None:
    surface, tree = agent_surface.agent_prompt_surface_sha256(_agent_file(plugin)), _tree(plugin)
    _agent_file(plugin, "critic").write_text("critic, edited\n", encoding="utf-8")
    if _tree(plugin) == tree:
        pytest.fail("a sibling agent edit left skill_tree_sha256 unchanged")
    if agent_surface.agent_prompt_surface_sha256(_agent_file(plugin)) != surface:
        pytest.fail("a sibling agent edit changed prompt_surface_sha256")


def test_an_edit_to_a_skill_changes_the_tree(plugin: Path) -> None:
    tree = _tree(plugin)
    (plugin / "skills/demo/SKILL.md").write_text("demo, edited\n", encoding="utf-8")
    if _tree(plugin) == tree:
        pytest.fail("a skill edit left skill_tree_sha256 unchanged")


def test_an_untracked_file_is_outside_the_tree(plugin: Path) -> None:
    tree = _tree(plugin)
    (plugin / "skills/demo/scratch.md").write_text("untracked\n", encoding="utf-8")
    if _tree(plugin) != tree:
        pytest.fail("an untracked file changed skill_tree_sha256")


def test_the_tree_is_the_digest_of_every_tracked_file_but_the_agent(plugin: Path) -> None:
    rows = [
        [rel, hashlib.sha256(text.encode("utf-8")).hexdigest()]
        for rel, text in FILES.items()
        if rel != f"agents/{AGENT}.md"
    ]
    if _tree(plugin) != rc.canonical_sha256(sorted(rows)):
        pytest.fail("the tree hash is not the digest of every tracked file but the agent")


def test_the_path_for_the_named_agent_returns_the_plugin_directory(plugin: Path) -> None:
    if agent_surface.agent_plugin_dir(AGENT, _agent_file(plugin)) != plugin:
        pytest.fail("the plugin directory is not src/claude")


@pytest.mark.parametrize(
    "relative",
    [
        "agents/critic.md",
        "skills/demo/SKILL.md",
        "agents/qa.txt",
        "../../.claude/agents/qa.md",
        "agents/missing.md",
    ],
)
def test_any_other_path_is_refused(plugin: Path, relative: str) -> None:
    with pytest.raises(SkillOptError):
        agent_surface.agent_plugin_dir(
            "missing" if "missing" in relative else AGENT, plugin / relative
        )


@pytest.mark.parametrize("name", ["", "../qa", "a/b"])
def test_a_name_that_is_not_a_plain_file_name_is_refused(plugin: Path, name: str) -> None:
    with pytest.raises(SkillOptError, match="plain file name"):
        agent_surface.agent_plugin_dir(name, _agent_file(plugin))


def test_a_path_that_is_not_under_src_claude_agents_is_refused(tmp_path: Path) -> None:
    stray = tmp_path / "agents" / "qa.md"
    stray.parent.mkdir()
    stray.write_text("x", encoding="utf-8")
    with pytest.raises(SkillOptError, match=r"src/claude/agents/qa\.md"):
        agent_surface.agent_plugin_dir(AGENT, stray)


@pytest.mark.skipif(sys.platform == "win32", reason="a symlink needs Developer Mode on Windows")
def test_a_symlink_at_the_right_path_is_refused(plugin: Path, tmp_path: Path) -> None:
    elsewhere = tmp_path / "elsewhere.md"
    elsewhere.write_text("other text\n", encoding="utf-8")
    link = _agent_file(plugin, "linked")
    link.symlink_to(elsewhere)
    with pytest.raises(SkillOptError, match="regular file"):
        agent_surface.agent_plugin_dir("linked", link)


@pytest.mark.skipif(sys.platform == "win32", reason="a symlink needs Developer Mode on Windows")
def test_a_dotclaude_link_to_the_agent_is_refused(plugin: Path) -> None:
    link = plugin.parents[1] / ".claude/agents/qa.md"
    link.parent.mkdir(parents=True)
    link.symlink_to(os.path.relpath(_agent_file(plugin), link.parent))
    with pytest.raises(SkillOptError):
        agent_surface.agent_plugin_dir(AGENT, link)


def _aggregate(tmp_path: Path) -> str:
    path = tmp_path / "agg.json"
    path.write_text(
        json.dumps({"claudeVersion": "2.1.332", "cases": [], "suite": {}}), encoding="utf-8"
    )
    return str(path)


def _write_args(tmp_path: Path, *surface: str, skill: str = AGENT) -> list[str]:
    gate, trust = tmp_path / "gate.json", tmp_path / "trust.json"
    gate.write_text("{}", encoding="utf-8")
    trust.write_text("{}", encoding="utf-8")
    return [
        "receipt-write", "--skill", skill, *surface, "--aggregate", _aggregate(tmp_path),
        "--gate", str(gate), "--trust", str(trust), "--cases-sha256", "c" * 64,
        "--split-fingerprint", "d" * 64, "--base-commit", "abc", "--judge-model", "haiku",
        "--cost-usd", "1.0", "--pass-kind", "baseline", "--out", str(tmp_path / "receipt.json"),
    ]  # fmt: skip


def test_the_receipt_holds_the_agent_name_and_both_hashes(plugin: Path, tmp_path: Path) -> None:
    agent = _agent_file(plugin)
    code = skillopt.main(_write_args(tmp_path, "--agent-file", str(agent)))
    receipt = json.loads((tmp_path / "receipt.json").read_text(encoding="utf-8"))
    if code != 0 or receipt["skill"] != AGENT or receipt["schema"] != RECEIPT_SCHEMA:
        pytest.fail(f"exit {code}, receipt {receipt}")
    if receipt["prompt_surface_sha256"] != agent_surface.agent_prompt_surface_sha256(agent):
        pytest.fail("receipt surface hash differs from the agent surface hash")
    if receipt["skill_tree_sha256"] != _tree(plugin):
        pytest.fail("receipt tree hash differs from the agent tree hash")


def test_the_receipt_keeps_the_skill_field_set(plugin: Path, tmp_path: Path) -> None:
    skillopt.main(_write_args(tmp_path, "--agent-file", str(_agent_file(plugin))))
    receipt = json.loads((tmp_path / "receipt.json").read_text(encoding="utf-8"))
    if tuple(sorted(receipt)) != tuple(sorted(rc.REQUIRED_FIELDS)):
        pytest.fail(f"receipt fields {sorted(receipt)}")


def test_an_agent_file_for_another_agent_is_refused_with_exit_2(
    plugin: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    args = _write_args(tmp_path, "--agent-file", str(_agent_file(plugin, "critic")))
    code = skillopt.main(args)
    if code != EXIT_REFUSED or "must be src/claude/agents/qa.md" not in capsys.readouterr().err:
        pytest.fail(f"exit {code}, expected 2 and the path refusal")
    if (tmp_path / "receipt.json").exists():
        pytest.fail("a refused write left a receipt")


def test_naming_both_a_skill_dir_and_an_agent_file_is_refused(plugin: Path, tmp_path: Path) -> None:
    surface = ("--skill-dir", str(plugin / "skills/demo"), "--agent-file")
    if skillopt.main(_write_args(tmp_path, *surface, str(_agent_file(plugin)))) != EXIT_REFUSED:
        pytest.fail("both --skill-dir and --agent-file were accepted")


def test_naming_neither_is_refused(tmp_path: Path) -> None:
    if skillopt.main(_write_args(tmp_path)) != EXIT_REFUSED:
        pytest.fail("a receipt was written with no surface to hash")


def test_a_skill_dir_receipt_still_writes(plugin: Path, tmp_path: Path) -> None:
    args = _write_args(tmp_path, "--skill-dir", str(plugin / "skills/demo"), skill="demo")
    if skillopt.main(args) != 0:
        pytest.fail("the skill-dir path regressed")
