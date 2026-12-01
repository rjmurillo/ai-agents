# ADR Debate Log: mark one historical citation in ADR-098

## Summary

- **Rounds**: 1 of 10
- **Prior debate log**: `.project-toolkit/critique/ADR-098-agent-system-citation-reanchor-2026-12-01-debate-log.md`
- **Outcome**: Consensus. The architect returned PASS and the critic returned WARN for a note outside this edit.
- **Final Status**: ADR-098 stays accepted. No decision, status, or date changes.
- **Scope**: one HTML comment appended to ADR-098 line 63.
- **Panel**: reduced panel, architect and critic. The comment changes no rendered text.
- **Why the edit**: the first debate changed a number on line 66. After that, the Citation Freshness (added lines) gate counted the whole paragraph as changed. It then flagged `templates/agents/pr-comment-responder.shared.md:216` as "cited file not tracked at HEAD".
- **Base**: `a17f747a8`.

## Round 1

### Key Issues Addressed

- Commit 593416914 (#7169, 2026-11-09) removed `templates/agents/pr-comment-responder.shared.md`. The removal predates PR 7965, so the dead citation is not a regression from this branch.
- The file is gone, not renamed. The quote now lives at `src/claude/skills/pr-comment-responder/references/coordinator-detail.md:23`.
- Re-pointing to that file would change what the record claims. ADR-098 quotes the file as it stood on 2026-08-20, so the honest fix is the marker.
- The marker form matches ADR-102 lines 326 and 328, and ADR-097 line 397. The gate requires `ignore -- <reason>`, and the new comment has both.

### Major Changes Made

- ADR-098 line 63 ends with `<!-- citation-freshness: ignore -- historical: ... -->`. It names the removing PR and the date.

### Agent Positions

| Agent | Position |
|-------|----------|
| architect | PASS. The removal predates the branch, the comment changes no decision or rendered text, and the form matches the other ADRs. |
| critic | WARN. The marker is the honest fix for line 63. Line 61 cites `.claude/agents/pr-comment-responder.md:81`, which is also gone, and the paragraph stays inconsistent. |

### Findings outside this edit

- ADR-098 line 61 cites a removed file. The gate does not flag it, because the line is unchanged. This edit leaves it alone.
- The first debate flagged `:862` and `:1047` on line 66 as citations that were stale before PR 7965.

### Next Steps

- Commit the comment with this log.
- Flag lines 61, `:862`, and `:1047` for the ADR owner in the PR report.
