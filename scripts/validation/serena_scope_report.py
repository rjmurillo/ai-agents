"""Report types and bounded text output for the Serena memory scope advisory.

``check_serena_memory_worktree_scope`` scans; this module holds what a scan
found and renders it. The text names a few worktrees and a few paths in each,
then exact remainders, so the advisory cannot bury a blocking gate's message in
the same log (issue #7810).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from itertools import groupby
from operator import attrgetter

_MAX_NAMED_WORKTREES = 5
_MAX_NAMED_PATHS = 3

ISSUE_CITATION = "issue #5061 (Serena write_memory can land in the wrong git worktree)"


@dataclass(frozen=True, slots=True)
class StrayMemoryFinding:
    """One untracked memory file found in a worktree other than the caller's."""

    worktree: str
    relpath: str


@dataclass
class ScopeReport:
    """What one scan found. ``other_worktrees_examined`` distinguishes a clean
    run (checked N sibling worktrees, found nothing) from a single-worktree
    repository (nothing to check at all).
    """

    current_worktree: str
    other_worktrees_examined: int = 0
    findings: list[StrayMemoryFinding] = field(default_factory=list)
    worktree_listing_failed: bool = False
    stale_worktree_entries: int = 0
    unreadable_worktrees: int = 0
    mutation_scratch_worktrees: int = 0

    @property
    def has_findings(self) -> bool:
        """True when at least one sibling worktree carries a stray memory file."""
        return bool(self.findings)


def _finding_lines(findings: list[StrayMemoryFinding]) -> list[str]:
    """Return one line per named worktree, then one line for the rest.

    ``build_scope_report`` appends each worktree's findings together, so
    adjacent grouping is complete.
    """
    groups = [
        (worktree, [finding.relpath for finding in group])
        for worktree, group in groupby(findings, key=attrgetter("worktree"))
    ]
    lines: list[str] = []
    for worktree, paths in groups[:_MAX_NAMED_WORKTREES]:
        named = ", ".join(paths[:_MAX_NAMED_PATHS])
        hidden = len(paths) - _MAX_NAMED_PATHS
        lines.append(f"  {worktree}: {named}" + (f", ... and {hidden} more" if hidden > 0 else ""))

    rest = groups[_MAX_NAMED_WORKTREES:]
    if rest:
        files = sum(len(paths) for _, paths in rest)
        lines.append(f"  ... and {len(rest)} more worktree(s) with {files} file(s)")
    return lines


def format_report(report: ScopeReport) -> str:
    """Render the bounded human-readable report. Always names the examined count."""
    lines: list[str] = []

    if report.worktree_listing_failed:
        return "serena-memory-worktree-scope: git worktree list failed; nothing was examined"

    if report.findings:
        lines.append(
            f"serena-memory-worktree-scope: {len(report.findings)} untracked memory "
            f"file(s) found in a sibling worktree, against {ISSUE_CITATION} "
            "(--json lists every file):"
        )
        lines.extend(_finding_lines(report.findings))
        lines.append(
            "  Likely cause: Serena's MCP server resolved its project root to that "
            "worktree when this session's write_memory call landed there instead of "
            f"here ({report.current_worktree}). Verify by hand: move the file into "
            "the worktree that should own it, or delete it if it duplicates a memory "
            "already written correctly."
        )

    if report.unreadable_worktrees:
        lines.append(
            f"serena-memory-worktree-scope: {report.unreadable_worktrees} sibling "
            "worktree(s) could not be read and were skipped."
        )

    skipped = f"{report.stale_worktree_entries} stale entr(y/ies) skipped"
    if report.mutation_scratch_worktrees:
        skipped += f", {report.mutation_scratch_worktrees} mutation scratch worktree(s) skipped"
    lines.append(
        f"serena-memory-worktree-scope: {len(report.findings)} finding(s) across "
        f"{report.other_worktrees_examined} sibling worktree(s) examined ({skipped})."
    )
    return "\n".join(lines)
