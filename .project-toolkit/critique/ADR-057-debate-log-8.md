# ADR Debate Log 8: Noise-aware agent regression gate

## Summary

- Date: 2026-12-08
- Prior debate log: `ADR-057-debate-log-7.md`
- Scope: [December 8 amendment](../analysis/ADR-057-amendment-2026-12-08-noise-aware-agent-regression.md), its code (`compare_noise_aware`, the routing, the floor ceiling, and the tier checks), and the supersession pointers at ADR-057 lines 437 and 455.
- Panel: full six-seat panel, because the amendment changes executable enforcement.
- Claims ledger: `ADR-057-claims-ledger.md`, section "Amendment 2026-12-08".
- Settled by the owner before the debate: the rule (D10 = A) and 3 runs. Seats could raise defects in the text or code, and could reopen the rule only with new evidence.
- Rounds: 2 of 10 complete.
- Outcome: consensus, 6 Accept in round 2. Closed.
- Final status: accepted (unchanged for ADR-057; the amendment governs the agent non-security regression gate).

## Factual exit gates

| Gate | Result | Evidence |
|---|---|---|
| Claims ledger | VERIFIED | Every repository row was read from the working tree on 2026-12-08. Session rows are marked as evidence outside Git. |
| Documentation accuracy | VERIFIED | Each cited line (case_stats 43, 233, 249, 250, 255; receipt 68, 191, 320, 321; cases 290, 294; ADR-057 437 and 455; ADR-127 192 to 195) holds the cited text. |
| Self-consistency | VERIFIED after round 1 | Round 1 found that item 2 used "required" for two quantities. Item 2 now defines n and `ceil(2n/3)` separately. |
| Refuting seat | VERIFIED | Before the panel, an analyst seat found that a `trust.floor` block that is not an object raised `AttributeError`. Fixed with an `isinstance` guard and 4 tests; a mutation run without the guard fails 4 tests. |

## Round 1

| Seat | Vote | Main findings |
|---|---|---|
| Architect | D&C | P1: supersession not recorded at ADR-057:437, :455, or ADR-127:195; "required" used for two quantities; the floor is unbounded; the holdout trigger is ambiguous; the evidence is outside Git. P2: pair counting, D9 and D10 undefined, a 3 of 3 to 2 of 3 slide is invisible, no ADR-127 alternative. |
| Critic | D&C | P1: unbounded floor; a flaky-baseline case collapse escapes; gains offset losses. P2: ratchet, holdout unenforced, edge-case tests, incomplete Negative consequences. |
| Independent thinker | D&C | P1: plug-in rates make same-agent PASS an upper bound; the production floor is author-set; the catch rates are partly tautological; the holdout cannot be enforced. P2: independence, the fit check is circular. |
| Security | D&C | P1: a PR can drop `"tier": "security"` from `split.json` next to the agent edit and get the lenient gate; the floor is unbounded. P2: NaN and inf tests, baseline floor not compared. |
| Analyst | D&C | P1: "required" mislabeled; flip under-defined; ledger missing rows (5-run figures, r2, floors, case count); `floor_findings` omitted. P2: mean scope, comparison not stated, held-pair omission, misquote, count anchoring. |
| High-level advisor | D&C | P1: Chesterton's Fence on ADR-127 item 7 not addressed; the flake demotion is not justified by a count; the floor is unbounded. P2: holdout criterion, note readers. Lenses: Chesterton FAIL, path dependence PASS, second-system PASS. |

No P0 findings. No Block votes.

## Round 1 resolutions

1. **Floor ceiling (5 seats).** `FLOOR_MAX = 0.1` (`skill_rewrite_receipt.py:68`). A floor outside (0, 0.1] blocks. Tests add 0.11, 0.99, NaN, and inf. A mutation run with `FLOOR_MAX = 1` fails 14 tests. Comparing the candidate floor with the baseline floor is deferred (P2): both are written by the same tool from the same passes.
2. **Tier demotion (security).** `load_cases` keeps the strict gate when the merge base says `"tier": "security"` (`skill_rewrite_cases.py:291`) and blocks a tier value other than `"security"` or absent (`:287`). Tests: a tier drop next to an agent edit still fails the 100% rule; a `"Security"` typo blocks. A mutation run without the override fails 1 test.
3. **Replay sensitivity (independent thinker).** New evidence. A per-case Jeffreys model gives same-agent PASS 61% to 62%, a pooled-class model 86.9% to 87.2%. The Jeffreys model predicts about 13 failures in the 270 stable runs where 0 occurred, so the amendment reports it as a worst case. The fit check now reports 4 of 6 forward pairs, and labels itself as not out of sample. This evidence does not change the rule: the models that fit the data agree with the plug-in figure.
4. **Flake demotion (high-level advisor).** New count: with the 40 percent flake block kept blocking, same-agent PASS is 47.5% and 49.9%. Item 3 cites it.
5. **Chesterton's Fence (high-level advisor, architect).** Item 3 states the purpose of ADR-127 item 7 and that the mean-drop test covers those cases only in aggregate. Item 4 names both superseded sentences of Amendment 2026-11-28. ADR-057 lines 437 and 455 carry a pointer, with no new lines (the file stays at 500).
6. **Text (analyst, architect).** Item 2 defines n and `ceil(2n/3)` separately, states the flip at n = 3, lists `floor_findings`, states that the mean runs over every gated case, and gives `drop > floor + 1e-9`. The misquote is fixed. The case count and floors carry commits. D9 and D10 are defined. Pairs are defined as ordered.
7. **Holdout (architect, independent thinker, critic, high-level advisor).** Item 6 names the passes (the next orchestrator set for PR #7944), the two checks, the owner, and the two outcomes. It states that other agents have no holdout of their own.
8. **Negative consequences (critic, independent thinker, architect).** Added: flaky-baseline collapse, 3 of 3 to 2 of 3 slide, gains offsetting losses, ratchet, independence, ceiling still attested.
9. **Alternatives.** Added the flake-kept variant and an in-place ADR-127 amendment.

Deferred, with reasons:

- **ADR-127 line 195 pointer (architect P1, high-level advisor P1).** ADR-127 governs skills too, and an edit to it needs its own debate log. Item 3 names the superseded line. The PR body flags the pointer as follow-up work.
- **Commit the replay script and aggregates (architect P1).** The aggregates belong to PR #7944 receipts that are not pushed. The ledger marks every session row as outside Git with the producing script.
- **Edge-case unit tests (critic P2-3).** Both sides come from `aggregate_stats` over `tree.gated`, so ids match on the only call path.

## Round 2

| Seat | Vote | Round 1 P1 status | New findings |
|---|---|---|---|
| Architect | Accept | 3 resolved, 2 deferred OK (ADR-127 pointer, evidence outside Git) | P2: ADR-127 has no marker; state the PASS figure as a range. |
| Critic | Accept | Floor resolved; flaky-baseline collapse and gains offset deferred OK (in Negative) | P2: the 0.1 ceiling assumes about 35 cases; the message does not name the ceiling as the cause. |
| Independent thinker | Accept | 3 resolved, holdout deferred OK | P2: the joint pass rate of the two holdout checks is about 76%; "next set" is ambiguous; report all 12 ordered pairs. Note: the pooled-class model leans optimistic. |
| Security | Accept | Tier demotion resolved; floor deferred OK (residual up to 0.1) | P2: a tier drop in a PR that gates nothing, followed by an agent edit in a later PR, is not flagged. |
| Analyst | Accept | All 4 resolved (ledger rows with caveat) | P2: fill the log placeholders; "named r3" should name the `shipped` row; ADR-127 pointer in the PR body. |
| High-level advisor | Accept | 3 resolved, ADR-127 pointer deferred OK | P2: no numeric revert trigger; fill the placeholders. Lenses: all PASS. |

## Round 2 resolutions (P2, after the vote)

1. Placeholders filled.
2. Item 6 names the cutoff (the first passes bought after the merge, not `50d3bb4824` or `aa8d78c8d4`) and states the joint pass rate of about 76%.
3. The fit check reports all 12 ordered pairs: 10 of 12 PASS.
4. The header names the `shipped` replay row.
5. Negative consequences add the 0.1 ceiling on small corpora.

Not changed, recorded for the owner:

- A two-PR tier drop (security P2). `load_cases` runs only for a gated subject, so a PR that only edits `split.json` is not checked. Blocking a tier drop in every PR needs a new check outside this gate.
- A numeric revert trigger for the holdout (high-level advisor P2). Item 6 leaves the decision with the owner, as D10 states.
- The PR body flags the ADR-127 line 195 pointer as follow-up.

## PR #8087 review follow-up (2026-12-09)

CodeRabbit identified that a gated change could remove the security tier while its strict comparison passed. `load_cases` now rejects bundled tier removal at lines 294-296 and retains strict scoring. The separate-PR rule in the amendment is enforced for gated changes. The end-to-end test covers both an otherwise passing strict comparison and a strict scoring failure. A tier-only PR remains subject to normal repository review.
