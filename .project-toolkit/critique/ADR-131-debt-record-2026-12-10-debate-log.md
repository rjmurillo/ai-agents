# ADR-131 Decision 4 debt record review, 2026-12-10

## Summary

- **Rounds**: 1 of 10
- **Outcome**: Consensus
- **Final Status**: Accepted
- **Scope**: Consolidate the fold debt and status in Decision 4, remove stale trigger references, and record notice debt closure.
- **Panel**: Architect and critic reviewed the prose edit.
- **Prior debate log**: [Margin wording review](ADR-131-margin-2026-12-10-debate-log.md)

## Claims ledger

| Claim | Evidence | Result |
|---|---|---|
| PR #8097 merged on 2026-12-10 | PR read returned merged at reviewed head `9c3b30e030daa6ea635fc8a4cc6ff2dc53c9ba6c`; `git show -s 6abeb51835` and `git merge-base --is-ancestor 6abeb51835 origin/main` | Verified |
| The guide covers all 12 folded skills | Extract the five fold rows from Decision 4 and compare every removed name and target to the single Removed skills section in `docs/training/install-on-every-host.md` | Verified, 12 of 12, each once |
| The reviewed notice file matches the merge | `git diff --exit-code 9c3b30e 6abeb51835 -- docs/training/install-on-every-host.md` | Verified, exit 0 |
| The historical notice gap and removal PR dates | `git show 9fb483dff6:docs/training/install-on-every-host.md`; `git log origin/main --grep` for #7966, #8000, #8012 | Verified, nine missing notices and all three merge dates |
| The RoutingEval debt cleared with #8013 | `git show -s d536ad6c49`; `evals/reports/fold-debt-routing-2026-12-04.md` | Verified, historical result and limitations preserved |
| The margin and separate world-model-diagnostic debt | Compare Decision 2 and the December 5 amendment at `origin/main` (including #8098) to the edited record | Verified, only the obsolete Decision 4 reference is removed from amendment item 3 |

## Round 1

| Agent | Verdict | Findings |
|---|---|---|
| Architect | Accept | Confirmed 12 notices and their targets, merge ancestry, evaluation results, and the separate debt and margin. No P0, P1, or P2 findings. |
| Critic | Accept | Confirmed the merge, all historical dates and notice gaps, separate debt facts, and absence of stale operational triggers. P2: two present-tense debt statements could be historical. |

The P2 finding was applied by putting the two statements in past tense. Both
reviewers agreed that Decision 4 is the source for its debt and status.
Historical debate logs retain the wording that they reviewed.
