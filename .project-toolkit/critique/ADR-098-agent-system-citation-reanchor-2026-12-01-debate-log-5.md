# ADR Debate Log: ADR-098 citation set after the skillbook section removal

## Summary

- **Rounds**: 1 of 10
- **Prior debate log**: [`ADR-098-agent-system-citation-reanchor-2026-12-01-debate-log-4.md`](ADR-098-agent-system-citation-reanchor-2026-12-01-debate-log-4.md)
- **Outcome**: Consensus after round 1 fixes. The architect returned WARN and the critic returned READY. The fixes answer each in-scope finding.
- **Final Status**: ADR-098 stays accepted. No decision, status, or date changes.
- **Scope**: [ADR-098](../architecture/ADR-098-agent-role-metadata-replaces-tier-hierarchy.md) line 66 only, the citation set into [`.agents/AGENT-SYSTEM.md`](../../.agents/AGENT-SYSTEM.md).
- **Panel**: reduced panel, architect and critic. The edit changes line numbers only. It adds no executable enforcement and no rule that a gate reads.
- **Why**: PR #7962 deleted the skillbook agent. This change removes the stale `#### skillbook` section and other skillbook lines from [`.agents/AGENT-SYSTEM.md`](../../.agents/AGENT-SYSTEM.md). The removal moves the text that ADR-098 line 66 cites, and the pre-PR `Citation Freshness (reverse pass)` gate failed on `:1311`.
- **Base**: `a17f747a87` (2026-12-01) for the review. The branch then merged `b01fcad550` (PR #7965, 2026-12-01).

## Round 1

### Key Issues Addressed

- The old set `:862`, `:1047`, `:1311` was stale at the base. Lines 862 and 1047 were blank, and line 1311 was the heading `#### Execution Steps`. At the base the cited passages were at lines 832, 1017, and 1283.
- ADR-098 near line 298 names the three passages: the `**Reference**:` note, the `**Note**: Orchestrator executes each consultation and aggregates` line, and the `The orchestrator manages all parallel execution coordination` sentence.
- Against base `a17f747a87`, those passages moved to lines 796, 981, and 1247 of [`.agents/AGENT-SYSTEM.md`](../../.agents/AGENT-SYSTEM.md). Both reviewers checked each line.
- PR #7965 then merged and set line 66 to `:728`, `:912`, and `:1178`. After the merge, the skillbook section removal moves the same three passages up 36 lines, to 692, 876, and 1142. The passages and the claim do not change.
- The architect found that the first draft wrote retrospective `**Delegates To**` as the `memory` skill. Line 154 of [`templates/agents/retrospective.shared.md`](../../templates/agents/retrospective.shared.md) says retrospective cannot delegate and returns batches to the orchestrator. The line now reads "None (returns to orchestrator, which persists through the `memory` skill)". The section 3.6 flowchart now shows the orchestrator step.

### Major Changes Made

- ADR-098 line 66 cites `:692`, `:876`, and `:1142`.
- No decision text, status, date, or rendered sentence changes.

### Agent Positions

| Agent | Position |
|-------|----------|
| architect | WARN. Anchors 796, 981, and 1247 match. The old anchors were stale at the base. Fix the retrospective `Delegates To` line and the flowchart edge so they show the orchestrator step. Optional: cite by quoted phrase, not line number. |
| critic | READY. No skillbook reference remains in [`.agents/AGENT-SYSTEM.md`](../../.agents/AGENT-SYSTEM.md). The anchors hold the passages. No out-of-scope change. No prohibited dashes in added lines. |

### Findings outside this edit

- Declined: cite by quoted phrase, not line number. That changes the citation style of the ADR, which is outside this change.
- ADR-098 near line 298 names `../../src/claude/orchestrator.md`. Line 692 of [`.agents/AGENT-SYSTEM.md`](../../.agents/AGENT-SYSTEM.md) names `../../src/claude/agents/orchestrator.md`. This mismatch was in the ADR before this change.
- [`templates/agents/retrospective.shared.md`](../../templates/agents/retrospective.shared.md) lines 45, 75, and 138 still use the word "Skillbook" for the store of learnings. This edit leaves them alone.

### Next Steps

- Commit the citation set with this log.
- Done: PR #7965 merged first. This branch merged main and computed the anchors again.
