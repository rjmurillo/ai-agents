# ADR-115 Debate Log 14

- This reduced panel covers the Decision 6 rollout record and existing pack assignments for issue #7591.
- The prior debate closed in [ADR-115 Debate Log 13](ADR-115-debate-log-13.md).
- The measurements are in the [ADR-115 Claims Ledger](ADR-115-claims-ledger.md#amendment-2026-12-19).

## Round 1

The architect accepted the layout after the benchmark contract test was updated to point to quality. The critic blocked on the old 400-file budget option and the six-pack rollout terms, which read as current policy beside the new amendment.

| Finding | Disposition |
| --- | --- |
| P1. The benchmark contract test reads from the old delivery path. | Point the existing test at quality. All 52 tests in that module pass. |
| P1. The pack budget and six-pack rollout read as competing rules. | Decision 6 points to one budget. The six-pack proposal and its trigger are historical. |
| P2. The install guide cites retired skills in current guard findings and leaves the order unclear for existing quality installs. | Replace the stale counts with the pinned guard results. Update delivery before quality, including when both packs are already installed. |
| P2. The seven-skill audit blends issue scope with the wider proposal. | Name issue #7591 as the source of the seven names. The analyst also traced the intermediate PR folds and verified the landing date in UTC. |

## Round 2

The critic accepted the revised Decision 6 and install guide. The architect had already accepted the policy and raised only the historical wording and upgrade clarity addressed above. Consensus. The ADR status remains accepted.

## Evidence

- The architect and critic independently rendered the candidate and option trees. The analyst independently confirmed the historical and current pack counts.
- In the pinned Hermes smoke, base and candidate each passed 13 tests with zero skips. The standalone guard returned the same verdicts for all five packs, including safe for Azure DevOps and quality.
- The capacity comparison ran three iterations: first improve from one delivery slot to three by moving model benchmarking, then evaluate folding Azure DevOps and splitting Git. Neither alternative met the budget and install-cost criteria together.
- The release review named the smoke's three negative-control types and removed the guide's claim that delivery contains every Hermes skill used by `/test`. Its documentation check uses `technical-writing` in quality.
- The release review clarified the `codeql_prestep.py` citation and included the moved contract-test path in the rollback. The citation freshness gate identified historical line references in ADR-131 and the ship-driver spec. The historical ADR-131 references now point to an archived revision. The ship-driver spec uses the stable delivery pack key.

## ADR-131 citation review

Prior ADR-131 context: [December 18 `push-pr` retirement review](ADR-131-post-merge-2026-12-18-debate-log.md).
The architect and decision-rigor reviewer accepted the factual reanchor. Bugbot then flagged the in-place rewrite of Decision 6. The [ADR-131 follow-up review](ADR-131-hermes-rollout-2026-12-19-debate-log.md) covers preserving the historical decision and adding the dated link to ADR-115's rollout policy.
