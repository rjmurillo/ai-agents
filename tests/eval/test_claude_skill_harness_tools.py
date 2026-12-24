# ruff: noqa: F811
"""Tests for harness arms with read-only tools and fixture files (issue #7877).

Offline, like `test_claude_skill_harness.py`, whose stream builder and fixtures
these tests share. They pin the tool-free argv, the tool allowlist, and the
checks that keep a read-only tool inside the workspace.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from tests.eval._cli_transport_test_support import Recorder, install_runner
from tests.eval.test_claude_skill_harness import (  # noqa: F401
    MODEL,
    _stream,
    _workspace_snapshot,
    claude_env,
    harness,
    skill_dir,
)
from tests.lib.expectations import expect_equal


def _never(record: dict[str, Any]) -> None:
    pytest.fail(f"the model process started: {record['argv']}")


def _link(link: Path, target: Path) -> None:
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip("symlinks need a privilege this platform lacks")


class TestArgvForms:
    def test_tool_free_argv_is_pinned(self) -> None:
        """Arms recorded before issue #7877 stay comparable only if this never moves."""
        expect_equal(
            harness.build_argv("claude", MODEL),
            [
                "claude",
                "--print",
                "--output-format",
                "stream-json",
                "--verbose",
                "--model",
                MODEL,
                "--setting-sources",
                "project",
                "--settings",
                '{"disableAllHooks":true,"disableSkillShellExecution":true}',
                "--strict-mcp-config",
                "--mcp-config",
                '{"mcpServers":{}}',
                "--tools",
                "",
                "--no-session-persistence",
            ],
        )

    def test_tools_change_only_the_tools_value(self) -> None:
        bare = harness.build_argv("claude", MODEL)
        tooled = harness.build_argv("claude", MODEL, "Read,Glob,Grep")
        changed = [(a, b) for a, b in zip(bare, tooled, strict=True) if a != b]
        expect_equal(changed, [("", "Read,Glob,Grep")])
        assert tooled[tooled.index("--tools") + 1] == "Read,Glob,Grep"

    @pytest.mark.parametrize("tools", ["Bash", "Read,Write", "default", "Read, Grep", "Read,", ","])
    def test_refuses_a_tool_that_is_not_read_only(self, tools: str) -> None:
        with pytest.raises(ValueError, match="comma-separated subset"):
            harness.build_argv("claude", MODEL, tools)


class TestToolsAndFixture:
    """An arm with read-only tools and fixture files (issue #7877)."""

    @pytest.fixture
    def fixture_dir(self, tmp_path: Path) -> Path:
        root = tmp_path / "fixture"
        (root / "docs").mkdir(parents=True)
        (root / "CLAUDE.md").write_text("Docs live in ./docs.\n", encoding="utf-8")
        (root / "docs" / "retry.md").write_text("limit 47\n", encoding="utf-8")
        return root

    def test_runs_with_tools_and_a_fixture_and_records_the_calls(
        self, claude_env: pytest.MonkeyPatch, fixture_dir: Path
    ) -> None:
        seen: dict[str, Any] = {}
        recorder = Recorder(
            stdout=_stream(tools=("Grep", "Read"), offered=("Glob", "Grep", "Read")),
            on_call=lambda r: _workspace_snapshot(r, seen),
        )
        install_runner(claude_env, recorder)

        reply = harness.run_harness(
            "do X",
            model=MODEL,
            skill_dir=None,
            skill_name=None,
            tools="Read,Glob,Grep",
            prepare=harness.fixture_installer(fixture_dir),
        )

        expect_equal(seen["files"], ["CLAUDE.md", "docs/retry.md"])
        assert recorder.argv == harness.build_argv("claude", MODEL, "Read,Glob,Grep")
        assert reply.tool_calls == ("Grep", "Read")
        assert reply.tool_errors == 0

    def test_counts_a_refused_call_as_an_error(self, claude_env: pytest.MonkeyPatch) -> None:
        stream = _stream(tools=("Read",), offered=("Read",), refused=1)
        install_runner(claude_env, Recorder(stdout=stream))
        reply = harness.run_harness(
            "do X", model=MODEL, skill_dir=None, skill_name=None, tools="Read"
        )
        assert (reply.tool_calls, reply.tool_errors) == (("Read",), 1)

    @pytest.mark.parametrize(
        "front",
        [
            "allowed-tools: Read",
            "Allowed_Tools: [Read]",
            '"allowed\\x2dtools": Read',
            "name: [unclosed",
        ],
    )
    def test_refuses_a_skill_that_grants_tools_when_the_run_has_tools(
        self, claude_env: pytest.MonkeyPatch, skill_dir: Path, front: str
    ) -> None:
        (skill_dir / "SKILL.md").write_text(f"---\n{front}\n---\nBODY\n", encoding="utf-8")
        install_runner(claude_env, Recorder(stdout=_stream(offered=("Read",)), on_call=_never))
        with pytest.raises(RuntimeError, match="declares allowed-tools"):
            harness.run_harness(
                "do X", model=MODEL, skill_dir=skill_dir, skill_name="demo", tools="Read"
            )

    def test_a_tool_free_run_accepts_a_skill_that_grants_tools(
        self, claude_env: pytest.MonkeyPatch, skill_dir: Path
    ) -> None:
        (skill_dir / "SKILL.md").write_text(
            "---\nallowed-tools: Read\n---\nBODY\n", encoding="utf-8"
        )
        install_runner(claude_env, Recorder(stdout=_stream()))
        reply = harness.run_harness("do X", model=MODEL, skill_dir=skill_dir, skill_name="demo")
        assert reply.text == "ANSWER"

    def test_a_skill_without_a_grant_runs_with_tools(
        self, claude_env: pytest.MonkeyPatch, skill_dir: Path
    ) -> None:
        body = "---\nname: demo\n---\nThe allowed-tools: Read key is only named here.\n"
        (skill_dir / "SKILL.md").write_text(body, encoding="utf-8")
        install_runner(claude_env, Recorder(stdout=_stream(offered=("Read",))))
        reply = harness.run_harness(
            "do X", model=MODEL, skill_dir=skill_dir, skill_name="demo", tools="Read"
        )
        assert reply.invocation == "/demo"

    def test_refuses_a_fixture_symlink(self, fixture_dir: Path, tmp_path: Path) -> None:
        (tmp_path / "secret").write_text("token", encoding="utf-8")
        _link(fixture_dir / "docs" / "notes.md", tmp_path / "secret")
        with pytest.raises(ValueError, match="holds a symlink"):
            harness.fixture_installer(fixture_dir)

    def test_refuses_a_skill_symlink_when_the_run_has_tools(
        self, claude_env: pytest.MonkeyPatch, skill_dir: Path, tmp_path: Path
    ) -> None:
        (tmp_path / "secret").write_text("token", encoding="utf-8")
        _link(skill_dir / "notes.md", tmp_path / "secret")
        install_runner(claude_env, Recorder(stdout=_stream(offered=("Read",)), on_call=_never))
        with pytest.raises(RuntimeError, match="skill holds a symlink"):
            harness.run_harness(
                "do X", model=MODEL, skill_dir=skill_dir, skill_name="demo", tools="Read"
            )

    def test_refuses_a_symlink_that_a_custom_prepare_makes(
        self, claude_env: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        (tmp_path / "secret").write_text("token", encoding="utf-8")
        install_runner(claude_env, Recorder(stdout=_stream(offered=("Read",)), on_call=_never))
        with pytest.raises(RuntimeError, match="workspace holds a symlink: notes.md"):
            harness.run_harness(
                "do X",
                model=MODEL,
                skill_dir=None,
                skill_name=None,
                tools="Read",
                prepare=lambda workspace: _link(workspace / "notes.md", tmp_path / "secret"),
            )

    def test_a_fixture_and_a_skill_share_the_workspace(
        self, claude_env: pytest.MonkeyPatch, fixture_dir: Path, skill_dir: Path
    ) -> None:
        seen: dict[str, Any] = {}
        install_runner(
            claude_env, Recorder(stdout=_stream(), on_call=lambda r: _workspace_snapshot(r, seen))
        )

        harness.run_harness(
            "do X",
            model=MODEL,
            skill_dir=skill_dir,
            skill_name="demo",
            prepare=harness.fixture_installer(fixture_dir),
        )

        expect_equal(
            seen["files"],
            [
                ".claude/skills/demo/SKILL.md",
                ".claude/skills/demo/references/ref.md",
                "CLAUDE.md",
                "docs/retry.md",
            ],
        )

    def test_refuses_a_run_whose_init_does_not_offer_a_requested_tool(
        self, claude_env: pytest.MonkeyPatch
    ) -> None:
        install_runner(claude_env, Recorder(stdout=_stream(offered=("Read",))))
        with pytest.raises(RuntimeError, match=r"did not offer the requested tools \['Grep'\]"):
            harness.run_harness(
                "do X", model=MODEL, skill_dir=None, skill_name=None, tools="Read,Grep"
            )

    def test_refuses_an_unsafe_tool_before_any_process_starts(
        self, claude_env: pytest.MonkeyPatch
    ) -> None:
        install_runner(claude_env, Recorder(stdout=_stream(), on_call=_never))
        with pytest.raises(ValueError, match="comma-separated subset"):
            harness.run_harness("do X", model=MODEL, skill_dir=None, skill_name=None, tools="Bash")

    @pytest.mark.parametrize("name", ["settings.json", "settings.local.json"])
    def test_refuses_a_fixture_that_carries_project_settings(
        self, claude_env: pytest.MonkeyPatch, fixture_dir: Path, name: str
    ) -> None:
        (fixture_dir / ".claude").mkdir()
        (fixture_dir / ".claude" / name).write_text("{}", encoding="utf-8")
        install_runner(claude_env, Recorder(stdout=_stream(), on_call=_never))
        with pytest.raises(RuntimeError, match="carries project settings"):
            harness.run_harness(
                "do X",
                model=MODEL,
                skill_dir=None,
                skill_name=None,
                prepare=harness.fixture_installer(fixture_dir),
            )

    def test_a_prepare_failure_is_a_runtime_error(self, claude_env: pytest.MonkeyPatch) -> None:
        def broken(_workspace: Path) -> None:
            raise PermissionError("no")

        install_runner(claude_env, Recorder(stdout=_stream()))
        with pytest.raises(RuntimeError, match="could not prepare the workspace: PermissionError"):
            harness.run_harness(
                "do X", model=MODEL, skill_dir=None, skill_name=None, prepare=broken
            )

    def test_refuses_a_missing_fixture_directory(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError, match="fixture directory does not exist"):
            harness.fixture_installer(tmp_path / "absent")
