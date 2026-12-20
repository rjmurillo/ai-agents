# Held-out Optimization Policy

## Overview

This companion to [ADR-087](../../.project-toolkit/architecture/ADR-087-held-out-validated-improvement.md)
describes how operators and reviewers assess improvement claims from loops that
read evaluation results and use them to revise an artifact. A one-time
evaluation of a single change is outside this scope. ADR-087 remains proposed.

## Policy

For an improvement claim under
[ADR-087's decision](../../.project-toolkit/architecture/ADR-087-held-out-validated-improvement.md#decision),
operators and reviewers apply these requirements:

1. Operators MUST commit the split before the first candidate edit and keep
   the selection group fixed through the series. Use optimize-group feedback
   to make edits and selection-group results to decide acceptance. If the
   path uses a final test group, consult it once at the end and exclude it
   from selection decisions.
2. Reviewers MUST match the split to the pre-edit commit. The artifact gate
   checks split integrity and compares its fingerprint to the supplied
   incumbent fingerprint. The skill gate checks the manifest and
   the case-tree identity.
3. Operators MUST set a selection consultation cap before evaluating
   candidates and use the applicable gate and ledger to count consultations.
   Keep the original ledger under operator or controller custody across
   retries for the same selection membership and refuse consultation when the
   budget is exhausted.
4. Reviewers MUST reject an aggregate improvement that the applicable gate
   finds includes a pass-to-fail transition. On the skill path, the
   [skill amendment](../../.project-toolkit/architecture/ADR-087-held-out-validated-improvement.md#amendment-2026-11-28)
   specifies the deterministic scoring arm and stable baseline used for this check.
5. Reviewers MUST reject a comparison when corpus identities conflict in the
   split or the results. A declared unknown conflicts with a known identity.
   On the artifact path, report matching known results as unpinned when the
   split omits its corpus field. Report all-unknown comparisons as corpus
   unverified. The skill path requires a known corpus identity shared by the
   manifest and both results.

## Compliance Requirements

For each reported gain, the operator MUST supply the artifact revisions,
frozen split identity, corpus verification status, before and after results,
and gate decision with the consultation count and cap. Reviewers MUST verify
the evidence against the relevant gate output and ledger and require an
accept decision before validating a gain. Keep selection details with the
reviewer or controller when the optimizer is meant to be blind. Source:
[ADR-087 Decision Requirements 1 to 5](../../.project-toolkit/architecture/ADR-087-held-out-validated-improvement.md#decision).

The claim MUST match the recorded isolation. Call same-user runs with
unisolated tasks or results **bounded consultation**. Claim evaluation on
unseen tasks only when the trusted controller and launcher enforce the
boundary over tasks, scoring, and results. Source:
[ADR-087 Open Requirement 1](../../.project-toolkit/architecture/ADR-087-held-out-validated-improvement.md#open-requirements).

For rule or agent scorers that still rely on noisy single-run evidence, the
claim MUST include an unchanged-artifact control. Operators SHOULD use the
optional family threshold when the sample has enough power. Source:
[ADR-087 Validation Status](../../.project-toolkit/architecture/ADR-087-held-out-validated-improvement.md#what-follows-for-anyone-running-this-loop).

## Exception Process

Record the shortfall and label the result exploratory if a path cannot
supply the evidence. Reviewers MUST refuse an ADR-087 improvement claim in
that case. There is no exception for a gate-detected pass-to-fail transition.
Propose any policy change through maintainer review under the
[governance rules](../../.claude/rules/governance.md). Source:
[ADR-087 Decision Requirement 4](../../.project-toolkit/architecture/ADR-087-held-out-validated-improvement.md#4-no-pass-to-fail-transition-is-accepted-on-an-aggregate-gain).

## Monitoring

At each candidate consultation, use the gate and ledger for the applicable path.
The [artifact optimizer runbook](../../scripts/eval/README.md#held-out-gated-optimization)
describes the agent, rule, and hook path. The
[skill amendment](../../.project-toolkit/architecture/ADR-087-held-out-validated-improvement.md#amendment-2026-11-28)
describes the skill path's manifest and ledger. At review time, the claim
reviewer checks that the evidence supports the wording and that the cited
controls ran. A fresh controller state directory starts a new ledger. Check
prior consultation counts when a retry uses the same selection membership.
Source: [controller runbook](../../scripts/eval/README.md#running-the-loop-under-the-trusted-controller).

## References

- [ADR-087: Held-Out Validation for Iterated Improvement Claims](../../.project-toolkit/architecture/ADR-087-held-out-validated-improvement.md)
- [ADR-022: Architecture vs Governance Decision Split Criteria](../../.project-toolkit/architecture/ADR-022-architecture-governance-split-criteria.md)
