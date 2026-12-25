"""Tests for harness runs whose child can act: Skill, Edit, Write, Bash (issue #8416).

Offline. `probe.py` tests the confinement itself against a live CLI. These tests pin the
settings that it measured, and that no run with these tools starts without them.
"""

from __future__ import annotations

import json
import sys
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import pytest

from tests.eval import test_claude_skill_harness as shared
from tests.eval._cli_transport_test_support import Recorder, install_runner
from tests.eval.test_claude_skill_harness import _stream, _workspace_snapshot
from tests.lib.expectations import expect_equal

if TYPE_CHECKING:
    from pathlib import Path

harness = sys.modules["_claude_skill_harness.run"]
sandbox = harness.sandbox
claude_env = shared.claude_env
skill_dir = shared.skill_dir

ALL_TOOLS = "Read,Glob,Grep,Skill,Edit,Write,Bash"
ACTING = ["Bash", "Edit", "Skill", "Write"]


def _settings(tools: str) -> dict[str, Any]:
    argv = harness.build_argv("claude", shared.MODEL, tools)
    settings: dict[str, Any] = json.loads(argv[argv.index("--settings") + 1])
    return settings


@pytest.fixture
def linux(claude_env: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    claude_env.setattr(sandbox.sys, "platform", "linux")
    return claude_env


def _run(**kwargs: Any) -> Any:
    options = {"skill_dir": None, "skill_name": None, "tools": ALL_TOOLS} | kwargs
    return harness.run_harness("do X", model=shared.MODEL, **options)


def test_the_sandbox_settings_are_pinned() -> None:
    """Each key closed a path in the live probe. Rerun `probe.py` before changing one."""
    denied = [
        "ANTHROPIC_API_KEY",
        "ANTHROPIC_AUTH_TOKEN",
        "ANTHROPIC_BASE_URL",
        "ANTHROPIC_CUSTOM_HEADERS",
        "CLAUDE_CODE_OAUTH_TOKEN",
    ]
    system = [
        "/usr",
        "/bin",
        "/sbin",
        "/lib",
        "/lib64",
        "/etc/ssl",
        "/etc/alternatives",
        "/etc/ld.so.cache",
    ]
    expect_equal(
        _settings("Bash"),
        {
            "disableAllHooks": True,
            "disableSkillShellExecution": True,
            "permissions": {
                "blockReadsOutsideWorkingDirectories": True,
                "blockWritesOutsideWorkingDirectories": True,
                "disableBypassPermissionsMode": "disable",
            },
            "sandbox": {
                "enabled": True,
                "failIfUnavailable": True,
                "allowUnsandboxedCommands": False,
                "autoAllowBashIfSandboxed": True,
                "filesystem": {"denyRead": ["/"], "allowRead": system},
                "network": {"allowedDomains": [], "strictAllowlist": True},
                "credentials": {"envVars": [{"name": name, "mode": "deny"} for name in denied]},
            },
        },
    )


@pytest.mark.parametrize("tool", ACTING)
def test_one_acting_tool_is_enough_for_the_sandbox(tool: str) -> None:
    argv = harness.build_argv("claude", shared.MODEL, f"Read,{tool}")
    expect_equal(_settings(f"Read,{tool}"), json.loads(sandbox.SANDBOXED.settings))
    expect_equal(
        argv[argv.index("--no-session-persistence") + 1 :],
        ["--permission-mode", "dontAsk", "--allowedTools", "Bash,Edit,Skill,Write"],
    )


def test_a_read_only_run_gets_no_sandbox_and_no_new_flag() -> None:
    """Records of read-only arms stay comparable."""
    argv = harness.build_argv("claude", shared.MODEL, "Read,Glob,Grep")
    expect_equal("sandbox" in _settings("Read,Glob,Grep"), False)
    expect_equal(argv[-1], "--no-session-persistence")


def test_a_run_records_the_order_of_its_calls(linux: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The activation eval compares the first `Skill` call with the first edit."""
    fixture = tmp_path / "fixture"
    fixture.mkdir()
    (fixture / "calc.py").write_text("x = 1\n", encoding="utf-8")
    seen: dict[str, Any] = {}
    calls = ("Skill", "Read", "Edit", "Bash")
    recorder = Recorder(
        stdout=_stream(tools=calls, offered=tuple(ALL_TOOLS.split(","))),
        on_call=lambda record: _workspace_snapshot(record, seen),
    )
    install_runner(linux, recorder)
    reply = _run(prepare=harness.workspace.fixture_installer(fixture))
    expect_equal(reply.tool_calls, calls)
    expect_equal(seen["files"], ["calc.py"])
    expect_equal(recorder.argv, harness.build_argv("claude", shared.MODEL, ALL_TOOLS))


@pytest.mark.parametrize("platform", ["darwin", "win32"])
def test_refuses_a_platform_the_probe_did_not_cover(
    claude_env: pytest.MonkeyPatch, platform: str
) -> None:
    recorder = Recorder(stdout=_stream())
    install_runner(claude_env, recorder)
    claude_env.setattr(sandbox.sys, "platform", platform)
    with pytest.raises(RuntimeError, match=f"on Linux only.*not on {platform}"):
        _run()
    expect_equal(recorder.calls, [])


def test_a_read_only_run_starts_on_every_platform(claude_env: pytest.MonkeyPatch) -> None:
    install_runner(claude_env, Recorder(stdout=_stream(offered=("Read",))))
    claude_env.setattr(sandbox.sys, "platform", "darwin")
    expect_equal(_run(tools="Read").text, "ANSWER")


def test_refuses_the_operators_own_login(linux: pytest.MonkeyPatch) -> None:
    """That login lives in a config directory the child could read or change."""
    recorder = Recorder(stdout=_stream())
    install_runner(linux, recorder)
    linux.setenv("EVAL_RUNTIME_REAL_HOME", "1")
    with pytest.raises(RuntimeError, match="not the CLI's own stored login"):
        _run()
    expect_equal(recorder.calls, [])


@pytest.mark.parametrize(
    ("version", "outcome"),
    [
        ("2.1.357", "requires Claude Code 2.1.358 or later"),
        ("2.1.358", "did not complete"),
    ],
)
def test_the_version_floor_is_the_probed_version(
    monkeypatch: pytest.MonkeyPatch, version: str, outcome: str
) -> None:
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "fixture")
    monkeypatch.setattr(harness, "ambient_instruction_paths", lambda _: [])
    monkeypatch.setattr(sandbox.sys, "platform", "linux")
    monkeypatch.setattr(
        harness.workspace,
        "run_cli",
        lambda *_args, **_kwargs: SimpleNamespace(stdout=f"{version} (Claude Code)"),
    )
    with pytest.raises(RuntimeError, match=outcome):
        _run()


def test_a_fixture_with_project_settings_is_refused(
    linux: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fixture = tmp_path / "fixture"
    (fixture / ".claude").mkdir(parents=True)
    (fixture / ".claude" / "settings.json").write_text("{}", encoding="utf-8")
    install_runner(linux, Recorder(stdout=_stream()))
    with pytest.raises(RuntimeError, match="fixture carries project settings"):
        _run(prepare=harness.workspace.fixture_installer(fixture))
