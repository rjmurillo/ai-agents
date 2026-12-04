"""Fail when git tracks a file Claude Code reads as CLAUDE.md.

Under Claude Code's default ``claude-md-or-agents-md`` mode, one ``CLAUDE.md``,
``.claude/CLAUDE.md``, or ``CLAUDE.local.md`` in the working directory or an
ancestor makes Claude Code skip every ``AGENTS.md``. This repository keeps its
instructions in ``AGENTS.md`` only. Evidence: the Serena memory
``decision-any-ancestor-claude-md-makes-claude-code-skip-every-agents-md``.

This test fails closed: when git cannot list tracked files, it fails too.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.validation.adr_cited_paths import tracked_paths

REPO_ROOT = Path(__file__).resolve().parents[2]
SUPPRESSING_NAMES = frozenset({"CLAUDE.md", "CLAUDE.local.md"})


def claude_md_failure(tracked: frozenset[str] | None) -> str | None:
    """Check one tracked-file listing for a file Claude Code reads as CLAUDE.md.

    A None listing means git could not list files, so the check fails closed.

    Returns:
        The failure message, or None when the listing holds no such file.
    """
    if tracked is None:
        return f"git did not list tracked files for {REPO_ROOT}"
    offenders = sorted(path for path in tracked if Path(path).name in SUPPRESSING_NAMES)
    if not offenders:
        return None
    return (
        f"git tracks {offenders}. Any CLAUDE.md in cwd or an ancestor makes Claude Code "
        "skip every AGENTS.md. Move the content to AGENTS.md and remove the file."
    )


def test_repository_tracks_no_claude_md() -> None:
    failure = claude_md_failure(tracked_paths(REPO_ROOT))
    if failure is not None:
        pytest.fail(failure)


@pytest.mark.parametrize(
    "path",
    ["CLAUDE.md", "CLAUDE.local.md", "src/CLAUDE.md", ".claude/CLAUDE.md", "a/b/CLAUDE.local.md"],
)
def test_suppressing_name_at_any_depth_fails(path: str) -> None:
    failure = claude_md_failure(frozenset({"AGENTS.md", path}))
    if failure is None or path not in failure:
        pytest.fail(f"expected a failure that names {path}, got {failure!r}")


@pytest.mark.parametrize(
    "path",
    [
        "AGENTS.md",
        ".claude/AGENTS.md",
        ".claude/README.md",
        "CLAUDE.md.bak",
        "docs/claude.md",
        "NOTCLAUDE.md",
    ],
)
def test_similar_names_pass(path: str) -> None:
    failure = claude_md_failure(frozenset({path}))
    if failure is not None:
        pytest.fail(f"{path} must not count as CLAUDE.md, got {failure!r}")


def test_unlisted_repository_fails_closed() -> None:
    failure = claude_md_failure(None)
    if failure is None or "did not list" not in failure:
        pytest.fail(f"expected a fail-closed message, got {failure!r}")
