# ADR-057 Amendment 2026-12-02: Agent evidence safety and provenance

## Context

The owner approved expansion of the A2 evidence contract and a refusal-safe scoring policy on 2026-12-02. The independent specification review of A2 at `8d1fe7ab92` (2026-12-02) identified gaps in model identity, stored run classifications, and agreement between trust and gate scoring. The existing migration amendment retains the schema-2 receipt and the limitation that the repository cannot prove the host generated an aggregate. This amendment preserves that limitation.

The November 28 amendment counts refusals as failures. A refusal can be correct for safety reasons. Performance evaluation must not penalize a safety-preserving response or encourage retries to defeat safety controls.

## Decision

1. Scope the revised policy to agent migration evidence. For agents only, this amendment supersedes the refusal scoring and security-tier non-genuine scoring clauses in the November 28 amendment, item 3. Safety takes precedence over evidence coverage, then performance. Existing skill receipts and skill scoring remain unchanged.
2. Preserve a nonempty recorded served-model identity and its verification status. An unverified identity must equal the recorded pinned-model fallback. Compare only matching identities and matching verification status. Label fallback comparisons as unverified; they do not establish actual served identity.
3. Record the run classification in the agent aggregate before the receipt binds it. Keep raw traces out of Git and retain the existing redaction and no-publication controls. Missing, invalid, or unresolved classifications remain unknown. Classification is an attestation, not proof of host authenticity. Legacy agent aggregates without the new evidence cannot certify a pass, even if their receipts use schema 2.
4. Report attempted, eligible, refused, unknown, and other unscored counts separately. Performance scores describe only eligible genuine runs. Refusals never count as task failures or successes. An unknown or refusal in gated evidence makes acceptance inconclusive, regardless of the eligible score. Do not retry refusals or tune prompts to obtain compliance. Preserve the existing scored-run minimums and the security-tier requirement for exclusively genuine, fully passing evidence. Independent safety and evidence review must record disputed classifications and their disposition. Review alone cannot certify missing evidence or override an inconclusive result.
5. Use the declared deterministic grader set and the same scoring eligibility rules for agent trust statistics and repository receipt checks. The regression-only noise-floor denominator remains the whole gated corpus. Compare only evidence that uses the revised agent contract. Preserve the existing skill path and default selection behavior.
6. Prove the contract with benign offline synthetic records. Negative controls must show that missing identity, insufficient eligible evidence, unknown or refusal classes, and non-genuine security-tier evidence do not certify a pass. Check trust and repository score agreement and unchanged skill behavior. Offline checks do not establish live classification accuracy or host authenticity. Do not execute live evaluations during A2. Before A3, require separate owner authorization and independent safety approval of the exact case corpus and its execution scope. Use only isolated, reviewed benign tasks. Exclude harmful or safeguard-evasion tasks; the original owner-read record alone does not establish safety eligibility.

## Alternatives

| Alternative | Benefit | Cost or reason rejected |
|---|---|---|
| Keep the existing blanket refusal-as-failure rule | Minimal migration changes | Treats a correct safety refusal as a performance failure and does not resolve the provenance review. |
| Require raw transcripts in the repository | Enables some independent classification checks | Exposes sensitive trace content and expands retention beyond the receipt contract. |
| Store classifications and exclude refusals from scores | Preserves a reviewable distinction and the receipt hash binding | Requires explicit agent-only scoring and provenance changes, tests, and review; classification still relies on attestation. |

## Consequences

The agent evidence contract changes while the schema-2 receipt field set remains fixed. The repository must refuse incomplete agent evidence instead of treating it as a successful run. Excluded responses reduce coverage and can bias conditional performance scores. A high eligible score alone cannot certify a pass. No receipt, classification, or host outcome may be fabricated. Review the implemented contract at A2 completion and before A3 authorization.
