"""Agent receipts: `receipt-write --agent-file` and the two hashes (ADR-057 Amendment 2026-12-01 item 3)."""

# ruff: noqa: E501
from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path

import _skillopt_evidence_receipt as rc
import pytest
import skillopt
from _skillopt_patching import SkillOptError

AGENT = "qa"


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, timeout=60)


@pytest.fixture
def plugin(tmp_path: Path) -> Path:
    """A real git repository whose `src/claude` holds two agents, a skill, and a manifest."""
    root = tmp_path / "repo"
    files = {
        "src/claude/.claude-plugin/plugin.json": "{}",
        f"src/claude/agents/{AGENT}.md": "qa agent\n",
        "src/claude/agents/critic.md": "critic agent\n",
        "src/claude/skills/demo/SKILL.md": "demo skill\n",
    }
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    _git(tmp_path, "init", "-q", str(root))
    _git(root, "add", "-A")
    return root / "src/claude"


def _agent_file(plugin: Path, name: str = AGENT) -> Path:
    return plugin / "agents" / f"{name}.md"


def _tree(plugin: Path, name: str = AGENT) -> str:
    return rc.agent_tree_sha256(plugin, _agent_file(plugin, name))


class TestAgentHashes:
    def test_the_surface_is_one_row_relative_to_the_agents_directory(self, plugin: Path) -> None:
        digest = hashlib.sha256(b"qa agent\n").hexdigest()
        expected = rc.canonical_sha256([["qa.md", digest]])
        if rc.agent_prompt_surface_sha256(_agent_file(plugin)) != expected:
            pytest.fail("surface hash is not the single row [['qa.md', sha256]]")

    def test_an_edit_to_the_agent_file_moves_the_surface_and_leaves_the_tree(
        self, plugin: Path
    ) -> None:
        agent = _agent_file(plugin)
        surface, tree = rc.agent_prompt_surface_sha256(agent), _tree(plugin)
        agent.write_text("qa agent, edited\n", encoding="utf-8")
        if rc.agent_prompt_surface_sha256(agent) == surface:
            pytest.fail("an agent edit did not change prompt_surface_sha256")
        if _tree(plugin) != tree:
            pytest.fail("an agent edit changed skill_tree_sha256")

    def test_an_edit_to_a_sibling_agent_changes_the_tree_and_not_the_surface(
        self, plugin: Path
    ) -> None:
        surface, tree = rc.agent_prompt_surface_sha256(_agent_file(plugin)), _tree(plugin)
        _agent_file(plugin, "critic").write_text("critic, edited\n", encoding="utf-8")
        if _tree(plugin) == tree:
            pytest.fail("a sibling agent edit left skill_tree_sha256 unchanged")
        if rc.agent_prompt_surface_sha256(_agent_file(plugin)) != surface:
            pytest.fail("a sibling agent edit changed prompt_surface_sha256")

    def test_an_edit_to_a_skill_changes_the_tree(self, plugin: Path) -> None:
        tree = _tree(plugin)
        (plugin / "skills/demo/SKILL.md").write_text("demo, edited\n", encoding="utf-8")
        if _tree(plugin) == tree:
            pytest.fail("a skill edit left skill_tree_sha256 unchanged")

    def test_an_untracked_file_is_outside_the_tree(self, plugin: Path) -> None:
        tree = _tree(plugin)
        (plugin / "skills/demo/scratch.md").write_text("untracked\n", encoding="utf-8")
        if _tree(plugin) != tree:
            pytest.fail("an untracked file changed skill_tree_sha256")

    def test_the_tree_never_lists_the_agent_file(self, plugin: Path) -> None:
        listed = rc._files(plugin)
        if _agent_file(plugin) not in listed:
            pytest.fail("fixture error: the agent file is not tracked")
        without = [p for p in listed if p != _agent_file(plugin)]
        if _tree(plugin) != rc._digest(plugin, without):
            pytest.fail("the tree hash is not the digest of every tracked file but the agent")


class TestAgentFileCheck:
    def test_the_path_for_the_named_agent_returns_the_plugin_directory(self, plugin: Path) -> None:
        if rc.agent_plugin_dir(AGENT, _agent_file(plugin)) != plugin:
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
    def test_any_other_path_is_refused(self, plugin: Path, relative: str) -> None:
        with pytest.raises(SkillOptError):
            rc.agent_plugin_dir("missing" if "missing" in relative else AGENT, plugin / relative)

    @pytest.mark.parametrize("name", ["", "../qa", "a/b"])
    def test_a_name_that_is_not_a_plain_file_name_is_refused(self, plugin: Path, name: str) -> None:
        with pytest.raises(SkillOptError, match="plain file name"):
            rc.agent_plugin_dir(name, _agent_file(plugin))

    def test_a_path_that_is_not_under_src_claude_agents_is_refused(self, tmp_path: Path) -> None:
        stray = tmp_path / "agents" / "qa.md"
        stray.parent.mkdir()
        stray.write_text("x", encoding="utf-8")
        with pytest.raises(SkillOptError, match=r"src/claude/agents/qa\.md"):
            rc.agent_plugin_dir(AGENT, stray)

    def test_a_symlink_at_the_right_path_is_refused(self, plugin: Path, tmp_path: Path) -> None:
        elsewhere = tmp_path / "elsewhere.md"
        elsewhere.write_text("other text\n", encoding="utf-8")
        link = _agent_file(plugin, "linked")
        link.symlink_to(elsewhere)
        with pytest.raises(SkillOptError, match="regular file"):
            rc.agent_plugin_dir("linked", link)

    def test_a_dotclaude_link_to_the_agent_is_refused(self, plugin: Path) -> None:
        link = plugin.parents[1] / ".claude/agents/qa.md"
        link.parent.mkdir(parents=True)
        link.symlink_to(os.path.relpath(_agent_file(plugin), link.parent))
        with pytest.raises(SkillOptError):
            rc.agent_plugin_dir(AGENT, link)


def _aggregate(tmp_path: Path) -> str:
    path = tmp_path / "agg.json"
    path.write_text(json.dumps({"claudeVersion": "2.1.332", "cases": [], "suite": {}}))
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


class TestReceiptWriteAgentFile:
    def test_the_receipt_holds_the_agent_name_and_both_hashes(
        self, plugin: Path, tmp_path: Path
    ) -> None:
        agent = _agent_file(plugin)
        code = skillopt.main(_write_args(tmp_path, "--agent-file", str(agent)))
        receipt = json.loads((tmp_path / "receipt.json").read_text(encoding="utf-8"))
        if code != 0 or receipt["skill"] != AGENT or receipt["schema"] != 2:
            pytest.fail(f"exit {code}, receipt {receipt}")
        if receipt["prompt_surface_sha256"] != rc.agent_prompt_surface_sha256(agent):
            pytest.fail("receipt surface hash differs from the agent surface hash")
        if receipt["skill_tree_sha256"] != _tree(plugin):
            pytest.fail("receipt tree hash differs from the agent tree hash")

    def test_the_receipt_keeps_the_skill_field_set(self, plugin: Path, tmp_path: Path) -> None:
        skillopt.main(_write_args(tmp_path, "--agent-file", str(_agent_file(plugin))))
        receipt = json.loads((tmp_path / "receipt.json").read_text(encoding="utf-8"))
        if tuple(sorted(receipt)) != tuple(sorted(rc.REQUIRED_FIELDS)):
            pytest.fail(f"receipt fields {sorted(receipt)}")

    def test_an_agent_file_for_another_agent_is_refused_with_exit_2(
        self, plugin: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        args = _write_args(tmp_path, "--agent-file", str(_agent_file(plugin, "critic")))
        code = skillopt.main(args)
        if code != 2 or "must be src/claude/agents/qa.md" not in capsys.readouterr().err:
            pytest.fail(f"exit {code}, expected 2 and the path refusal")
        if (tmp_path / "receipt.json").exists():
            pytest.fail("a refused write left a receipt")

    def test_naming_both_a_skill_dir_and_an_agent_file_is_refused(
        self, plugin: Path, tmp_path: Path
    ) -> None:
        surface = ("--skill-dir", str(plugin / "skills/demo"), "--agent-file")
        if skillopt.main(_write_args(tmp_path, *surface, str(_agent_file(plugin)))) != 2:
            pytest.fail("both --skill-dir and --agent-file were accepted")

    def test_naming_neither_is_refused(self, tmp_path: Path) -> None:
        if skillopt.main(_write_args(tmp_path)) != 2:
            pytest.fail("a receipt was written with no surface to hash")

    def test_a_skill_dir_receipt_still_writes(self, plugin: Path, tmp_path: Path) -> None:
        args = _write_args(tmp_path, "--skill-dir", str(plugin / "skills/demo"), skill="demo")
        if skillopt.main(args) != 0:
            pytest.fail("the skill-dir path regressed")
