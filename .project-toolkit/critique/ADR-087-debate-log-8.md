# ADR-087 debate log 8 for the Thresholdout parameter study

## Summary

Reviewed on 2026-12-25 for [#7685](https://github.com/rjmurillo/ai-agents/issues/7685), Open Requirement 8.
The amendment keeps `Thresholdout` unadopted at 4 to 200 held-out tasks and closes the requirement. ADR-087 remains proposed.
The prior debate log is [debate log 7](ADR-087-debate-log-7.md). Factual checks are in the [claims ledger](ADR-087-claims-ledger.md#amendment-2026-12-25-thresholdout-parameter-study).

The change touches no executable enforcement, so the reduced panel of architect and critic ran. A separate reviewer read the simulation before the panel.

## Harness review

| Finding | Disposition |
| --- | --- |
| The climbing proposer kept only half of its best edit. | Fixed. It keeps 90%. |
| The rows could not support a claim about the smallest useful epsilon. | Claim removed. The private arm reports settings with epsilon at most 2. |
| The private arm left out one-sided settings. | Fixed. |
| The adoption rule existed only as unused constants. | Fixed. The code writes `*_usable` and `noise_pays` columns. |
| The loop length did not reach the grids. | Fixed. |
| The shipped gate cannot pass 0.30 power with 10 candidates. | Stated beside the results. |
| Epsilon does not cover the accept decision while the no-loss clause stays. | Stated in the amendment and the analysis. |
| The tests did not pin the Figure 1 noise scales. | Fixed with a closed-form trip rate and a refresh test. |

## Round 1

| Agent | Vote | Main findings |
| --- | --- | --- |
| Architect | Disagree and commit | The shipped gate's result was missing. The private power range covered one run only. The noise wins were undercounted. The reopen condition rested on an accuracy of 1, which says nothing. |
| Critic | Block on the text, not the decision | The one-bit arm hid the gain, so the climbing proposer repeated its first edit and false accepts were understated. The 0.98 one-bit result needs 50 looks, which the controller does not allow. "On average" held only when all runs were pooled. |

### Resolution

- A third proposer drafts every candidate from scratch, and all five runs were repeated. Each rate is the worst of the three.
- The amendment now reports the shipped gate, gives the scope of every range, and counts wins and losses.
- The one-bit result is described as a control, not as the controller's current behavior.
- The reopen condition names exact gains shown to a proposer, and a group above 200 tasks that lacks power without noise.
- The README says which mechanism is unadopted.

## Round 2

Both seats read the final text and recomputed its figures from the committed CSV.

| Agent | Vote | Main findings |
| --- | --- | --- |
| Architect | Disagree and commit | The win count needed its filter stated. The shipped gate's false accepts at 40 tasks were missing. The memory gave a reason for the cap that the study did not test. |
| Critic | Disagree and commit | The 0.42 zero-noise result at 50 candidates is a tuning miss. An accept bar of 0.175 reaches 0.64. The win count mixed cells with and without the no-loss clause. The 0.05 lead at gain 0.10 comes from a coarse bar step. |

### Resolution

- The author reproduced both critic probes. The amendment and the analysis state the 0.64 result, and the analysis states the skipped bar.
- Mean power and win counts are now split by the no-loss clause.
- The 40-task false-accept rate is in the amendment, the analysis, and the ledger.
- The memory says the cap stays by decision.

Both control errors worked against zero noise, so correcting them weakens the case for noise.

## After round 2

A pre-PR review found that the zero-noise controls had less tuning effort than the noisy arm, and that every accept bar moved in steps too coarse for small groups. Both were fixed, and all five runs were repeated from commit f87bada24b (2026-12-25). The figures quoted in rounds 1 and 2 come from the older rows.

- The zero-noise control at 50 candidates and 80 tasks rose from 0.42 to 0.65. The 0.64 probe and the skipped-bar text are gone.
- Mean power with the clause kept is now 0.276 with noise and 0.277 without. The decision is unchanged.
- The amendment now names the no-loss clause as the cause of zero power with a noisy scorer, and excludes that cause from the reopen condition.

## Round 3

Both seats read the rewritten amendment at commit 3f736b8f9f (2026-12-25) and recomputed its figures from the new rows. Every figure matched.

| Agent | Vote | Main findings |
| --- | --- | --- |
| Architect | Accept | One epsilon range in the analysis left out the private settings. |
| Critic | Accept | Noise also helped at 120 tasks with 50 candidates. The win at gain 0.10 is mostly a look-cap step that the tuner skipped. |

### Resolution

The amendment now names 80 and 120 tasks. The analysis states the look-cap probe and limits the epsilon range to the best settings.

## After round 3

Review of PR #8521 found that rows held rounded settings and that the tuner ranked unsafe settings on incomplete rates. Both were fixed, and all five runs were repeated from commit 8c1b4702db (2026-12-25). Only the private arm changed, at 4 and 8 tasks. No figure in the amendment changed.

## Outcome

Consensus: two votes to accept in round 3, and no block. The amendment stands with the text above. The ADR remains proposed.
