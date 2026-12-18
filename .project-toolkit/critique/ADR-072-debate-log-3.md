# ADR-072 debate log 3 for the packaging references

Claims ledger [ADR-072-claims-ledger-3.md](ADR-072-claims-ledger-3.md). Both reviewers received it before review.

## Summary

The [previous debate](ADR-072-debate-log-2.md) closed by consensus. This debate reached consensus in round 1 of 10 on 2026-12-17. ADR-072 stays accepted and unimplemented. The reduced panel reviewed prose. No executable rule, gate, milestone or installation changed.

## Phase 0 related work

Issue #1774 proposed the partition. Issue #5669 covered the decision. PR #8151 keeps the full plugin as the default install. The issue search found no open ADR-072 match on 2026-12-17.

## Round 1 Summary

### Key Issues Addressed

Decision 4 and References now distinguish the ADR-064 snapshot at `2638cc2d8e` (2026-12-15) from its amendment. This resolves A1 from [ADR-064 debate 5](ADR-064-debate-log-5.md). The measured optional packs and the target with required dependencies remain distinct.

The consistency check found conflicting summaries of dependency validation and manual guides. The correction describes the patterns that the validator rejects. Marketplace membership remains M4 work. The historical generator selected directories. The manual guides lay outside its source tree. Decision 5 preserves those guides.

An earlier panel stopped before the vote because the record called ADR-107 proposed. The correction cites acceptance at `67899d52d4` (2026-11-25). No vote carried over.

### Verification

At the saved ADR blob `5601831f5b6b47daddcb47e0d492c4c1fcc4810e` on 2026-12-17, the scoped documentation check and independent behavioral review passed. The validator rejected `cap-b@1.2.3` and accepted `cap-b=1.2.3`. All 16 selected dependency tests passed. The index check covered 131 records.

All ten decision pairs and five comparisons with Consequences agreed on 2026-12-17. An independent analyst found no contradiction in the 12 ledger rows. The review verified attribution of earlier host observations. It did not repeat the host experiments.

### Major Changes Made

Both reviewers used the seven Zimmermann questions. They agreed that install compatibility and source ownership justify a record. The alternatives cover the source and distribution choices. Demand remains unmeasured. Both reviewers gave priority to compatibility and guide preservation. They found no need to split the decision. Validation has limits, rollback has costs, and M4 and M5 require direct checks.

The panel retained the saved text. It used the higher priority on disputed findings. No P0 or new P1 applied to the correction.

### Deferred Findings

The five P1 groups below predate this correction. Line numbers refer to the reviewed blob on 2026-12-17.

| Priority | Finding | Reviewers | Reason to defer | Reopen |
|---|---|---|---|---|
| P1 | ADR-072 implementation tracker, lines 25 to 26, 401 to 408 and 500. Closed #5669 excludes implementation. | Both | The correction schedules no milestone. Implementation needs separate tracking. | Before M1 planning or at the next tracker edit. |
| P1 | Plugin inventory, hooks and generator inputs, lines 139 to 142, 165 to 173, 205 to 216, 225 to 241 and 370 to 373. Recount plugin roots, Claude hooks and manual agents. Check Cursor rules, ADR-109 templates and ADR-115 Codex constraints. | Both | The historical counts apply to `c04f8a1ee6` (2026-09-11). Current emitter sizing needs a fresh inventory. | Before sizing M1 to M3 or at the next baseline revision. |
| P1 | Governance citations, lines 57, 81 to 82, 124 to 128 and 587. Pin AGENTS.md, ADR-073 and ADR-045. Check ADR-036 or ADR-109 for generation in place of ADR-002. | Both | The correction relies on historical source evidence and does not depend on that generation reference. | Next ADR-072 governance or reference update. |
| P1 | Review history and M5 migration route, lines 21, 41 to 42 and 459 to 461. Date the rounds and point to Reversibility lines 553 to 561. | Architect P1, critic P2 | The evidence for round 4 and route 1 remains available. The correction changes neither status nor route. | Next status review or M5 migration design. |
| P1 | Runtime guarantees, lines 285 to 290, 525 to 541 and 553 to 561. Verify missing dependency failure and install under each alias. | Critic P1, architect question | The first debate supports successful resolution and schema checks only. The citation requires neither runtime guarantee. | At M4 dependency verification and before M5 alias rollout. |

### Agent Positions

Both seats compared the saved inputs again at convergence. The final votes cover the same text.

| Agent | Position | Notes |
|---|---|---|
| Architect | Accept | ADR-115 supports manual guide preservation. All deferrals have reasons and triggers. |
| Critic | Disagree-and-Commit | Supports the correction. Objects to retaining the closed tracker and unverified runtime guarantees because they can mislead implementers. Accepts the recorded deferrals. |

## Residual P2 Findings

At the next history edit, check the missing Decision Drivers heading, the original v0.4.0 target and the link already in ADR-045. Update the PR #8151 summary at submission to cover the full correction.

The earlier long line, ambiguous pipeline and sole-match claim are gone. The record distinguishes the decision date from the correction date. Present tense at an explicit snapshot remains an editorial choice. The first debate retains M4 name safety, keyword visibility and keyword production.

## Strategic review

The correction is reversible. It preserves the M5 migration and revalidation conditions. It adds no system or dependency. Before implementation, reopen the five findings above at their stated triggers.

**Overall Strategic Assessment** APPROVED for the correction, with concerns for implementation.

The panel took 346 seconds on 2026-12-17, including coordination. Model cost and writer correction time were unavailable.
