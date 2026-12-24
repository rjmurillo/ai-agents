"""Tests for harness arms with read-only tools and fixture files (issue #7877).

Offline, like `test_claude_skill_harness.py`, whose stream builder they share.
"""

from __future__ import annotations

import json
import sys
from functools import partial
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

_EVAL_DIR = str(Path(__file__).resolve().parents[2] / "scripts" / "eval")
sys.path.insert(0, _EVAL_DIR)
try:
    import _harness_workspace
finally:
    sys.path.remove(_EVAL_DIR)

harness = sys.modules["_claude_skill_harness"]
claude_env = shared.claude_env
skill_dir = shared.skill_dir

READ_TOOLS = "Read,Glob,Grep"
INSTALLED = ".claude/skills/demo"


def _never(record: dict[str, list[str]]) -> None:
    pytest.fail(f"the model process started: {record['argv']}")


def _install_never(monkeypatch: pytest.MonkeyPatch) -> None:
    install_runner(monkeypatch, Recorder(stdout=_stream(), on_call=_never))


def _plant_link(link: Path, target: Path) -> None:
    """Create a link, or skip where links need a privilege."""
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip("symlinks need a privilege this platform lacks")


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


@pytest.mark.parametrize("tools", ["Bash", "Read,Write", "default", "Read, Grep", "Read,", ","])
def test_refuses_a_tool_that_is_not_read_only(tools: str) -> None:
    with pytest.raises(ValueError, match="comma-separated subset"):
        harness.build_argv("claude", shared.MODEL, tools)


def test_refuses_an_unsafe_tool_before_any_process_starts(claude_env: pytest.MonkeyPatch) -> None:
    _install_never(claude_env)
    # The version probe is the first process of a run, so it must not start either.
    claude_env.setattr(
        _harness_workspace, "require_version", lambda *_: pytest.fail("version probe ran")
    )
    with pytest.raises(ValueError, match="comma-separated subset"):
        harness.run_harness(
            "do X", model=shared.MODEL, skill_dir=None, skill_name=None, tools="Bash"
        )


@pytest.mark.parametrize(
    ("version", "tools", "outcome"),
    [
        ("2.1.256", "Read", "requires Claude Code 2.1.257 or later"),
        ("2.1.257", "Read", "did not complete"),
        ("2.1.90", "", "requires Claude Code 2.1.91 or later"),
        ("2.1.91", "", "did not complete"),
    ],
)
def test_the_version_floor_follows_the_tools(
    monkeypatch: pytest.MonkeyPatch, version: str, tools: str, outcome: str
) -> None:
    """An older CLI ignores the read block. At the floor the run goes on to an empty stream."""
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "fixture")
    monkeypatch.setattr(harness, "ambient_instruction_paths", lambda _: [])
    monkeypatch.setattr(
        _harness_workspace,
        "run_cli",
        lambda *_args, **_kwargs: SimpleNamespace(stdout=f"{version} (Claude Code)"),
    )
    with pytest.raises(RuntimeError, match=outcome):
        harness.run_harness(
            "do X", model=shared.MODEL, skill_dir=None, skill_name=None, tools=tools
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
        prepare=_harness_workspace.fixture_installer(fixture_dir),
    )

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


def test_a_fixture_and_a_skill_share_the_workspace(
    claude_env: pytest.MonkeyPatch, fixture_dir: Path, skill_dir: Path
) -> None:
    seen: dict[str, list[str]] = {}
    install_runner(
        claude_env,
        Recorder(
            stdout=_stream(),
            on_call=lambda record: _workspace_snapshot(record, seen),
        ),
    )

    harness.run_harness(
        "do X",
        model=shared.MODEL,
        skill_dir=skill_dir,
        skill_name="demo",
        prepare=_harness_workspace.fixture_installer(fixture_dir),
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


def _fill(tmp_path: Path, prepare: Callable[[Path], None], skill: Path, *, links: bool) -> Path:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    _harness_workspace.workspace_filler(prepare, skill, "demo", keep_links=links)(workspace)
    return workspace


def test_only_a_run_without_tools_follows_an_outside_skill_link(
    claude_env: pytest.MonkeyPatch, skill_dir: Path
) -> None:
    """A followed link would put a file from outside inside the CLI's read block."""
    (skill_dir.parent / "shared.md").write_text("shared", encoding="utf-8")
    _plant_link(skill_dir / "notes.md", Path("../shared.md"))
    seen: dict[str, list[str]] = {}
    recorder = Recorder(stdout=_stream(), on_call=lambda record: _workspace_snapshot(record, seen))
    install_runner(claude_env, recorder)
    run = partial(harness.run_harness, "do X", model=shared.MODEL, skill_dir=skill_dir)
    run(skill_name="demo")
    expect_equal([name for name in seen["files"] if "notes" in name], [f"{INSTALLED}/notes.md"])
    _install_never(claude_env)
    with pytest.raises(RuntimeError, match=f"no target in the workspace: {INSTALLED}/notes.md"):
        run(skill_name="demo", tools="Read")


@pytest.mark.parametrize("links", [True, False])
@pytest.mark.parametrize("name", ["notes.md", ".claude"])
def test_refuses_a_fixture_link_that_leaves_the_workspace(
    fixture_dir: Path, skill_dir: Path, name: str, *, links: bool
) -> None:
    """A `.claude` link would send the skill copy to the link's target."""
    outside = fixture_dir.parent / "outside"
    outside.mkdir()
    _plant_link(fixture_dir / name, outside)
    install = _harness_workspace.fixture_installer(fixture_dir)
    with pytest.raises(RuntimeError, match=f"no target in the workspace: {name}"):
        _fill(fixture_dir.parent, install, skill_dir, links=links)
    expect_equal(list(outside.iterdir()), [])


def test_keeps_links_that_stay_in_the_workspace(
    fixture_dir: Path, skill_dir: Path, tmp_path: Path
) -> None:
    _plant_link(fixture_dir / "inner.md", Path("CLAUDE.md"))
    _plant_link(skill_dir / "inner.md", Path("SKILL.md"))
    prepare = _harness_workspace.fixture_installer(fixture_dir)
    workspace = _fill(tmp_path, prepare, skill_dir, links=True)
    kept = [(workspace / folder / "inner.md").readlink() for folder in ("", INSTALLED)]
    expect_equal(kept, [Path("CLAUDE.md"), Path("SKILL.md")])


@pytest.mark.parametrize("name", ["settings.json", "settings.local.json"])
def test_refuses_a_fixture_that_carries_project_settings(
    fixture_dir: Path, skill_dir: Path, tmp_path: Path, name: str
) -> None:
    (fixture_dir / ".claude").mkdir()
    (fixture_dir / ".claude" / name).write_text("{}", encoding="utf-8")
    prepare = _harness_workspace.fixture_installer(fixture_dir)
    with pytest.raises(RuntimeError, match="carries project settings"):
        _fill(tmp_path, prepare, skill_dir, links=False)


def test_a_prepare_failure_is_a_runtime_error(skill_dir: Path, tmp_path: Path) -> None:
    def broken(_workspace: Path) -> None:
        raise PermissionError

    with pytest.raises(RuntimeError, match="could not prepare the workspace: PermissionError"):
        _fill(tmp_path, broken, skill_dir, links=False)


def test_refuses_a_missing_fixture_directory(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="fixture directory does not exist"):
        _harness_workspace.fixture_installer(tmp_path / "absent")
