"""Tests for harness runs with tools and fixture files (issues #7877 and #8416).

Offline, like `test_claude_skill_harness.py`, whose stream builder they share.
`probe.py` tests the sandbox itself against a live CLI. These tests pin the settings that
it measured, and that no run with a tool that acts starts without them.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest

from tests.eval import test_claude_skill_harness as shared
from tests.eval._cli_transport_test_support import Recorder, install_runner
from tests.eval.test_claude_skill_harness import _stream, _workspace_snapshot
from tests.lib.expectations import expect_equal

if TYPE_CHECKING:
    from collections.abc import Callable

    from _claude_skill_harness import HarnessReply

harness = sys.modules["_claude_skill_harness.run"]
MODULE = harness.workspace
sandbox = harness.sandbox
claude_env = shared.claude_env
skill_dir = shared.skill_dir

READ_TOOLS = "Read,Glob,Grep"
REF = "references/ref.md"


def _never(record: dict[str, list[str]]) -> None:
    pytest.fail(f"the model process started: {record['argv']}")


def _install_never(monkeypatch: pytest.MonkeyPatch) -> None:
    install_runner(monkeypatch, Recorder(stdout=_stream(), on_call=_never))


@pytest.fixture
def fixture_dir(tmp_path: Path) -> Path:
    root = tmp_path / "fixture"
    (root / "docs").mkdir(parents=True)
    (root / "CLAUDE.md").write_text("Docs live in ./docs.\n", encoding="utf-8")
    (root / "docs" / "retry.md").write_text("limit 47\n", encoding="utf-8")
    return root


def test_tool_free_argv_is_pinned() -> None:
    """Arms recorded before issue #7877 stay comparable only if this never moves."""
    expect_equal(
        harness.build_argv("claude", shared.MODEL),
        [
            "claude",
            "--print",
            "--output-format",
            "stream-json",
            "--verbose",
            "--model",
            shared.MODEL,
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


def test_tools_change_only_the_tools_and_the_read_block() -> None:
    """Without the read block, a skill's `allowed-tools` reads outside the workspace."""
    bare = harness.build_argv("claude", shared.MODEL)
    tooled = harness.build_argv("claude", shared.MODEL, READ_TOOLS)
    pairs = list(zip(bare, tooled, strict=True))
    moved = [bare[index - 1] for index, (old, new) in enumerate(pairs) if old != new]
    expect_equal(moved, ["--settings", "--tools"])
    expect_equal(tooled[tooled.index("--tools") + 1], READ_TOOLS)
    expect_equal(
        json.loads(tooled[tooled.index("--settings") + 1]),
        {
            "disableAllHooks": True,
            "disableSkillShellExecution": True,
            "permissions": {"blockReadsOutsideWorkingDirectories": True},
        },
    )


def test_effort_adds_only_its_flag() -> None:
    """A run without an effort keeps the argv it had, so older records stay comparable."""
    bare = harness.build_argv("claude", shared.MODEL)
    expect_equal(
        harness.build_argv("claude", shared.MODEL, effort="high"), [*bare, "--effort", "high"]
    )


def test_a_run_passes_its_effort_to_the_cli(claude_env: pytest.MonkeyPatch) -> None:
    recorder = Recorder(stdout=_stream())
    install_runner(claude_env, recorder)
    harness.run_harness("do X", model=shared.MODEL, skill_dir=None, skill_name=None, effort="high")
    expect_equal(recorder.argv, harness.build_argv("claude", shared.MODEL, effort="high"))


def test_refuses_an_unknown_effort() -> None:
    """The CLI only warns on one and runs at its default level."""
    with pytest.raises(ValueError, match="effort must be one of"):
        harness.build_argv("claude", shared.MODEL, effort="extreme")


def test_a_fixture_without_tools_changes_only_the_read_block() -> None:
    """A skill in the fixture reads outside through an `@path`, with no tool at all."""
    bare = harness.build_argv("claude", shared.MODEL)
    filled = harness.build_argv("claude", shared.MODEL, fixture=True)
    tooled = harness.build_argv("claude", shared.MODEL, READ_TOOLS)
    at = bare.index("--settings") + 1
    expect_equal(filled, [*bare[:at], tooled[at], *bare[at + 1 :]])


@pytest.mark.parametrize(
    "tools",
    [
        "WebFetch",
        "Read,WebSearch",
        "Agent",
        "Monitor",
        "NotebookEdit",
        "Bash(git *)",
        "default",
        "Read, Grep",
        "Read,",
        ",",
    ],
)
def test_refuses_a_tool_that_is_not_offered(tools: str) -> None:
    """The message names the whole allowlist, so a wider list fails here."""
    names = "'Bash', 'Edit', 'Glob', 'Grep', 'Read', 'Skill', 'Write'"
    allowed = rf"comma-separated subset of \[{names}\]"
    with pytest.raises(ValueError, match=allowed):
        harness.build_argv("claude", shared.MODEL, tools)


def test_refuses_an_unsafe_tool_before_any_process_starts(claude_env: pytest.MonkeyPatch) -> None:
    _install_never(claude_env)
    # The version probe is the first process of a run, so it must not start either.
    claude_env.setattr(MODULE, "require_version", lambda *_: pytest.fail("version probe ran"))
    with pytest.raises(ValueError, match="comma-separated subset"):
        harness.run_harness(
            "do X", model=shared.MODEL, skill_dir=None, skill_name=None, tools="WebFetch"
        )


@pytest.mark.parametrize(
    ("version", "arm", "outcome"),
    [
        ("2.1.256", {"tools": "Read"}, "requires Claude Code 2.1.257 or later"),
        ("2.1.257", {"tools": "Read"}, "did not complete"),
        ("2.1.256", {"prepare": lambda _: None}, "requires Claude Code 2.1.257 or later"),
        ("2.1.257", {"prepare": lambda _: None}, "did not complete"),
        ("2.1.256", {"reference": REF}, "requires Claude Code 2.1.257 or later"),
        ("2.1.257", {"reference": REF}, "did not complete"),
        ("2.1.90", {}, "requires Claude Code 2.1.91 or later"),
        ("2.1.91", {}, "did not complete"),
    ],
)
def test_the_version_floor_follows_the_read_block(
    monkeypatch: pytest.MonkeyPatch,
    skill_dir: Path,
    version: str,
    arm: dict[str, str | Callable[[Path], None]],
    outcome: str,
) -> None:
    """An older CLI ignores the read block. At the floor the run goes on to an empty stream."""
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "fixture")
    monkeypatch.setattr(harness, "ambient_instruction_paths", lambda _: [])
    monkeypatch.setattr(
        MODULE,
        "run_cli",
        lambda *_args, **_kwargs: SimpleNamespace(stdout=f"{version} (Claude Code)"),
    )
    with pytest.raises(RuntimeError, match=outcome):
        harness.run_harness(
            "do X", model=shared.MODEL, skill_dir=skill_dir, skill_name="demo", **arm
        )


def test_runs_with_tools_and_a_fixture_and_records_the_calls(
    claude_env: pytest.MonkeyPatch, fixture_dir: Path
) -> None:
    seen: dict[str, list[str]] = {}
    recorder = Recorder(
        stdout=_stream(tools=("Grep", "Read"), offered=("Glob", "Grep", "Read")),
        on_call=lambda record: _workspace_snapshot(record, seen),
    )
    install_runner(claude_env, recorder)

    reply = harness.run_harness(
        "do X",
        model=shared.MODEL,
        skill_dir=None,
        skill_name=None,
        tools=READ_TOOLS,
        prepare=MODULE.fixture_installer(fixture_dir),
        timeout=41.0,
    )

    expect_equal(recorder.calls[-1]["timeout"], 41.0)
    expect_equal(seen["files"], ["CLAUDE.md", "docs/retry.md"])
    expect_equal(recorder.argv, harness.build_argv("claude", shared.MODEL, READ_TOOLS))
    expect_equal((reply.tool_calls, reply.tool_errors), (("Grep", "Read"), 0))


def test_counts_a_refused_call_as_an_error(claude_env: pytest.MonkeyPatch) -> None:
    stream = _stream(tools=("Read",), offered=("Read",), refused=1)
    install_runner(claude_env, Recorder(stdout=stream))
    reply = harness.run_harness(
        "do X", model=shared.MODEL, skill_dir=None, skill_name=None, tools="Read"
    )
    expect_equal((reply.tool_calls, reply.tool_errors), (("Read",), 1))


def test_refuses_a_run_whose_init_does_not_offer_a_requested_tool(
    claude_env: pytest.MonkeyPatch,
) -> None:
    install_runner(claude_env, Recorder(stdout=_stream(offered=("Read",))))
    with pytest.raises(RuntimeError, match="did not offer every requested tool: no Grep"):
        harness.run_harness(
            "do X", model=shared.MODEL, skill_dir=None, skill_name=None, tools="Read,Grep"
        )


def test_a_reference_is_refused_when_read_is_not_offered(
    claude_env: pytest.MonkeyPatch, skill_dir: Path
) -> None:
    install_runner(claude_env, Recorder(stdout=_stream()))
    with pytest.raises(RuntimeError, match="did not offer every requested tool: no Read"):
        harness.run_harness(
            "do X", model=shared.MODEL, skill_dir=skill_dir, skill_name="demo", reference=REF
        )


def test_a_fixture_and_a_skill_share_the_workspace(
    claude_env: pytest.MonkeyPatch, fixture_dir: Path, skill_dir: Path
) -> None:
    seen: dict[str, list[str]] = {}
    recorder = Recorder(stdout=_stream(), on_call=lambda record: _workspace_snapshot(record, seen))
    install_runner(claude_env, recorder)

    harness.run_harness(
        "do X",
        model=shared.MODEL,
        skill_dir=skill_dir,
        skill_name="demo",
        prepare=MODULE.fixture_installer(fixture_dir),
    )

    expect_equal(recorder.argv, harness.build_argv("claude", shared.MODEL, fixture=True))
    expect_equal(
        seen["files"],
        [
            ".claude/skills/demo/SKILL.md",
            ".claude/skills/demo/references/ref.md",
            "CLAUDE.md",
            "docs/retry.md",
        ],
    )


ALL_TOOLS = "Read,Glob,Grep,Skill,Edit,Write,Bash"
ACTING = ["Bash", "Edit", "Skill", "Write"]


def _settings(tools: str) -> str:
    argv: list[str] = harness.build_argv("claude", shared.MODEL, tools)
    return argv[argv.index("--settings") + 1]


@pytest.fixture
def linux(claude_env: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    claude_env.setattr(sandbox.sys, "platform", "linux")
    return claude_env


def _run(tools: str = ALL_TOOLS, prepare: Callable[[Path], None] | None = None) -> HarnessReply:
    reply: HarnessReply = harness.run_harness(
        "do X", model=shared.MODEL, skill_dir=None, skill_name=None, tools=tools, prepare=prepare
    )
    return reply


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
        json.loads(_settings("Bash")),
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
    expect_equal(_settings(f"Read,{tool}"), sandbox.SANDBOXED.settings)
    expect_equal(
        argv[argv.index("--no-session-persistence") + 1 :],
        ["--permission-mode", "dontAsk", "--allowedTools", "Bash,Edit,Skill,Write"],
    )


def test_a_read_only_run_gets_no_sandbox_and_no_new_flag() -> None:
    """Records of read-only arms stay comparable."""
    argv = harness.build_argv("claude", shared.MODEL, "Read,Glob,Grep")
    expect_equal(
        list(json.loads(_settings("Read,Glob,Grep"))),
        ["disableAllHooks", "disableSkillShellExecution", "permissions"],
    )
    expect_equal(argv[-1], "--no-session-persistence")


def test_a_run_records_the_order_of_its_calls(linux: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The activation eval compares the first `Skill` call with the first edit."""
    fixture = tmp_path / "fixture"
    fixture.mkdir()
    (fixture / "calc.py").write_text("x = 1\n", encoding="utf-8")
    seen: dict[str, list[str]] = {}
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


def _read_in_temp(monkeypatch: pytest.MonkeyPatch, path: str) -> None:
    """Install a child that reads `path`, relative to its own temp folder."""

    def _run_child(argv: list[str], **options: dict[str, str]) -> SimpleNamespace:
        call = {"file_path": f"{options['env']['TMPDIR']}/{path}"}
        used = {"type": "tool_use", "name": "Read", "id": "1", "input": call}
        result = {"type": "tool_result", "tool_use_id": "1", "content": "text"}
        lines = _stream(offered=("Read", "Bash")).splitlines()
        lines[1:1] = [
            json.dumps(
                {"type": "assistant", "message": {"model": shared.MODEL, "content": [used]}}
            ),
            json.dumps({"type": "user", "message": {"content": [result]}}),
        ]
        return SimpleNamespace(args=argv, returncode=0, stdout="\n".join(lines), stderr="")

    monkeypatch.setattr(sys.modules["_cli_transport"].subprocess, "run", _run_child)


@pytest.mark.skipif(sys.platform != "linux", reason="needs the real temp root")
def test_each_run_gets_a_temp_folder_of_its_own(linux: pytest.MonkeyPatch) -> None:
    """The CLI's default is shared by every session, and a command can read and write it."""
    seen: list[Path] = []

    def _note(record: dict[str, dict[str, str]]) -> None:
        folder = Path(record["env"]["TMPDIR"])
        seen.extend([folder] if folder.is_dir() else [])

    # By the docs, the CLI swaps a long folder for its shared default.
    linux.setenv("TMPDIR", str(sandbox.TEMP_ROOT / ("long" * 40)))
    linux.setattr(harness.tempfile, "tempdir", str(sandbox.TEMP_ROOT))
    install_runner(linux, Recorder(stdout=_stream(offered=("Bash",)), on_call=_note))
    _run(tools="Bash")
    _run(tools="Bash")
    expect_equal([folder.parent for folder in seen], [sandbox.TEMP_ROOT] * 2)
    expect_equal(len(set(seen)), 2)
    expect_equal([folder for folder in seen if folder.exists()], [])


def test_a_malformed_read_path_is_recorded_as_outside() -> None:
    """The CLI rejects such a call, so the run goes on and the record must hold it."""
    used = {"type": "tool_use", "name": "Read", "id": "1", "input": {"file_path": ["a.md"]}}
    event = {"type": "assistant", "message": {"content": [used]}}
    reads = sys.modules["_claude_stream"].file_reads(json.dumps(event), str(sandbox.TEMP_ROOT))
    expect_equal([tuple(read) for read in reads], [(None, False)])


@pytest.mark.skipif(sys.platform != "linux", reason="needs the real temp root")
def test_a_read_of_a_background_result_is_not_an_escape(linux: pytest.MonkeyPatch) -> None:
    """The CLI sends the child to that file, so refusing it would drop a good run."""
    _read_in_temp(linux, "claude-1/tasks/b1.output")
    reads = _run(tools="Read,Bash").file_reads
    expect_equal([tuple(read) for read in reads], [("$TMPDIR/claude-1/tasks/b1.output", True)])


@pytest.mark.skipif(sys.platform != "linux", reason="needs the real temp root")
@pytest.mark.parametrize("path", ["../other/x", "../../etc/passwd"])
def test_a_read_beside_the_temp_folder_still_fails(linux: pytest.MonkeyPatch, path: str) -> None:
    _read_in_temp(linux, path)
    with pytest.raises(RuntimeError, match="read a file outside its workspace"):
        _run(tools="Read,Bash")


def test_a_read_only_run_keeps_its_environment(claude_env: pytest.MonkeyPatch) -> None:
    recorder = Recorder(stdout=_stream(offered=("Read",)))
    install_runner(claude_env, recorder)
    _run(tools="Read")
    expect_equal(recorder.calls[-1]["env"].get("TMPDIR"), None)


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
