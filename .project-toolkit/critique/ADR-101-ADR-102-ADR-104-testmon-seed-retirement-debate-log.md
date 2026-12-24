# ADR Debate Log: ADR-104 Amendment 2026-12-24, retire the hosted testmon seed

## Summary

- **Rounds**: 2 of 10
- **Outcome**: Consensus, 6 of 6 Accept
- **Final Status**: ADR-104 stays accepted; ADR-101 and ADR-102 unchanged
- **Scope**: `ADR-104-gate-tier-placement-and-budgets.md`, the amendment and the text it retires. In `ADR-101-enforcement-planes.md` (line 160) and `ADR-102-session-qa-binding-field-precedence.md` (lines 112, 221, 356) only line-number citations moved.
- **Panel**: full panel, six separate agents with read-only briefs, 2026-12-24
- **Claims ledger**: `.project-toolkit/critique/ADR-104-testmon-seed-retirement-claims-ledger.md`

Related work: issue #7833 (this review), #7799 (the 2 s assert), #8352 (the `IndexError` fix), #7777 (removed pre-push pytest).

## Round 1

| Agent | Vote | Findings |
|-------|------|----------|
| architect | Disagree-and-Commit | P1: the amendment misquotes the 2026-11-26 trigger, which also names `git_hook_policy.py pytest`. P2: thin evidence for local testmon, no next review, unproven cause for the lower rate |
| critic | Accept | P2: the second criterion of #7833 is met only for the seed; the 2026-12-15 use was a measurement; a container cannot finish the build; stale parenthetical at line 746 |
| independent-thinker | Disagree-and-Commit | P1: same misquote. P2: transcripts searched are named too broadly, container clamp not admitted, nightly schedule missing from the options |
| security | Accept | No gate, permission or trust boundary gets weaker. P2: stale row in SPEC-5232; the build budget has no upper bound |
| analyst | Disagree-and-Commit | P1: the build path omits the 150 s container clamp. P2: cause claim, one contradiction, the 2026-12-15 use |
| high-level-advisor | Block | P1: same misquote. P1: the delegation it cites is not in #7833. P2: weak use evidence, no trigger for the kept command, criterion not declared, revert path incomplete |

## Resolution

- The trigger is quoted in full. The amendment applies it to the seed and overrides it for the command, with the reason.
- The authority line says the delegation is in the owner's work order, which is outside the repository.
- The 2026-12-15 use is called a measurement that stopped at the 180 s budget (ledger row 15).
- A new Re-evaluation Trigger names the event that removes local testmon.
- Consequences states the unmet part of #7833's second criterion and the container clamp. The runtime messages state the clamp too.
- The cause claim, the contradiction, the nightly option, the search scope, the revert path, line 746 and the SPEC-5232 row are fixed.
- Not adopted in round 1, adopted later (see After round 2): an upper bound on the build budget. The seat found that it bypasses no gate, and the caller sets it for a local run only.

## Round 2

| Agent | Vote |
|-------|------|
| architect | Accept |
| critic | Accept (round 1 vote; its P2 findings are applied) |
| independent-thinker | Accept |
| security | Accept (round 1 vote; its stale-row finding is applied) |
| analyst | Accept |
| high-level-advisor | Accept |

No P0 or P1 remains.

## After round 2

The ADR size gate caps ADR-104 at its current step (1000 lines). The table, the
use evidence and the options moved, unchanged in substance, to
`.project-toolkit/analysis/testmon-seed-review-2026-12-24.md`. The ADR keeps the
decision, the override, the reasons and the consequences. No decision changed.

A later spec review found that the Consequences named one job outside `test-result`
that can fail alone. The ADR now names more of them and says it narrows the second
criterion of issue #7833 to the seed. The architect and correctness reviews then
asked for two facts: the amendment supersedes a clause of Binding Change 3, and a
build over an existing database refreshes its lane copies. No decision changed.

A later review fix added the upper bound that round 1 did not adopt.
`_testmon_build_budget` in `scripts/validation/git_hook_policy.py` accepts whole
seconds from 1 to 86400 (one day). No decision changed.

## Strategic checks

- Chesterton's Fence: PASS. The seed served the pre-push pytest step, which was removed on 2026-11-26.
- Path Dependence: PASS. One `git revert` restores the code; no data migrates.
- Core vs Context: PASS. The change removes custom infrastructure and adds one variable.
- Second-System Effect: PASS. Nothing replaces the seed.

## Decision

Accepted. Retire the hosted seed; keep on-demand `git_hook_policy.py pytest`.
