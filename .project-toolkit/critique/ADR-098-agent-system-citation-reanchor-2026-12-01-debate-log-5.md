# ADR Debate Log: re-anchor three ADR-098 citations of AGENT-SYSTEM delegation prose

## Summary

- **Rounds**: 1 of 10
- **Prior debate log**: `ADR-098-agent-system-citation-reanchor-2026-12-01-debate-log-4.md`, closed on `origin/main` at `b01fcad55`
- **Outcome**: Consensus. The architect returned PASS. The critic returned WARN because the log did not exist yet. This file closes that gap.
- **Final Status**: ADR-098 stays accepted. No decision, status, or date changes.
- **Scope**: three numbers on ADR-098 line 66. `.agents/AGENT-SYSTEM.md:728`, `:912` and `:1178` become `:692`, `:876` and `:1142`.
- **Panel**: reduced panel, architect and critic. The edit changes line numbers only and no gate logic.
- **Why the edit**: the negotiation agent removal PR (Refs D4) deletes the leftover `#### skillbook` section, 36 lines, from `.agents/AGENT-SYSTEM.md` at base line 614. The three cited lines sit below it. The Citation Freshness (reverse pass) gate flagged each old number and suggested the new one.
- **Base**: `b01fcad55`.

## Round 1

### Key Issues Addressed

- Each old line at `origin/main` and its new line in the working file hold identical text. Both reviewers compared the full lines.
- The shift is 36 lines for all three. `git diff origin/main -U0 -- .agents/AGENT-SYSTEM.md` shows one deletion hunk, `@@ -614,36 +613,0 @@`, above all three lines. The file goes from 1765 to 1728 lines. The extra line comes from a one-line removal at line 1616, below the cited lines.
- The three lines still carry the delegation claim the ADR sentence cites. Line 692 names the orchestrator as the coordinator of delegation. Lines 876 and 1142 say subagents cannot delegate to each other.
- `git diff --stat` shows one file, one insertion, one deletion. Frontmatter and decision text are unchanged.
- No other ADR under `.project-toolkit/architecture` cites a line of `.agents/AGENT-SYSTEM.md`.

### Major Changes Made

- ADR-098 line 66: `:728`, `:912`, `:1178` become `:692`, `:876`, `:1142`. Line 305 keeps `:862`, `:1047` and `:1311`, because it names those numbers as past stale citations.

### Agent Positions

| Agent | Position |
|-------|----------|
| architect | PASS. All three mappings are exact, the claim holds, and the edit changes only numbers. |
| critic | WARN. The numbers are correct. A number-only body edit is not frontmatter-only, so a staged debate log is required and none existed. This file is that log. |

### Findings outside this edit

- ADR-098 line 297 names `../../src/claude/orchestrator.md`. The text at `.agents/AGENT-SYSTEM.md:692` reads `../../src/claude/agents/orchestrator.md`. This predates the edit and stays unchanged.
- The ADR-098 list of 14 templates with no constraint line includes `negotiation`, which this PR removes. The ADR records a past state, so the list stays. The list still names `debug`, `janitor` and `quality-auditor`, which earlier PRs removed.
- Line-number citations go stale again on any later edit above line 692. Issue #1769 tracks the relocation.

### Next Steps

- Commit the three-number edit with this log.
- Report the out-of-scope findings in the PR body.
