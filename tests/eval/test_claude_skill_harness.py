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
) -> str:
    content: list[dict[str, Any]] = [{"type": "tool_use", "name": name} for name in tools]
    content.append({"type": "text", "text": text})
    events: list[dict[str, Any]] = [
        {
            "type": "system",
            "subtype": "init",
            "claude_code_version": "2.1.307",
            "cwd": "/tmp/ws",
            "skills": list(skills),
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


_REF = "references/ref.md"
_INSTALLED_REF = f"/tmp/ws/.claude/skills/demo/{_REF}"


def _read_stream(
    path: object = _INSTALLED_REF,
    *,
    name: str = "Read",
    error: bool = False,
    answered: bool = True,
) -> str:
    """A run whose model called `name` on `path`, with or without a tool result."""
    init, answer, result = _stream().splitlines()
    call = {"type": "tool_use", "id": "t1", "name": name, "input": {"file_path": path}}
    events = [{"type": "assistant", "message": {"model": MODEL, "content": [call]}}]
    if answered:
        reply = {"type": "tool_result", "tool_use_id": "t1", "is_error": error, "content": "REF"}
        events.append({"type": "user", "message": {"content": [reply]}})
    return "\n".join([init, *(json.dumps(event) for event in events), answer, result])


class TestReferenceRead:
    """The skill-read arm grants `Read` and proves the reference arrived (issue #7927)."""

    @pytest.mark.parametrize("path", [_INSTALLED_REF, f".claude/skills/demo/{_REF}"])
    def test_a_returned_read_is_recorded_relative_to_the_workspace(self, path: str) -> None:
        expect_equal(
            harness.file_reads(_read_stream(path)),
            (harness.FileRead(f".claude/skills/demo/{_REF}", True),),
        )

    @pytest.mark.parametrize(
        ("stream", "expected"),
        [
            pytest.param(_stream(), [], id="no read"),
            pytest.param(_read_stream(name="Grep"), [], id="other tool"),
            pytest.param("not json\n[]\n" + _stream(), [], id="noise lines"),
            pytest.param(_read_stream("a.md", error=True), [("a.md", False)], id="failed"),
            pytest.param(_read_stream("a.md", answered=False), [("a.md", False)], id="no result"),
            pytest.param(_read_stream("/etc/passwd"), [(None, True)], id="outside"),
            pytest.param(_read_stream("~/a.md"), [(None, True)], id="home"),
            pytest.param(_read_stream("../ws2/a.md"), [(None, True)], id="traversal"),
            pytest.param(_read_stream(None), [(None, True)], id="no path"),
            pytest.param(
                _read_stream("a.md").replace('"cwd"', '"x"'), [(None, True)], id="no workspace"
            ),
        ],
    )
    def test_other_streams(self, stream: str, expected: list[tuple[str | None, bool]]) -> None:
        assert [(read.path, read.returned) for read in harness.file_reads(stream)] == expected

    def test_text_from_outside_the_workspace_is_never_returned(
        self, claude_env: pytest.MonkeyPatch, skill_dir: Path
    ) -> None:
        install_runner(claude_env, Recorder(stdout=_read_stream("/etc/passwd")))
        with pytest.raises(RuntimeError, match="outside its workspace"):
            harness.run_harness(
                "x", model=MODEL, skill_dir=skill_dir, skill_name="demo", reference=_REF
            )

    def test_a_denied_outside_read_is_recorded_not_raised(
        self, claude_env: pytest.MonkeyPatch, skill_dir: Path
    ) -> None:
        install_runner(claude_env, Recorder(stdout=_read_stream("/etc/passwd", error=True)))
        reply = harness.run_harness(
            "x", model=MODEL, skill_dir=skill_dir, skill_name="demo", reference=_REF
        )
        assert reply.reference_read is False
        assert reply.file_reads == (harness.FileRead(None, False),)

    @pytest.mark.parametrize(
        "text",
        [
            "---\nname: demo\nallowed-tools: Read\n---\nB\n",
            '---\nname: demo\n"hooks": {}\n---\nB\n',
            "---\nname: [\n---\nB\n",
            "no frontmatter\n",
        ],
    )
    def test_frontmatter_that_is_not_inert_is_refused(self, skill_dir: Path, text: str) -> None:
        (skill_dir / "SKILL.md").write_text(text, encoding="utf-8")
        with pytest.raises(RuntimeError, match="does not allow"):
            harness.run_harness(
                "x", model=MODEL, skill_dir=skill_dir, skill_name="demo", reference=_REF
            )

    @pytest.mark.parametrize(
        "mention",
        [
            "@~/.ssh/id",
            "@/etc/passwd",
            "see @../x",
            "@a/../../b",
            "@a@b/../../x",
            '@"/etc/passwd"',
            "@'~/.ssh/id'",
            '@"a b/../../x"',
        ],
    )
    @pytest.mark.parametrize("reference", [None, _REF])
    def test_a_mention_of_an_outside_file_is_refused_on_every_arm(
        self, skill_dir: Path, mention: str, reference: str | None
    ) -> None:
        with pytest.raises(RuntimeError, match="mentions a file outside"):
            harness.run_harness(mention, model=MODEL, skill_dir=None, skill_name=None)
        (skill_dir / "SKILL.md").write_text(f"---\nname: demo\n---\n{mention}\n", encoding="utf-8")
        with pytest.raises(RuntimeError, match="mentions a file outside"):
            harness.run_harness(
                "x", model=MODEL, skill_dir=skill_dir, skill_name="demo", reference=reference
            )

    @pytest.mark.parametrize(
        "text",
        ["@CLAUDE.md", "@pytest.fixture", "me@x.com", "`@/etc/x`", "@{push}..HEAD", "[^@/]+@)x"],
    )
    def test_other_uses_of_the_at_sign_pass(self, text: str) -> None:
        harness._refuse_outside_mentions(text, None)

    def test_a_link_that_leaves_the_skill_is_refused(
        self, claude_env: pytest.MonkeyPatch, skill_dir: Path, tmp_path: Path
    ) -> None:
        outside = tmp_path / "secret.txt"
        outside.write_text("S", encoding="utf-8")
        (skill_dir / "link.txt").symlink_to(outside)
        install_runner(claude_env, Recorder(stdout=_stream()))
        with pytest.raises(RuntimeError, match="a link leaves it"):
            harness.run_harness("x", model=MODEL, skill_dir=skill_dir, skill_name="demo")

    def test_run_grants_only_read_and_reports_it(
        self, claude_env: pytest.MonkeyPatch, skill_dir: Path
    ) -> None:
        recorder = Recorder(stdout=_read_stream())
        install_runner(claude_env, recorder)
        reply = harness.run_harness(
            "do X", model=MODEL, skill_dir=skill_dir, skill_name="demo", reference=_REF
        )
        assert recorder.argv[recorder.argv.index("--tools") + 1] == "Read"
        assert reply.reference_read is True

    def test_an_unread_reference_is_a_result_not_an_error(
        self, claude_env: pytest.MonkeyPatch, skill_dir: Path
    ) -> None:
        install_runner(claude_env, Recorder(stdout=_stream()))
        reply = harness.run_harness(
            "do X", model=MODEL, skill_dir=skill_dir, skill_name="demo", reference=_REF
        )
        assert reply.text == "ANSWER"
        assert reply.reference_read is False

    def test_other_arms_get_no_tool_and_no_claim(
        self, claude_env: pytest.MonkeyPatch, skill_dir: Path
    ) -> None:
        recorder = Recorder(stdout=_read_stream())
        install_runner(claude_env, recorder)
        reply = harness.run_harness("do X", model=MODEL, skill_dir=skill_dir, skill_name="demo")
        assert recorder.argv[recorder.argv.index("--tools") + 1] == ""
        assert reply.reference_read is None

    def test_a_reference_the_skill_lacks_is_refused(self, skill_dir: Path) -> None:
        with pytest.raises(ValueError, match="has no reference"):
            harness.run_harness(
                "x", model=MODEL, skill_dir=skill_dir, skill_name="demo", reference="nope.md"
            )
        with pytest.raises(ValueError, match="has no reference"):
            harness.run_harness("x", model=MODEL, skill_dir=None, skill_name=None, reference=_REF)
