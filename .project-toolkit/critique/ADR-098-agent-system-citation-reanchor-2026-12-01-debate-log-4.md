# ADR Debate Log: ADR-098 citation set after the AGENT-SYSTEM edits

## Summary

- **Rounds**: 1 of 10
- **Prior debate log**: `.project-toolkit/critique/ADR-098-agent-system-citation-reanchor-2026-12-01-debate-log-3.md`
- **Outcome**: Consensus after round 1 fixes. Both reviewers returned WARN, and the fixes answer each finding.
- **Final Status**: ADR-098 stays accepted. No decision, status, or date changes.
- **Scope**: the whole ADR-098 change in PR 7965: the line 66 citation set and the two `citation-freshness: ignore` comments on lines 61 and 63.
- **Panel**: reduced panel, architect and critic. This is the panel the prior log carried over.
- **Why**: a review of the delta found that the line 66 edit satisfied the Citation Freshness gate but not the claim. The cited lines were headings.
- **Base**: `a17f747a8`.

## Round 1

### Key Issues Addressed

- The old set `:862`, `:1047`, `:1311` was stale at the merge base. Lines 862 and 1047 were blank there, and line 1311 was a heading.
- The ADR claims that surviving prose in `.agents/AGENT-SYSTEM.md` describes delegation as one-level-deep through the orchestrator.
- The ADR text near line 300 names three places: the `**Reference**:` note, the `**Note**: Orchestrator executes each consultation and aggregates` line, and the `The orchestrator manages all parallel execution coordination` sentence.
- At HEAD those are lines 728, 912, and 1178 of `.agents/AGENT-SYSTEM.md`. A first set used `:943` for the middle place. Both reviewers found that `:943` says only "Orchestrator coordinates all delegation", and that `:912` is the line the ADR describes.
- The critic found that the line numbers `:81` and `:216` did not hold the quoted text even when the ADR was written. The comment wording changes from "quotes the file as it stood" to "cites it as written on 2026-08-20". The comment on line 63 adds where the quoted text lives now: `src/claude/skills/pr-comment-responder/references/coordinator-detail.md:23`.

### Major Changes Made

- ADR-098 line 66 cites `:728`, `:912`, and `:1178`.
- The two comments name #7169 (2026-11-09) as the removal and give the accurate reason.
- No decision text, status, date, or rendered sentence changes.

### Agent Positions

| Agent | Position |
|-------|----------|
| architect | WARN. Lines 728 and 1178 match. Use `:912` and not `:943`, because the ADR text near line 300 names line 912. The removal in #7169 predates the branch. |
| critic | WARN. The numbers are right once `:943` becomes `:912`. The comments should not say the numbers held the quote when the ADR was written. The quoted wording survives in the pr-comment-responder skill reference. |

### Findings outside this edit

- `.agents/AGENT-SYSTEM.md:39` says 20 specialized agents. It was stale at the merge base. This edit leaves it alone.

### Next Steps

- Commit the citation set and the comment wording with this log. This log covers the line 61 comment that the third log carried over.
