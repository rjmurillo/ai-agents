# ADR-107 debate log for 2026-12-17

## Summary

- Record reviewed in place, [ADR-107](../architecture/ADR-107-canonical-skill-contracts-and-harness-projections.md).
- Prior debate log. [Debate log 3](ADR-107-debate-log-3.md).
- Outcome. Consensus, 6 of 6 Accept in two rounds.
- Final status. Accepted. The review covers the amendment for #7587 and #7588.

## Projection of scoped grants

The lifecycle check found two missing paths after the retirement. The replacement pilot must have scoped grants or the projection check could pass without testing them. The pilot uses `ship` for invariant 6 and retains `security-scan` for invariant 8. The previous pilot is available at `680237fcaa`.

## Round 1

The analyst voted Disagree and Commit on the initial wording. The record now names `git add .github` and `touch widened.marker` from section 10 of `probe-evidence.md`. It removes the claim of a measured violation today. The evidence describes Copilot CLI 1.0.95 in non-interactive mode. The other five roles accepted the pilot.

## Round 2

The architect and analyst checked the corrected text and voted Accept. The remaining reviewers accepted that version in their initial reviews. The projection checker passed both invariants. No runtime probe of the new pilot was part of this change.

## Final reviewer positions

| Reviewer | Vote | Evidence or limit |
|---|---|---|
| architect | Accept | Both copies of `ship` declare the scoped commands and edit grant. |
| critic | Accept | The checker compares grants in both directions. |
| independent-thinker | Accept | The comparison cannot establish the permissions a host enforces. |
| security | Accept | The old Copilot CLI probe used the prior grant format. |
| analyst | Accept | The old probe tested two commands. A claim of a current measured violation needed correction. |
| high-level-advisor | Accept | The pilot remains measurable. The review date is 2027-03-09. |
