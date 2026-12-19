# ADR-072 debate log 4 for manifest validation

Claims ledger [ADR-072-claims-ledger-4.md](ADR-072-claims-ledger-4.md). Both reviewers received it before voting.

## Summary

The [third debate](ADR-072-debate-log-3.md) closed by consensus. On 2026-12-17 the architect and critic reached consensus in round 2 of 10 on the prose in Decision 3. ADR-072 remains accepted. Implementation remains open. No executable rule or install behavior changed.

## Phase 0 related work

Issue #1773 documented bundling. Issue #1774 proposed the partition. Issue #5669 covered readiness and excluded implementation. The issue search on 2026-12-17 found no open match for ADR-072. PR #8151 keeps the full plugin as the default.

## Round 1 Summary

The local R2 check on `0541bb6328` (2026-12-17) interpreted a statement about one permitted key as a list of all permitted keys. It reported 13 omissions. The revision separates acceptance of the key from validation of its value.

The architect found a P1 outside the two original claims. A nested Claude manifest can trigger the forbidden-key check. The panel stopped before voting. No verified claim failed.

## Round 2 Summary

### Key Issues Addressed

The panel checked the revised text at `80e3b24e8a` (2026-12-17) with the saved edits in the ledger. The function `_is_repo_marketplace_manifest` compares the final components of the resolved path. The nested example in Decision 3 reproduces the restriction. That resolves the P1.

The local R2 check reproduced the original finding and returned none on the revision. The independent behavior review passed. All 16 dependency tests and 22 further cases passed. Ten comparisons between decisions and five with consequences found no conflict. The analyst verified all three claims. The index matched 131 records. Neither seat found a new defect in the revised ADR.

### Agent Positions

| Agent | Position | Evidence and dissent |
|---|---|---|
| Architect | Accept | The dependency checks and seven path probes support the correction. Compatibility remains a constraint on the design. |
| Critic | Disagree-and-Commit | Six path probes support the correction. The closed tracker and unverified runtime guarantees can still mislead implementers. The critic accepted their deferral. |

### Deferred Findings

Both seats retained the five findings from debate 3. The positions in the table refer to that debate. Line references apply to the reviewed ADR on 2026-12-17.

| Priority | Finding | Reviewers | Reason to defer | Reopen |
|---|---|---|---|---|
| P1 | ADR-072 implementation tracker, lines 25 to 26, 401 to 408 and 500. Closed #5669 excludes implementation. | Both | The correction schedules no milestone. Implementation needs separate tracking. | Before M1 planning or at the next tracker edit. |
| P1 | Plugin inventory, hooks and generator inputs, lines 139 to 142, 165 to 173, 205 to 216, 225 to 241 and 370 to 373. Recount plugin roots, Claude hooks and manual agents. Check Cursor rules, ADR-109 templates and ADR-115 Codex constraints. | Both | The historical counts apply to `c04f8a1ee6` (2026-09-11). Current emitter sizing needs a fresh inventory. | Before sizing M1 to M3 or at the next baseline revision. |
| P1 | Governance citations, lines 57, 81 to 82, 124 to 128 and 587. Pin AGENTS.md, ADR-073 and ADR-045. Check ADR-036 or ADR-109 for generation in place of ADR-002. | Both | The correction relies on historical source evidence and does not depend on that generation reference. | Next ADR-072 governance or reference update. |
| P1 | Review history and M5 migration route, lines 21, 41 to 42 and 459 to 461. Date the rounds and point to Reversibility lines 553 to 561. | Architect P1, critic P2 | The evidence for round 4 and route 1 remains available. The correction changes neither status nor route. | Next status review or M5 migration design. |
| P1 | Runtime guarantees, lines 285 to 290, 525 to 541 and 553 to 561. Verify missing dependency failure and install under each alias. | Critic P1, architect question | The first debate supports successful resolution and schema checks only. The citation requires neither runtime guarantee. | At M4 dependency verification and before M5 alias rollout. |

### Residual findings

At the next history edit, check the Decision Drivers heading, original v0.4.0 target and existing link in ADR-045. Keep the M4 name safety and keyword questions from the first debate. Include the correction in the PR #8151 description.

At the next validator edit, check the comment above the forbidden keys in `build/scripts/validate_plugin_manifests.py`. Its description of other roots misses the nested case. Issue #2205 concerns missing hook files and cannot establish how a missing dependency fails.

## Strategic review

The correction preserves the existing guard and changes no investment or milestone. The M5 migration remains reversible under the conditions in the record. Reopen the five findings at the triggers above before relying on them for implementation.

**Overall Strategic Assessment** APPROVED for the correction, with concerns for implementation.

The second round took 659 seconds from the documentation scan through consensus on 2026-12-17, including coordination. Model cost and writer correction time were unavailable. No live host evaluation ran.
