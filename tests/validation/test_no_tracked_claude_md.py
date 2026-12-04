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


def test_repository_tracks_no_claude_md() -> None:
    tracked = tracked_paths(REPO_ROOT)
    if tracked is None:
        pytest.fail(f"git did not list tracked files for {REPO_ROOT}")
    offenders = sorted(path for path in tracked if Path(path).name in SUPPRESSING_NAMES)
    if offenders:
        pytest.fail(
            f"git tracks {offenders}. Any CLAUDE.md in cwd or an ancestor makes Claude Code "
            "skip every AGENTS.md. Move the content to AGENTS.md and remove the file."
        )
