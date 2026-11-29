# ADR Debate Log: ADR-130 Plugin Skills Carry a Condensed Always-On Preamble

## Summary

- **Rounds**: 2 of 10
- **Prior debate log**: none
- **Outcome**: Consensus (6 of 6 Disagree-and-Commit in round 1; critic and analyst Accept in round 2)
- **Final Status**: proposed
- **Claims ledger**: `.project-toolkit/critique/ADR-130-claims-ledger.md`

The run was unattended (full send). The panel was the full six seats, because
the ADR names tests that enforce it.

## Round 1 Summary

### Key Issues Addressed

| Finding | Raised by | Priority | Disposition |
|---|---|---|---|
| "About 2,100 bytes" and ledger row 10 "2,131 B" were run 1 figures | architect, critic, analyst, independent-thinker, security | P1 | Fixed: about 3,000 B; row 10 re-measured at 2,985 B |
| S4 and R4 were said to test text the partial lacks; the partial carries both | critic, analyst | P1 | Fixed: R6 only |
| "One skill call carries the rules for the session" is unmeasured | critic, independent-thinker, high-level-advisor | P1 | Fixed: marked INFERRED, named as a review trigger. Multi-turn probe deferred: it needs a new eval harness mode |
| Item 3 adds "N of M" text no rule owns | architect, critic, independent-thinker | P1 | Fixed: named in decision 4 as an addition. Moving it into `core.md` deferred: a rule change outside this record |
| Second owner with no ADR-110 exception | architect | P1 | Fixed: decision 4 states a scoped exception to ADR-110 decision 6 |
| Tier 1 content conflicts with ADR-129 "core and nothing more" | architect | P1 | Fixed: decision 6 states that plugin tier 1 content is decided here |
| `review-by` not stated in prose | architect | P1 | Fixed: new Review section with triggers |
| Eval limits: overfit, reused cells, self-judged, Opus -0.10 p=0.015, V9 at the bound | critic, analyst, independent-thinker, high-level-advisor | P1 | Fixed: stated in decision 5 Limits. Fresh all-arm rerun, held-out set, and cross-model judge deferred to the review date: each needs a new eval run |
| Drift test weak; anchor check test vacuous | critic, independent-thinker, analyst | P1/P2 | Fixed: verbatim check of items 1, 2, 4 to 7 against `core.md`; real tests of `missing_anchors` and `partial_items` |
| Untrusted-content item drops anti-spoofing clauses; no security scenario | security | P1 | Partly fixed: security anchors `skip hooks` and `commit secrets` added; the gap is stated in Consequences. Adding the clauses deferred: 15 B of headroom, and any partial edit reruns the eval |
| Generate the verbatim items at build time | independent-thinker | P1 | Deferred: the verbatim drift test catches the same change at rank 4 with no generator change |
| No rollback path; eval rerun on rule edit | critic, high-level-advisor | P2 | Fixed in Implementation Notes |
| Ninths in scenario means; 4-scenario negative pool cannot reach p of 0.05 | analyst | P2 | Fixed: stated in Limits |
| Agents get no rules, no owner | high-level-advisor | P2 | Fixed: issue #7885 named as the tracking point |
| 19-skill `references/` move unevaluated | independent-thinker, high-level-advisor | P2 | Documented: the PR body lists the 19 skills |
| `core.md` cites `security.md`, which does not exist | security | P2 | Out of scope: flagged in the PR body |

### Agent Positions

| Agent | Position |
|---|---|
| architect | Disagree-and-Commit: governance gaps (ADR-110, ADR-129), not design flaws |
| critic | Disagree-and-Commit: session coverage, drift fidelity, and gate fairness overstated |
| independent-thinker | Disagree-and-Commit: "passed the gate" read as "equivalent to the rules" |
| security | Disagree-and-Commit: anti-spoofing clauses lost; no security scenario |
| analyst | Disagree-and-Commit: stale figures; per-scenario pass within noise |
| high-level-advisor | Disagree-and-Commit: claims exceed the eval. Lenses: Chesterton's Fence PASS, path dependence PASS, core vs context PASS, second-system PASS with a warning |

## Round 2 Summary

Convergence check by the critic and analyst seats on the revised files.

### Agent Positions

| Agent | Position |
|---|---|
| critic | Accept: every round 1 resolution holds in the files; the unowned N of M clause is disclosed, not a blocker |
| analyst | Accept: all seven findings hold. The ninths claim was then checked against `eval-rule-activation.py:947` and the ADR cites it |

## Dissent Recorded

- Persistence after the skill ends is not measured.
- The partial was tuned on the gate set, judged by the answering model.
- The preamble is measurably below full text on Opus.
- The untrusted-content item is weaker than `universal.md` MUST NOT 13.

## Strategic Review Verdict

**Overall Strategic Assessment**: APPROVED with the recorded dissent. No P0.
