# ADR Debate Log: re-anchor the ADR-098 citation of AGENT-SYSTEM Execution Steps

## Summary

- **Rounds**: 1 of 10
- **Prior debate log**: none for this edit
- **Outcome**: Consensus. Both reviewers found the edit mechanically correct and returned WARN for out-of-scope notes.
- **Final Status**: ADR-098 stays accepted. No decision, status, or date changes.
- **Scope**: one number on ADR-098 line 66. `.agents/AGENT-SYSTEM.md:1311` becomes `:1206`.
- **Panel**: reduced panel, architect and critic. The edit changes a line number only and no gate logic.
- **Why the edit**: PR 7965 removes catalog sections from `.agents/AGENT-SYSTEM.md`. The `#### Execution Steps` heading moved from base line 1311 to line 1206. The Citation Freshness (reverse pass) gate flagged the old number and suggested `:1206`.
- **Base**: `a17f747a8`.

## Round 1

### Key Issues Addressed

- Base line 1311 and HEAD line 1206 are the same heading, `#### Execution Steps`. It occurs once in each file, so the mapping is unambiguous.
- The shift of 105 lines matches the other moved citations: base 1283 is HEAD 1178, base 1048 is HEAD 943, base 832 is HEAD 728.
- `git diff --cached --stat` shows one file, one insertion, one deletion.
- No other ADR under `.project-toolkit/architecture` cites a line of `.agents/AGENT-SYSTEM.md`. The critic grepped `AGENT-SYSTEM.md:` and found only ADR-098 line 66.

### Major Changes Made

- ADR-098 line 66: `:1311` becomes `:1206`. Line 305 keeps `:1311`, because it names the old number as a past stale citation.

### Agent Positions

| Agent | Position |
|-------|----------|
| architect | WARN. The edit is mechanically correct and changes only a number. The heading carries no delegation claim, so the nearest claim is at HEAD line 1178. |
| critic | WARN. The edit is correct and does not weaken the decision. A debate log is required, because a number-only body edit is not frontmatter-only. |

### Findings outside this edit

- Both reviewers found that `:862` and `:1047` on line 66 pointed at blank lines at base, before PR 7965. At HEAD they point at `**Phase 4: Plan Review**` and `#### HANDOFF.md Structure`. Neither line carries delegation prose.
- The delegation statements sit at HEAD lines 728, 912, 943, and 1178.
- The reverse-pass gate skips blank lines, so it never flagged the two citations. This edit does not change them. They are a separate fix, flagged here and left for the ADR owner.

### Next Steps

- Commit the one-number edit with this log.
- Flag the stale `:862` and `:1047` citations in the PR report.
