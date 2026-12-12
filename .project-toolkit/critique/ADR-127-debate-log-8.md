# ADR Debate Log 8: ADR-127 Complete PR Routing

## Summary

- Date: 2026-12-11
- Prior debate log: `.project-toolkit/critique/ADR-127-debate-log-7.md`
- Authority: Richard Murillo authorized D7 for PR #8106 on the 2026-12-11 voice call.
- Rounds: 1
- Outcome: Consensus to accept the pinned exception. ADR status stays accepted.

## Round 1

| Seat | Position |
| --- | --- |
| Architect | Accept. Merge the validator separately. Keep the normal first-pass and scoring checks and the prior receipts. |
| Critic | Accept. The D7 pass directories match the local evidence byte for byte. Record the PR scope as an owner ruling. The validator receives Git refs. |
| Independent thinker | Accept. Keep all four receipts in the branch. Bind the exception to the protected evidence fields. |
| Security | Accept. Require exactly one matching decision at four trees for the `pr` skill. Preserve the deciding-receipt check and fail closed for any other record. |
| Analyst | Accept. The existing validator reports only the cap findings on the exact candidate. The ruling covers the full tree, which also changes the description and reference guidance. |
| High-level advisor | Accept. Prioritize the separate validator change, then land the complete fold through normal CI and review. |

The D7 aggregate started at 08:45:25 UTC and the D6 aggregate at 10:07:08 UTC. The branch adds the D7 receipt after D6, and the validator counts four distinct trees. The amendment uses the count of distinct candidates. It applies no condition to the order of the runs.

The validator binds the exact decision, skill tree, pass, and aggregate. The PR body cites Richard's voice ruling so reviewers can verify its authority for PR #8106.
