"""The /review fallback for a host with no subagent tool (issue #7226, step 4).

The earlier fallback ran every axis as a ``claude -p`` process and recorded
``UNKNOWN`` for every axis when ``claude`` was not on ``PATH``. On Codex and
Muse Code that is every run, so ``/review`` gave no verdict there. The
contract now is three ordered paths: the host's own subagent tool, then
``claude -p``, then each axis in this session, which never writes the marker.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.require_support import require as verify

REPO_ROOT = Path(__file__).resolve().parents[3]
RESOURCE = Path("skills/review/resources/marker-and-no-task.md")
SKILL = Path("skills/review/SKILL.md")
TREES = ("src/claude", "src/codex", "src/muse", "src/copilot-cli", "src/cursor")
SECTION = "## Running without a subagent tool"


def _section(text: str, heading: str = SECTION) -> str:
    start = text.index(heading)
    following = text.find("\n## ", start + len(heading))
    return text[start:] if following == -1 else text[start:following]


def _paths(section: str) -> list[str]:
    """Split the numbered top-level paths (``1. **...**``) out of the section."""
    parts = re.split(r"(?m)^(?=\d\. \*\*)", section)
    return [p for p in parts[1:] if p.strip()]


def _resource(tree: str = "src/claude") -> str:
    return (REPO_ROOT / tree / RESOURCE).read_text(encoding="utf-8")


def test_resource_offers_three_paths_in_order() -> None:
    paths = _paths(_section(_resource()))

    assert len(paths) == 3
    assert "subagent tool" in paths[0]
    assert "claude -p" in paths[1]
    assert "in this session" in paths[2]


def test_first_path_names_every_host_spawn_tool() -> None:
    first = _paths(_section(_resource()))[0]

    for tool in ("`Task`", "`task`", "`spawn_agent`", "`subagent_spawn`"):
        assert tool in first, tool


def test_codex_child_gets_no_parent_context() -> None:
    first = _paths(_section(_resource()))[0]

    assert "`fork_turns` set to `none`" in first


def test_in_session_path_never_writes_the_marker() -> None:
    third = _paths(_section(_resource()))[2]

    assert "NEVER writes the PASS marker" in third
    assert "in-session review, no marker" in third


def test_missing_claude_no_longer_forces_unknown_for_every_axis() -> None:
    section = _section(_resource())

    assert "If `claude` is not on `PATH`, record `UNKNOWN` for every axis" not in section


def test_scope_check_still_applies_to_cli_and_in_session_paths() -> None:
    section = _section(_resource())

    assert "On paths 2 and 3, run `validate_findings_scope.py`" in section


@pytest.mark.parametrize("tree", TREES)
def test_every_shipped_tree_carries_the_same_fallback(tree: str) -> None:
    assert _section(_resource(tree)) == _section(_resource())


@pytest.mark.parametrize("tree", TREES)
def test_skill_points_at_the_resource_and_forbids_in_session_markers(tree: str) -> None:
    skill = (REPO_ROOT / tree / SKILL).read_text(encoding="utf-8")
    section = _section(skill)

    assert "resources/marker-and-no-task.md" in section
    assert "never writes the marker" in section
    assert "## Running without the Task tool" not in skill


@pytest.mark.parametrize("tree", TREES)
def test_codex_isolation_is_stated_on_the_always_loaded_spawn_path(tree: str) -> None:
    """The resource loads only without a subagent tool, so Process must carry it."""
    skill = (REPO_ROOT / tree / SKILL).read_text(encoding="utf-8")
    process = skill[skill.index("\n## Process") : skill.index(SECTION)]

    assert "On Codex, call `spawn_agent` with `fork_turns` set to `none`" in process


@pytest.mark.parametrize("tree", TREES)
def test_marker_skip_list_names_the_in_session_review(tree: str) -> None:
    skill = (REPO_ROOT / tree / SKILL).read_text(encoding="utf-8")
    block = skill[skill.index("## Write the SHA-bound PASS marker") :]
    skip = block[block.index("Skip this on") : block.index("The marker is an empty commit")]

    assert "an in-session review" in skip
    for verdict in ("`CRITICAL_FAIL`", "`UNKNOWN`", "unacknowledged WARN"):
        assert verdict in skip, verdict


def test_write_steps_bar_the_marker_after_an_in_session_review() -> None:
    resource = _resource()
    write_steps = resource[resource.index("## Write steps") : resource.index(SECTION)]

    assert "An in-session review (path 3) never writes one, whatever its verdict." in write_steps


def test_section_parser_rejects_a_dropped_path() -> None:
    section = _section(_resource())
    without_third = section[: section.index("3. **")]

    assert len(_paths(without_third)) == 2


ISOLATION_TREES = (*TREES, "src/hermes/project-toolkit-delivery")
ISOLATION_FLAGS = (
    "--safe-mode",
    '--setting-sources ""',
    """--settings '{"disableAllHooks":true}'""",
    "--strict-mcp-config",
    "--disable-slash-commands",
    '--tools "Read,Grep,Glob"',
    "--output-format stream-json",
    "--include-hook-events",
)


def _path_two_command(tree: str) -> str:
    second = _paths(_section(_resource(tree)))[1]
    return next(
        line.strip() for line in second.splitlines() if line.strip().startswith("claude -p")
    )


@pytest.mark.parametrize("tree", ISOLATION_TREES)
@pytest.mark.parametrize("flag", ISOLATION_FLAGS)
def test_path_two_command_loads_no_outside_context(tree: str, flag: str) -> None:
    """Issue #7872: a plain `claude -p` ran the user's memory hook in a marker review."""
    verify(flag in _path_two_command(tree))


def test_path_two_checks_isolation_before_the_out_file_is_read() -> None:
    second = _paths(_section(_resource()))[1]

    verify('> "axis-{role}.jsonl"' in _path_two_command("src/claude"))
    verify(
        'validate_review_marker.py> --isolation "axis-{role}.jsonl" --out "axis-{role}.out"'
        in second
    )


def test_path_two_marker_needs_isolation_exit_zero_on_every_axis() -> None:
    section = _section(_resource())

    verify(
        "the marker is allowed only when `validate_review_marker.py --isolation`"
        " exited `0` for every axis" in section
    )
    verify("path 2 not isolated, no marker" in section)
    verify("apply the marker eligibility rules in SKILL.md" not in section)


@pytest.mark.parametrize("tree", ISOLATION_TREES)
def test_marker_skip_list_names_a_path_two_axis_without_isolation(tree: str) -> None:
    skill = (REPO_ROOT / tree / SKILL).read_text(encoding="utf-8")
    block = skill[skill.index("## Write the SHA-bound PASS marker") :]
    skip = " ".join(
        block[block.index("Skip this on") : block.index("The marker is an empty commit")].split()
    )

    verify("a path 2 axis whose `--isolation` check did not exit `0`" in skip)


@pytest.mark.parametrize("tree", ISOLATION_TREES)
def test_isolation_mode_ships_in_every_tree(tree: str) -> None:
    script = REPO_ROOT / tree / "skills/review/scripts/validate_review_marker.py"

    verify("def isolation_channels(" in script.read_text(encoding="utf-8"))
