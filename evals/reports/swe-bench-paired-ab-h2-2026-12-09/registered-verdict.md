# H2 verdict for the lean toolkit profile

**D8 returned “Fail: no net improvement.” H2 met the D11 cost-parity target.** The measurements cover bug-fix tasks only.

Base resolved a median of 39/40 tasks (97.5%). Lean resolved 39/40 (97.5%). The registered pass-rate outcome was **Equal**. The median token ratio was **0.9868**.

The [December 10 report](report.md) covers the mixed-model completion. This report uses the original 308 Claude executions and the 132 Claude executions completed on December 17.

## Method

The H2 registration, pushed on 2026-12-09 UTC at `1537b31003f190a5f93164e0d13b29c73369fb18`, fixed the base at `e3836716466cd8933c936c8281309ff78e52450c`, the seed at `20261207`, and the [40 held-out SWE-bench Verified instances](ids_h2.json). Base loaded no plugin. Lean loaded the pinned toolkit tree with its 80 skills available for user invocation. The registered tree SHA-256 was `49f86a888beb30e4f078d7833ad0d93b7c428e0189448ba25f164b6f0218158f`. Each arm ran three times. The three A/A runs and the two known-bad controls used the same tasks. [H2 registration](registration.md)

The registration file has SHA-256 `fea956695f685b91f985e8f4da8dfc96052faa5040d5b3e327367ba99c3e638a`.

Both batches used headless Claude Code 2.1.339 with the same fixed issue prompt, `claude-sonnet-5-5` at high effort, the local hub, and the registered runner. Hub logs for the December 17 interval showed OAuth traffic with zero errors or failovers for the registered model. The logs include other sessions. SWE-bench 5.0.2 graded the predictions. The token metric sums input, output, cache creation, and cache read from `modelUsage` per task. The arm median is the median of its three run medians.

The initial window completed 308 task executions on December 9 UTC before the provider returned `Credit balance is too low`. December 17 UTC supplied the remaining 132. Each run has 28 tasks from December 9 and 12 from December 17. Both arms used the same 12 instances after the outage. The date split departs from the registered single window and leaves an unmeasured serving-date effect.

| UTC date | Base | Lean | A/A | Everything | Degraded | Total |
|---|---:|---:|---:|---:|---:|---:|
| 2026-12-09 | 84 | 84 | 84 | 28 | 28 | 308 |
| 2026-12-17 | 36 | 36 | 36 | 12 | 12 | 132 |

## Results per run

| Run | Resolved / 40 | Median tokens per task | CLI-reported cost |
|---|---:|---:|---:|
| `h2-base-r1` | 39 | 77,474.5 | $2.1182 |
| `h2-base-r2` | 39 | 89,625.5 | $2.0304 |
| `h2-base-r3` | 39 | 94,357.5 | $2.0315 |
| `h2-lean-r1` | 39 | 88,256.5 | $2.1171 |
| `h2-lean-r2` | 39 | 88,438.0 | $2.1809 |
| `h2-lean-r3` | 39 | 90,447.0 | $2.3392 |
| `h2-aa-r1` | 39 | 82,603.0 | $1.9952 |
| `h2-aa-r2` | 38 | 88,069.0 | $2.0902 |
| `h2-aa-r3` | 39 | 79,640.0 | $1.9945 |
| `h2-everything-r1` | 39 | 171,674.5 | $3.9910 |
| `h2-degraded-r1` | 0 | 35,978.0 | $0.9360 |

Base arm median was 89,625.5 tokens per task. Lean arm median was 88,438.0. Base run medians ranged from 77,474.5 to 94,357.5 tokens and lean from 88,256.5 to 90,447.0. The pass-rate range was 97.5% to 97.5% for each arm. No task had a different number of resolutions across the two arms. The nine paired run ratios range from 0.9353 to 1.1674. Total CLI-reported cost for both batches and the controls was $23.82.

## Controls and validity

| Check | Observed | Reading |
|---|---|---|
| A/A | Resolved [39, 38, 39], R = 0.9216 against base | Pass |
| Known-bad cost | R = 1.9155 against base | Pass |
| Known-bad loss | 0 resolved, base minimum 39 | Pass |
| Oracle | Pre-run gold resolved 40/40. Empty patches resolved 0/40. | Pass |
| Invalid-run cap | 0 invalid task runs at most in any run, cap 4 | Pass |
| Availability (D14) | All 120 lean transcripts listed 0 toolkit skills and 19 toolkit agents. The plugin path and tree digest matched the registration. | Pass |

The grader reported 0 errors. The runs had 0 timeouts and 0 missing token records. The REQ-10 readings are **Fail: no net improvement** without imputation and **Fail: no net improvement** with the registered maximum-token imputation. Every task had a token record, so neither reading needed to impute a value.

The D11 target requires R at most 1.25 and a pass-rate outcome other than Lower after validity checks. The D8 grid tests for a gain separately. The transcript scan recorded zero model-started Skill calls in all 120 lean executions. Activation is data only under D8 B2. [Run data](runs-registered.json)

At 40 tasks and three repeats per arm, the mean-test standard error is `0.298 / sqrt(40 × 3) = 0.0272`. The estimated detectable effect is `2.8 × 0.0272 = 0.0762`, or 7.6 percentage points. For the registered range rule, the spec simulation gives 66% power at 7 points and 83% at 9 points. Interpolating with `7 + (80 − 66) / (83 − 66) × (9 − 7)` gives about 8.6 points. [Detectable-effect calculation](../../../.project-toolkit/specs/SPEC-paired-ab-eval-gate.md#detectable-effect)

## Per-run detail

All 440 executions had the registered model and no isolation hits. The grader reported no infrastructure, ambiguous, or grading failures. The scored tasks fall under the genuine-outcome class. The degraded control hit its client budget on all 40 executions. The grader recorded 38 empty patches and 2 passing patches. The registered gate script included those two passing patches because the runner uses `ok` for parseable client results even when the client exits with an error. Registration line 77 excludes errored executions from the resolved count, so the registered control result is 0/40. The ledger preserves both grader outcomes and client exit codes. This reconciliation leaves both verdicts and the control reading intact.

| Run | Pass rate | Median input | Median output | Median cache read | Median cache creation | Invalid |
|---|---:|---:|---:|---:|---:|---:|
| `h2-base-r1` | 97.5% | 8.0 | 945.5 | 67,593.0 | 8,767.5 | 0 |
| `h2-base-r2` | 97.5% | 9.0 | 1,105.5 | 77,968.0 | 8,976.0 | 0 |
| `h2-base-r3` | 97.5% | 10.0 | 1,055.0 | 85,086.0 | 9,035.0 | 0 |
| `h2-lean-r1` | 97.5% | 8.0 | 873.0 | 75,935.5 | 11,320.0 | 0 |
| `h2-lean-r2` | 97.5% | 8.0 | 1,070.0 | 76,013.5 | 11,278.5 | 0 |
| `h2-lean-r3` | 97.5% | 8.0 | 1,105.5 | 76,975.0 | 11,257.0 | 0 |
| `h2-aa-r1` | 97.5% | 8.0 | 1,116.0 | 70,385.0 | 8,989.0 | 0 |
| `h2-aa-r2` | 95.0% | 9.0 | 1,077.0 | 77,630.5 | 8,974.5 | 0 |
| `h2-aa-r3` | 97.5% | 8.0 | 1,001.5 | 69,749.0 | 9,032.0 | 0 |
| `h2-everything-r1` | 97.5% | 10.0 | 1,181.5 | 146,890.0 | 24,894.0 | 0 |
| `h2-degraded-r1` | 0.0% | 4.0 | 240.5 | 28,901.5 | 7,059.5 | 0 |

The per-task ledger records dates, served models, grader outcomes, and token components. The grader receipts bind each prediction file and official report to SHA-256 digests. [Per-task ledger](per-task-registered.csv) · [Grader receipts](grader-receipts-registered.json)
