# ADR Debate Log 4 for ADR-087 Open Requirement 4

## Summary

- **Rounds**: 2 of 10
- **Prior debate log**: [ADR-087 Debate Log 3](ADR-087-debate-log-3.md)
  records the separately merged boolean verdict amendment. The policy review
  used [Debate Log 2](ADR-087-debate-log-2.md) before that merge.
- **Outcome**: Consensus on the governance companion amendment
- **Final Status**: proposed
- **Panel**: architect and critic. The amendment records the governance
  companion to an existing decision and changes no executable enforcement.
- **Claims ledger**: [ADR-087 Claims Ledger](ADR-087-claims-ledger.md#amendment-2026-12-19-governance-companion)
- **Date**: 2026-12-19
- **Scope**: #7681

## Round 1 Summary

The architect, critic, and claims-ledger analyst identified wording gaps in
split commitment, corpus matching, and unchanged-artifact controls. The
critic also found that the draft left gate acceptance implicit and that
reviewers needed explicit custody of the ledger across retries.

| Agent | Position |
| --- | --- |
| Architect | Amend the draft to require a pre-edit split commit and a control for noisy rule and agent claims. |
| Critic | Block until the policy requires a gate accept decision and distinguishes reviewer verification from mechanical checks. |

## Round 2 Summary

The policy now requires a pre-edit split commit, an accept decision, and a
control for noisy single-run evidence. It assigns split provenance and ledger
custody to the operator and reviewer. It distinguishes an omitted artifact
split corpus field, a declared unknown corpus, and the skill path's known
corpus requirement.

| Agent | Position |
| --- | --- |
| Architect | Accept. The policy satisfies the issue and preserves the ADR decision and proposed status. |
| Critic | Accept with a wording correction, applied. An omitted split corpus field can yield an unpinned comparison. An explicit unknown conflicts with a known identity. |

The panel reviewed documentation fidelity. The
[governance rule](../../.claude/rules/governance.md) requires human maintainer
approval for the governance file change.

After the review, the citation freshness check found that shortening the
context moved the Open Requirement 6 line cited by ADR-132. The context now
preserves that line position and explains where the enforcement obligations
live. The decision and the cited text are unchanged.

PR #8260 review identified two undated references to issue #7681 in the ADR.
GitHub records the issue opening on 2026-11-26. Both references now give that date.
