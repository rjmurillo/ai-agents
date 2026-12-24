"""Tests for the skill-routed Claude Code harness (issue #6737).

Offline: `subprocess.run` is replaced by the shared recorder, so no CLI starts.
The tests pin what makes the arm a fair pair: the skill sits where the CLI
discovers it, the user turn invokes it by name, the control gets the same argv
with no skill, and no metered credential reaches the child.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from tests.eval._cli_transport_test_support import Recorder, _claude_cli, install_runner
from tests.lib.expectations import expect_equal

_EVAL_DIR = Path(__file__).resolve().parents[2] / "scripts" / "eval"
_ORIGINAL_SYS_PATH = sys.path.copy()
sys.path.insert(0, str(_EVAL_DIR))
try:
    import _claude_skill_harness as harness
finally:
    sys.path[:] = _ORIGINAL_SYS_PATH

MODEL = "claude-sonnet-5"


def _stream(
    text: str = "ANSWER",
    model: str = MODEL,
    subtype: str = "success",
    tools: tuple[str, ...] = (),
    skills: tuple[str, ...] = ("demo", "debug"),
    usage: bool = True,
    offered: tuple[str, ...] = (),
) -> str:
    content: list[dict[str, Any]] = [{"type": "tool_use", "name": name} for name in tools]
    content.append({"type": "text", "text": text})
    events: list[dict[str, Any]] = [
        {
            "type": "system",
            "subtype": "init",
            "claude_code_version": "2.1.307",
            "skills": list(skills),
            "tools": list(offered),
        },
        {"type": "assistant", "message": {"model": model, "content": content}},
        {
            "type": "result",
            "subtype": subtype,
            "is_error": subtype != "success",
            "result": text,
        },
    ]
    if usage:
        events[-1]["usage"] = {
            "input_tokens": 2,
            "cache_creation_input_tokens": 100,
            "cache_read_input_tokens": 50,
            "output_tokens": 7,
        }
    return "\n".join(json.dumps(event) for event in events)


_REAL_AMBIENT_INSTRUCTION_PATHS = harness.ambient_instruction_paths


@pytest.fixture
def claude_env(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    """Credentials for the mocked CLI, and a guard that ignores the host layout.

    `run_harness` walks every ancestor of the temp directory for instruction
    files. Under `run_pytest_non_tmp.py` the temp root can sit under `$HOME`,
    where a global `~/.claude/CLAUDE.md` makes the real guard refuse every run.
    Pinning `Path.home` does not help, because the real `$HOME/.claude` is then
    no longer the skipped config directory. So tests that are not about the
    guard replace it with one that finds nothing. The guard has its own tests,
    which restore the real function.
    """
    monkeypatch.setattr(harness, "_require_safe_skill_settings", lambda *_: None)
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "oauth-token")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "metered-key")
    monkeypatch.setattr(harness, "ambient_instruction_paths", lambda start: [])
    return monkeypatch


@pytest.fixture
def skill_dir(tmp_path: Path) -> Path:
    root = tmp_path / "src" / "demo"
    (root / "references").mkdir(parents=True)
    (root / "SKILL.md").write_text("---\nname: demo\n---\nSKILL BODY\n", encoding="utf-8")
    (root / "references" / "ref.md").write_text("REF\n", encoding="utf-8")
    (root / "__pycache__").mkdir()
    (root / "__pycache__" / "x.pyc").write_bytes(b"\0")
    return root


def _workspace_snapshot(record: dict[str, Any], seen: dict[str, Any]) -> None:
    workspace = Path(record["cwd"])
    seen["files"] = sorted(
        str(path.relative_to(workspace)) for path in workspace.rglob("*") if path.is_file()
    )
    seen["stdin"] = record["input"]
    seen["env"] = record["env"]


class TestPrompt:
    def test_bare_request_when_no_skill(self) -> None:
        assert harness.harness_prompt("  do X  ", None) == "do X"

    def test_slash_invocation_when_skill(self) -> None:
        assert harness.harness_prompt("do X", "spec") == "/spec do X"

    @pytest.mark.parametrize("name", ["", "Spec", "spec x", "spec\n/other", "-spec", "a" * 65])
    def test_refuses_a_name_that_is_not_a_slash_command(self, name: str) -> None:
        assert harness.skill_name_error(name) is not None
        with pytest.raises(ValueError, match="not a slash command name"):
            harness.harness_prompt("do X", name)

    @pytest.mark.parametrize("name", ["spec", "pr-review", "a1"])
    def test_accepts_a_slash_command_name(self, name: str) -> None:
        assert harness.skill_name_error(name) is None


class TestArgv:
    def test_loads_project_settings_and_no_tools(self) -> None:
        argv = harness.build_argv("claude", MODEL)
        assert argv[argv.index("--setting-sources") + 1] == "project"
        assert argv[argv.index("--tools") + 1] == ""
        expect_equal(
            json.loads(argv[argv.index("--settings") + 1]),
            {"disableAllHooks": True, "disableSkillShellExecution": True},
        )
        assert argv[argv.index("--output-format") + 1] == "stream-json"
        assert argv[argv.index("--model") + 1] == MODEL
        assert "--strict-mcp-config" in argv

    def test_keeps_slash_commands_enabled(self) -> None:
        # --disable-slash-commands disables every skill, so the arm could not load one.
        assert "--disable-slash-commands" not in harness.build_argv("claude", MODEL)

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


@pytest.mark.parametrize("version", ["2.1.90 (Claude Code)", "unrecognized output"])
def test_refuses_an_executable_without_skill_execution_controls(
    monkeypatch: pytest.MonkeyPatch, version: str, skill_dir: Path
) -> None:
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "fixture")
    monkeypatch.setattr(harness, "ambient_instruction_paths", lambda _: [])

    def version_only(
        argv: list[str], prompt: str | None, **_kwargs: str | int | dict[str, str]
    ) -> SimpleNamespace:
        expect_equal(argv, ["claude", "--version"])
        expect_equal(prompt, None)
        return SimpleNamespace(stdout=version)

    monkeypatch.setattr(harness, "run_cli", version_only)
    with pytest.raises(RuntimeError, match=r"requires Claude Code 2\.1\.91"):
        harness.run_harness("do X", model=MODEL, skill_dir=skill_dir, skill_name="demo")


class TestRunHarness:
    def test_installs_the_skill_and_invokes_it(
        self, claude_env: pytest.MonkeyPatch, skill_dir: Path
    ) -> None:
        seen: dict[str, Any] = {}
        recorder = Recorder(stdout=_stream(), on_call=lambda r: _workspace_snapshot(r, seen))
        install_runner(claude_env, recorder)

        reply = harness.run_harness("do X", model=MODEL, skill_dir=skill_dir, skill_name="demo")

        assert seen["files"] == [
            ".claude/skills/demo/SKILL.md",
            ".claude/skills/demo/references/ref.md",
        ]
        assert seen["stdin"] == "/demo do X"
        assert reply.text == "ANSWER"
        assert reply.invocation == "/demo"
        assert reply.model == MODEL
        assert reply.input_tokens_total == 152
        assert reply.output_tokens == 7
        assert reply.cli_version == "2.1.307"
        assert reply.credential_step is not None

    def test_control_gets_an_empty_workspace_and_the_same_argv(
        self, claude_env: pytest.MonkeyPatch, skill_dir: Path
    ) -> None:
        seen: dict[str, Any] = {}
        recorder = Recorder(stdout=_stream(), on_call=lambda r: _workspace_snapshot(r, seen))
        install_runner(claude_env, recorder)

        harness.run_harness("do X", model=MODEL, skill_dir=skill_dir, skill_name="demo")
        routed_argv = recorder.argv
        reply = harness.run_harness("do X", model=MODEL, skill_dir=None, skill_name=None)

        assert seen["files"] == []
        assert seen["stdin"] == "do X"
        assert recorder.argv == routed_argv
        assert reply.invocation is None

    def test_metered_credentials_never_reach_the_child(
        self, claude_env: pytest.MonkeyPatch, skill_dir: Path
    ) -> None:
        seen: dict[str, Any] = {}
        install_runner(
            claude_env, Recorder(stdout=_stream(), on_call=lambda r: _workspace_snapshot(r, seen))
        )

        harness.run_harness("do X", model=MODEL, skill_dir=skill_dir, skill_name="demo")

        for name in _claude_cli._BLOCKED_BILLING_ENV:
            assert name not in seen["env"]

    def test_refuses_a_served_model_outside_the_requested_family(
        self, claude_env: pytest.MonkeyPatch
    ) -> None:
        install_runner(claude_env, Recorder(stdout=_stream(model="claude-haiku-4-5")))
        with pytest.raises(RuntimeError, match="model attribution mismatch"):
            harness.run_harness("do X", model=MODEL, skill_dir=None, skill_name=None)

    def test_refuses_an_incomplete_stream(self, claude_env: pytest.MonkeyPatch) -> None:
        install_runner(claude_env, Recorder(stdout=_stream(subtype="error_during_execution")))
        with pytest.raises(RuntimeError, match="did not complete"):
            harness.run_harness("do X", model=MODEL, skill_dir=None, skill_name=None)

    def test_refuses_a_stream_with_no_result_event(self, claude_env: pytest.MonkeyPatch) -> None:
        install_runner(claude_env, Recorder(stdout=_stream().rsplit("\n", 1)[0]))
        with pytest.raises(RuntimeError, match="no result event"):
            harness.run_harness("do X", model=MODEL, skill_dir=None, skill_name=None)

    def test_refuses_an_empty_answer(self, claude_env: pytest.MonkeyPatch) -> None:
        install_runner(claude_env, Recorder(stdout=_stream(text="  ")))
        with pytest.raises(RuntimeError, match="no answer text"):
            harness.run_harness("do X", model=MODEL, skill_dir=None, skill_name=None)

    def test_a_failed_process_raises(self, claude_env: pytest.MonkeyPatch) -> None:
        install_runner(claude_env, Recorder(returncode=1, stderr="boom"))
        with pytest.raises(RuntimeError, match="exited with code 1"):
            harness.run_harness("do X", model=MODEL, skill_dir=None, skill_name=None)

    def test_records_tool_calls(self, claude_env: pytest.MonkeyPatch) -> None:
        install_runner(claude_env, Recorder(stdout=_stream(tools=("Skill",))))
        reply = harness.run_harness("do X", model=MODEL, skill_dir=None, skill_name=None)
        assert reply.tool_calls == ("Skill",)

    def test_skill_dir_and_name_go_together(self, skill_dir: Path) -> None:
        with pytest.raises(ValueError, match="together"):
            harness.run_harness("do X", model=MODEL, skill_dir=skill_dir, skill_name=None)
        with pytest.raises(ValueError, match="together"):
            harness.run_harness("do X", model=MODEL, skill_dir=None, skill_name="demo")

    def test_refuses_a_directory_without_skill_md(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError, match="no SKILL.md"):
            harness.run_harness("do X", model=MODEL, skill_dir=tmp_path, skill_name="demo")

    def test_refuses_a_turn_whose_init_does_not_list_the_skill(
        self, claude_env: pytest.MonkeyPatch, skill_dir: Path
    ) -> None:
        install_runner(claude_env, Recorder(stdout=_stream(skills=("debug",))))
        with pytest.raises(RuntimeError, match="did not list the installed skill"):
            harness.run_harness("do X", model=MODEL, skill_dir=skill_dir, skill_name="demo")

    def test_control_does_not_need_a_skill_list(self, claude_env: pytest.MonkeyPatch) -> None:
        install_runner(claude_env, Recorder(stdout=_stream(skills=())))
        reply = harness.run_harness("do X", model=MODEL, skill_dir=None, skill_name=None)
        assert reply.text == "ANSWER"

    def test_refuses_a_turn_cut_at_a_limit(self, claude_env: pytest.MonkeyPatch) -> None:
        install_runner(claude_env, Recorder(stdout=_stream(subtype="error_max_turns")))
        with pytest.raises(RuntimeError, match="error_max_turns"):
            harness.run_harness("do X", model=MODEL, skill_dir=None, skill_name=None)

    def test_missing_usage_is_none_not_zero(self, claude_env: pytest.MonkeyPatch) -> None:
        install_runner(claude_env, Recorder(stdout=_stream(usage=False)))
        reply = harness.run_harness("do X", model=MODEL, skill_dir=None, skill_name=None)
        assert reply.input_tokens_total is None
        assert reply.output_tokens is None

    def test_refuses_instruction_files_above_the_sandbox(
        self, claude_env: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        checkout = tmp_path / "checkout"
        (checkout / "scratch").mkdir(parents=True)
        (checkout / "CLAUDE.md").write_text("rules", encoding="utf-8")
        claude_env.setattr(harness.tempfile, "gettempdir", lambda: str(checkout / "scratch"))
        claude_env.setattr(harness, "ambient_instruction_paths", _REAL_AMBIENT_INSTRUCTION_PATHS)
        install_runner(claude_env, Recorder(stdout=_stream()))
        with pytest.raises(RuntimeError, match="sits under instruction files") as raised:
            harness.run_harness("do X", model=MODEL, skill_dir=None, skill_name=None)
        # A host CLAUDE.md above tmp_path would also trip the guard, so name the planted file.
        assert str((checkout / "CLAUDE.md").resolve()) in str(raised.value)

    def test_ambient_scan_walks_up_to_ancestors(self, tmp_path: Path) -> None:
        (tmp_path / "a" / "b").mkdir(parents=True)
        (tmp_path / "a" / ".claude").mkdir()
        found = harness.ambient_instruction_paths(tmp_path / "a" / "b")
        assert (tmp_path / "a" / ".claude").resolve() in found
        assert not [p for p in found if (tmp_path / "a" / "b").resolve() in p.parents]

    def test_home_claude_config_dir_is_not_ambient(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        home = tmp_path / "home"
        (home / ".claude").mkdir(parents=True)
        (home / "AppData" / "Temp").mkdir(parents=True)
        monkeypatch.setattr(harness.Path, "home", classmethod(lambda cls: home))
        found = harness.ambient_instruction_paths(home / "AppData" / "Temp")
        assert (home / ".claude").resolve() not in [path.resolve() for path in found]
        (home / ".claude" / "CLAUDE.md").write_text("memory", encoding="utf-8")
        found = harness.ambient_instruction_paths(home / "AppData" / "Temp")
        assert (home / ".claude" / "CLAUDE.md").resolve() in [p.resolve() for p in found]
        (home / "CLAUDE.md").write_text("rules", encoding="utf-8")
        assert (home / "CLAUDE.md").resolve() in [
            path.resolve() for path in harness.ambient_instruction_paths(home / "AppData" / "Temp")
        ]

    def test_a_copy_failure_is_a_runtime_error(
        self, claude_env: pytest.MonkeyPatch, skill_dir: Path
    ) -> None:
        try:
            (skill_dir / "broken").symlink_to(skill_dir / "missing-target")
        except OSError:
            pytest.skip("symlinks need a privilege this platform lacks")
        install_runner(claude_env, Recorder(stdout=_stream(), on_call=lambda r: None))
        with pytest.raises(RuntimeError, match="could not install skill"):
            harness.run_harness("do X", model=MODEL, skill_dir=skill_dir, skill_name="demo")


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
        def never(record: dict[str, Any]) -> None:
            pytest.fail(f"started {record}")

        install_runner(claude_env, Recorder(stdout=_stream(), on_call=never))
        with pytest.raises(ValueError, match="comma-separated subset"):
            harness.run_harness("do X", model=MODEL, skill_dir=None, skill_name=None, tools="Bash")

    @pytest.mark.parametrize("name", ["settings.json", "settings.local.json"])
    def test_refuses_a_fixture_that_carries_project_settings(
        self, claude_env: pytest.MonkeyPatch, fixture_dir: Path, name: str
    ) -> None:
        (fixture_dir / ".claude").mkdir()
        (fixture_dir / ".claude" / name).write_text("{}", encoding="utf-8")
        install_runner(claude_env, Recorder(stdout=_stream()))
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


class TestChildEnv:
    """The harness child is allowlisted, not inherited like the eval cell.

    It loads the skill under test with slash commands on, so an unrelated
    parent secret must never reach it. On the gateway step the pair and
    `ANTHROPIC_CUSTOM_HEADERS` still do, never half of the pair.
    """

    _PAIR = {"ANTHROPIC_BASE_URL": "http://127.0.0.1:8319", "ANTHROPIC_AUTH_TOKEN": "gw-token"}

    def _child_env(self, monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
        seen: dict[str, Any] = {}
        install_runner(
            monkeypatch,
            Recorder(stdout=_stream(), on_call=lambda r: _workspace_snapshot(r, seen)),
        )
        harness.run_harness("do X", model=MODEL, skill_dir=None, skill_name=None)
        env: dict[str, str] = seen["env"]
        return env

    def test_unrelated_parent_secrets_never_reach_the_child(
        self, claude_env: pytest.MonkeyPatch
    ) -> None:
        claude_env.setenv("GH_TOKEN", "ghs-secret")
        claude_env.setenv("OPENAI_API_KEY", "sk-other-vendor")
        claude_env.setenv("NODE_OPTIONS", "--require /tmp/evil.js")
        claude_env.setenv("HTTPS_PROXY", "http://proxy.internal:3128")

        env = self._child_env(claude_env)

        for name in ("GH_TOKEN", "OPENAI_API_KEY", "NODE_OPTIONS", "HTTPS_PROXY"):
            assert name not in env
        assert env["CLAUDE_CODE_OAUTH_TOKEN"] == "oauth-token"

    def test_the_eval_cell_still_inherits_what_the_harness_drops(
        self, claude_env: pytest.MonkeyPatch
    ) -> None:
        """Same provider, same credential: only the harness narrows the env."""
        claude_env.setenv("GH_TOKEN", "ghs-secret")
        provider = _claude_cli._ClaudeCLIProvider()
        credential = provider._resolve_credential("claude")

        inherited = provider._build_env(Path("/tmp/profile"), credential)
        allowlisted = provider._build_env(Path("/tmp/profile"), credential, inherit=False)

        assert inherited["GH_TOKEN"] == "ghs-secret"
        assert "GH_TOKEN" not in allowlisted

    def test_the_gateway_pair_reaches_the_child_on_the_gateway_step(
        self, claude_env: pytest.MonkeyPatch
    ) -> None:
        claude_env.delenv("CLAUDE_CODE_OAUTH_TOKEN")
        for name, value in self._PAIR.items():
            claude_env.setenv(name, value)

        env = self._child_env(claude_env)

        assert env["ANTHROPIC_BASE_URL"] == self._PAIR["ANTHROPIC_BASE_URL"]
        assert env["ANTHROPIC_AUTH_TOKEN"] == self._PAIR["ANTHROPIC_AUTH_TOKEN"]
        assert "CLAUDE_CODE_OAUTH_TOKEN" not in env
        assert Path(env["CLAUDE_CONFIG_DIR"]).name.startswith("eval-claude-harness-")
        assert "ANTHROPIC_API_KEY" not in env

    def test_a_lone_base_url_never_reaches_the_child(self, claude_env: pytest.MonkeyPatch) -> None:
        claude_env.setenv("ANTHROPIC_BASE_URL", "https://proxy.example.com")
        claude_env.setenv("ANTHROPIC_CUSTOM_HEADERS", "x-api-key: sk-ant-metered")

        env = self._child_env(claude_env)

        assert "ANTHROPIC_BASE_URL" not in env
        assert "ANTHROPIC_CUSTOM_HEADERS" not in env
        assert env["CLAUDE_CODE_OAUTH_TOKEN"] == "oauth-token"

    def test_custom_headers_follow_the_pair_on_the_gateway_step(
        self, claude_env: pytest.MonkeyPatch
    ) -> None:
        """The eval cell forwards them with the pair, so the harness does too."""
        claude_env.delenv("CLAUDE_CODE_OAUTH_TOKEN")
        for name, value in self._PAIR.items():
            claude_env.setenv(name, value)
        claude_env.setenv("ANTHROPIC_CUSTOM_HEADERS", "x-hub-route: eval")

        env = self._child_env(claude_env)

        assert env["ANTHROPIC_CUSTOM_HEADERS"] == "x-hub-route: eval"

    def test_existing_login_forwards_the_operator_config_dir(
        self, claude_env: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """The login lives in that directory, so the allowlist must not drop it."""
        claude_env.delenv("CLAUDE_CODE_OAUTH_TOKEN")
        claude_env.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "operator"))
        login = _claude_cli.ResolvedCredential(_claude_cli.STEP_EXISTING_LOGIN, None)

        env = _claude_cli._ClaudeCLIProvider()._build_env(
            tmp_path / "profile", login, inherit=False
        )

        assert env["CLAUDE_CONFIG_DIR"] == str(tmp_path / "operator")
        assert "CLAUDE_CODE_OAUTH_TOKEN" not in env

    @pytest.mark.parametrize("real_home", [False, True])
    def test_real_home_keeps_home_and_sets_no_config_dir(
        self, claude_env: pytest.MonkeyPatch, tmp_path: Path, real_home: bool
    ) -> None:
        """A token run relocates the config dir, except under the real-HOME opt-in."""
        claude_env.setenv("HOME", str(tmp_path))
        claude_env.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "operator"))
        if real_home:
            claude_env.setenv(_claude_cli.REAL_HOME_ENV, "1")
        else:
            claude_env.delenv(_claude_cli.REAL_HOME_ENV, raising=False)
        token = _claude_cli.ResolvedCredential(_claude_cli.STEP_ENV, "tok")

        env = _claude_cli._ClaudeCLIProvider()._build_env(
            tmp_path / "profile", token, inherit=False
        )

        assert env["HOME"] == str(tmp_path)
        assert env["CLAUDE_CODE_OAUTH_TOKEN"] == "tok"
        if real_home:
            assert "CLAUDE_CONFIG_DIR" not in env
        else:
            assert env["CLAUDE_CONFIG_DIR"] == str(tmp_path / "profile")
