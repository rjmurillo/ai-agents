# ADR Debate Log 9: Noise-aware regression gate for skills

## Summary

- Date: 2026-12-12
- Prior debate log: `ADR-057-debate-log-8.md`
- Scope: [December 12 amendment](../analysis/ADR-057-amendment-2026-12-12-noise-aware-skill-regression.md), its code (routing for skills, the security tier for skill trees, strict scoring for skills), the supersession pointers at ADR-057 lines 437, 455, and 497, the forward pointers and citation fixes in the [December 8 amendment](../analysis/ADR-057-amendment-2026-12-08-noise-aware-agent-regression.md), and the cross-reference at ADR-127 decision 7 item 7.
- Also in scope: ADR-131 line 189, a line-number-only move of one citation (`skill_rewrite_receipt.py:303-304` to `:306-307`): this diff shifted it by 2 lines, and /review round 2 found it was already 1 line early at the merge base, found by `citation_reverse_pass.py`. The analyst seat had it in scope. No seat raised a finding on it.
- Panel: full six-seat panel, because the amendment changes executable enforcement.
- Settled by the owner before the debate: D19 = Option A (#7581, 2026-12-12). Seats could raise defects in the text or code, and could reopen the rule only with new evidence.
- Rounds: 2 of 10 complete.
- Outcome: consensus, 6 Accept in round 2. Closed. No seat raised a blocking objection against D19 Option A.

## Factual exit gates

| Gate | Result | Evidence |
|---|---|---|
| Pass data | VERIFIED | Two seats recomputed the table from the four `ship` aggregates at `05329c86ea` with the repository functions. Every row matches: 27 gated cases, no tier, mean drops -0.0247, -0.0741, -0.0617. |
| Replay | VERIFIED | `check_skill_rewrite_evidence.py --base-ref eba021eb92` at `05329c86ea` with the changed scripts: one finding (the cap). With the unchanged scripts: the cap plus item 7 on `verdict-RC-4`. |
| Documentation accuracy | VERIFIED after round 1 | Round 1 found ADR-127 line 195 cited for the item 7 rule (it is line 197) and December 8 code citations shifted by this diff. Both fixed; seats spot-checked the new lines. |
| Tests | VERIFIED | `tests/validation/test_skill_noise_aware_gate.py` passes 25 tests. `tests/validation` and `tests/skills/skillopt` pass. |

## Round 1

| Seat | Vote | Main findings |
|---|---|---|
| Architect | D&C | P1: no forward pointer in the December 8 record; ADR-127 line 195 is the wrong line for item 7; this diff shifts December 8 code citations. P2: cite the routing as a range; add a review trigger. |
| Critic | D&C | P1: the "fewer than 10 gated cases" bullet names the wrong count; m below 10 sel cases makes the floor at least 1/m, above `FLOOR_MAX`, and `pr` is there now (m = 8, floor 0.129). P2: replay not checkable; test gaps (tier at the head, owner decision with a mean drop); no skill tree carries the tier today. |
| Independent thinker | D&C | P1: "does not let a real regression through" overclaims; the "only way" claim omits a reset to the `candidate-2` tree. P2: ADR-127 cite; security-tier tightening is wider than D19; "no new replay" contradicts the replay. |
| Security | D&C | P1: the author's tool sets the floor and the `ship` floor equals `FLOOR_MAX`. P2: two-PR tier drop; a missing `trust` key. |
| Analyst | Accept | P1: ADR-127 line 195; December 8 code citations stale at HEAD. P2: December 8 scope sentences; Decision 2 cite range; name clash with ADR-127's own Amendment 2026-12-12. |
| High-level advisor | Accept | P1: floor source and an exit; security-tier tightening named as intended. P2: ADR-127 cite; reversibility of merged PRs. Lenses: all PASS. |

## Round 1 resolutions

1. **ADR-127 citation (4 seats).** Both amendments cite line 197 for the rule and lines 194 to 197 for its purpose.
2. **December 8 record (architect, analyst).** Forward pointers at its lines 3, 27, and 103. Every code citation moved to its HEAD line. The December 12 Decision 1 names the superseded sentences.
3. **Floor (critic, security, high-level advisor).** New evidence: the `pr` receipts have m = 8 and floor 0.129. The amendment states the `ship` floor is the 1/m term (0.0694 below 0.1), that a skill with fewer than 10 sel cases always blocks, that `pr` is in that state, and that an owner decision does not clear it. The code stays fail-closed above `FLOOR_MAX`, as D19 Option A and its brief state. A lower skill ceiling is not adopted: at m = 10 the formula's minimum is 0.1, so a lower cap blocks every 10-sel skill. That is an owner call.
4. **Overclaims (independent thinker).** Context item 3 now limits the claim to the three candidates and names the `verdict-RC-3` slide both gates miss. The `candidate-2` reset is a rejected alternative.
5. **Security-tier scope (independent thinker, high-level advisor).** Decision 2 states that D19 names only the non-security tier, that the D19 brief adds the tier checks, that they tighten, and that no skill `split.json` carries a tier at `eba021eb92`.
6. **Tests (critic).** Added a tier set at the head only, and an owner decision at the cap that leaves a mean-drop finding.
7. **Reversibility (high-level advisor).** A revert does not judge #7586 again.

Deferred, with reasons:

- **Two-PR tier drop (security P2).** The same residual debate log 8 accepted for agents.
- **Missing `trust` key (security P2).** Closed in round 2: `trust` is a required receipt key, and `verify_passes` returns on any `_pass_findings` problem before it reads the floor.

## Round 2

| Seat | Vote | Round 1 P1 status | New findings |
|---|---|---|---|
| Architect | Accept | All 3 resolved; 10 cited lines spot-checked | P2: cite the tier-value check as lines 288 to 290 in both records. |
| Critic | Accept | Floor resolved | Nit: nothing tracks the floor recomputation gap. |
| Independent thinker | Accept | Both resolved | P2: name `trust.floor.floor` so it is not confused with the item 7 floor at ADR-127 line 198. |
| Security | Accept | Floor P1 is a documented, accepted risk | None. |
| Analyst | Accept | Both resolved | P2: t = 2.0555 fits df = 26 (27 pairs), not m - 1. |
| High-level advisor | Accept | Both resolved | P1 (after its Accept): state the route for a small skill now; the three-receipt trigger never fires for one. |

## Round 2 resolutions (after the vote)

1. Both records cite `skill_rewrite_cases.py:288-290` for the tier-value check.
2. The floor consequence names `trust.floor.floor` and separates it from the item 7 floor.
3. The floor derivation states df = 26 from 27 pairs.
4. Small skills: the review trigger now fires at the first skill PR blocked by the m below 10 rule, or at the third skill receipt, whichever comes first. The route until then is to add sel cases. The choice between a per-skill ceiling and `compare` below m = 10 is left to the owner in a later amendment. The PR body flags it.
