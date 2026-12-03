# ADR Debate Log 7: Agent evidence safety and provenance

## Summary

- Date: 2026-12-02
- Prior debate log: `ADR-057-debate-log-6.md`
- Scope: [December 2 amendment](../analysis/ADR-057-amendment-2026-12-02-agent-evidence-safety.md), not the previously accepted skill contract or live execution.
- Panel: full six-seat panel for executable evidence enforcement.
- Claims ledger: `ADR-057-claims-ledger.md`, December 2 amendment section.
- Rounds: 2 of 10 complete.
- Outcome: consensus, 6 Accept in round 2. Closed.
- Final status: accepted (unchanged for ADR-057; the amendment governs A2 evidence, not live execution).

## Factual exit gates

| Gate | Result | Evidence |
|---|---|---|
| Claims ledger | VERIFIED | Two repository claims have direct support in the December 1 amendment, schema constant, and November 28 items 3 and 6. Other claims record the earlier review and owner decisions from the session. |
| Documentation accuracy | VERIFIED | Bounded independent review returned PASS for both repository claims. |
| Self-consistency | FAILED on initial draft | The security-tier and refusal-scoring precedence was ambiguous. Round 1 resolves the policy conflict explicitly. |
| Refuting seat | VERIFIED | Independent analyst reported no factual refutations. |

The earlier specification review and owner decisions are session evidence, not independently checked repository claims. No seat tested live model behavior.

## Round 1

| Seat | Reported vote | Main findings |
|---|---|---|
| Architect | D&C (Discuss and Change) | P1: explicit supersession, safety entry criteria, policy compatibility. P2: review milestone. |
| Critic | Block | P1: security-tier precedence, classification disposition, execution boundary. P2: verification status and negative controls. |
| Independent thinker | Block | P1: selection bias, security-tier ambiguity, classification accountability. P2: offline proof limits and fallback identity. |
| Security | D&C (Disagree-and-Commit) | P1: independent classification review and privacy controls. P2: safe execution entry criteria. |
| Analyst | D&C (Discuss and Change) | P1: security-tier precedence, identity comparability, review authority. P2: session claim traceability. |
| High-level advisor | D&C (Disagree and Commit) | P1: refusal and security-tier precedence. P2: criteria priority and review checkpoint. |

No P0 findings. The two Block votes and conditional requests for revision prevent consensus.

## Round 1 resolutions

1. Items 1 and 4 make safety precede coverage and performance. For agents, refusals cannot count as success or failure. A refusal or unknown in gated evidence makes acceptance inconclusive. Security-tier certification still needs exclusively genuine, fully passing evidence. No refusal retry or prompt tuning for compliance is permitted.
2. Item 2 specifies nonempty model identities, matching verification status, and the limited pinned-model fallback. Items 3 and 5 reject legacy agent evidence without the revised contract. Skill evidence retains its existing semantics.
3. Items 3 and 4 preserve redaction and no-publication controls, report coverage separately from conditional performance, and call for independent review of disputed classifications. Review cannot override missing or inconclusive evidence.
4. Item 6 specifies negative controls, skill compatibility, and the limits of offline proof. A3 needs independent safety approval and separate owner authorization on the exact benign corpus and execution scope. A2 must not execute live evaluations.
5. Consequences state coverage bias and the A2/A3 review checkpoint. The factual gate record above distinguishes session statements from repository evidence.

## Round 2

Each seat read the revised amendment and the relevant inherited clauses.

| Seat | Vote | Remaining P0/P1 |
|---|---|---|
| Architect | Accept | 0/0 |
| Critic | Accept | 0/0 |
| Independent thinker | Accept | 0/0 |
| Security | Accept | 0/0 |
| Analyst | Accept | 0/0 |
| High-level advisor | Accept | 0/0 |

Consensus: 6 of 6 Accept. The critic recommends negative tests for mismatched model identities, mismatched verification flags, and attempted review overrides (P2). These follow from items 2 and 4. The revised decision has no identified internal contradiction. The residual limitation is attested classification and model provenance, not independent host authentication.

## Strategic review

The high-level advisor returned PASS on Chesterton's Fence, path dependence, core vs context, and the second-system effect, subject to the policy clarification. The revision keeps schema 2 and existing skill behavior, avoids a new evaluation platform or trace retention system, and preserves security evidence requirements. No live model proof or implementation approval follows from this design review.
