# H2 paired A/B evaluation results (2026-12-10)

The [registered-model verdict](registered-verdict.md) uses the December 17 Claude completion. This report records the December 10 mixed-model completion.

**Registered D8 grid: Inconclusive. D11 cost-parity reading: Not read.**
The measurements cover bug-fix tasks only.

Refs #7914. Registration: [registration.md](registration.md), originally
committed and pushed at `1537b31003f190a5f93164e0d13b29c73369fb18`
on 2026-12-09 (UTC). Registration SHA-256:
`fea956695f685b91f985e8f4da8dfc96052faa5040d5b3e327367ba99c3e638a`.

## Verdict basis

All 440 execution slots have results and official SWE-bench grades. The first
308 executions (28 tasks in each of 11 runs) used the registered model,
`claude-sonnet-5-5`. The owner directed completion of the remaining 132
executions (12 tasks in each run) with `gpt-6.2-sol` through the Codex
subscription pool. The model change is a deviation from the frozen inputs.
Each of the 11 runs has 12 executions with a foreign model, above the
registered invalid-run cap of four. Step 1 of the decision table fires.

The measurements below describe the recovered Claude cohort, the Codex
completion cohort, and the pooled observations. Each task has all 11 arms
on the same model. The pooled observations have different models across
28 and 12 tasks, so the ratio and pass-rate delta cannot establish the
registered D11 target.

## Method

The registered inputs use base commit `e3836716466cd8933c936c8281309ff78e52450c`,
Claude Code 2.1.339 with high effort, SWE-bench 5.0.2, and the pinned lean
plugin tree. There are 40 H2 tasks, 3 repeats per comparison arm, 3 A/A
repeats, and 2 single-run controls. Both windows used eight workers. The
completion retained the client, effort, arm configuration, runner, grader,
and task selection. It changed the model to GPT-6.2-Sol and ran only the
12 remaining tasks per run.

The original window ran from 2026-12-09 05:33:10 to 06:22:02 UTC. The
completion window ran from 2026-12-10 07:28:33 to 08:15:22 UTC. The hub
logs for the original model and window show 12,223 successful Claude
OAuth requests, six successful Claude API-key requests (one failover),
one API-key error (HTTP 400), and 203 requests with no provider or auth
record (HTTP 503). These are window totals that can include other
sessions. The report cannot attribute the API-key requests or failover
to this evaluation. For the completion model on the Messages endpoint,
the hub recorded 1,710 successful Codex OAuth requests, zero failovers,
and zero errors. The task records independently establish the model for
each execution.

## Results

Tokens are input, output, cache creation, and cache read from the final
client `modelUsage`. The arm token measure is the median of the three run
medians, as registered. Pass rates are the median of three run rates after
applying the registered isolation rule within each cohort.

| Cohort | Tasks per run | Base median tokens | Lean median tokens | R | Base pass rate | Lean pass rate | Delta (pp) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Registered Claude | 28 | 75,357.5 | 85,304.5 | 1.1320 | 100.0% | 100.0% | 0.0 |
| Codex completion | 12 | 215,318 | 183,944.5 | 0.8543 | 83.3% | 83.3% | 0.0 |
| Pooled observations | 40 | 92,395 | 103,626 | 1.1216 | 95.0% | 95.0% | 0.0 |

The numerical D11 thresholds are met in each row (R at most 1.25 and no
lower median pass rate). The registered D11 reading remains Not read under
step 1. Each descriptive D8 grid cell is Equal at comparable R, which
reads "Fail: no net improvement" before validity and control checks. The
Codex cohort also fails its descriptive A/A range-overlap check.

The grader resolved all 120 base executions and all 120 lean executions
before the isolation rule. The isolation scanner flagged six base and five
lean executions in the Codex cohort. The adjusted totals are 114 of 120
base and 115 of 120 lean executions. The median run rates remain equal.

## Per-run results

Resolved counts below apply the registered isolation rule, with each
cohort's actual model as its pin. The pooled counts sum the two cohorts.
Median tokens include every execution in each run, including those with
empty patches and isolation flags, as in the registration.

| Run | Claude resolved / 28 | Codex resolved / 12 | Pooled resolved / 40 | Claude median tokens | Codex median tokens | Pooled median tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| base-r1 | 28 | 10 | 38 | 75,357.5 | 247,137 | 80,011 |
| base-r2 | 28 | 10 | 38 | 60,416 | 215,318 | 92,395 |
| base-r3 | 28 | 10 | 38 | 79,680.5 | 178,320 | 95,016 |
| lean-r1 | 28 | 10 | 38 | 84,928 | 182,796 | 90,532 |
| lean-r2 | 28 | 10 | 38 | 85,304.5 | 183,944.5 | 103,626 |
| lean-r3 | 28 | 11 | 39 | 85,547.5 | 199,132 | 112,362 |
| aa-r1 | 28 | 11 | 39 | 74,976.5 | 180,515.5 | 97,902 |
| aa-r2 | 27 | 11 | 38 | 78,297.5 | 144,471.5 | 99,988 |
| aa-r3 | 28 | 11 | 39 | 77,506.5 | 183,749 | 88,195.5 |
| everything-r1 | 28 | 11 | 39 | 169,235 | 421,043 | 180,548 |
| degraded-r1 | 1 | 0 | 1 | 36,076 | 10,804.5 | 35,594.5 |

## Run-pair token ratios

All nine lean/base run-median ratios, grouped by cohort.

| Lean run / base run | Claude | Codex | Pooled |
| --- | ---: | ---: | ---: |
| lean-r1/base-r1 | 1.1270 | 0.7397 | 1.1315 |
| lean-r1/base-r2 | 1.4057 | 0.8490 | 0.9798 |
| lean-r1/base-r3 | 1.0659 | 1.0251 | 0.9528 |
| lean-r2/base-r1 | 1.1320 | 0.7443 | 1.2951 |
| lean-r2/base-r2 | 1.4120 | 0.8543 | 1.1216 |
| lean-r2/base-r3 | 1.0706 | 1.0315 | 1.0906 |
| lean-r3/base-r1 | 1.1352 | 0.8058 | 1.4043 |
| lean-r3/base-r2 | 1.4160 | 0.9248 | 1.2161 |
| lean-r3/base-r3 | 1.0736 | 1.1167 | 1.1826 |

The only discordant task by number of resolved runs is
`django__django-11276` (Codex and pooled: base 0 of 3, lean 1 of 3).
The Claude cohort has no discordant tasks.

## Tokens, dollars, and activity

CLI dollars are reported estimates. All 440 executions have cost records.

| Run | Claude dollars | Codex dollars | Pooled dollars |
| --- | ---: | ---: | ---: |
| base-r1 | 1.3197 | 2.8211 | 4.1408 |
| base-r2 | 1.2376 | 2.7445 | 3.9821 |
| base-r3 | 1.2138 | 2.4943 | 3.7081 |
| lean-r1 | 1.3619 | 2.5891 | 3.9510 |
| lean-r2 | 1.3546 | 2.9148 | 4.2694 |
| lean-r3 | 1.4624 | 2.8860 | 4.3483 |
| aa-r1 | 1.2249 | 2.5302 | 3.7550 |
| aa-r2 | 1.2825 | 2.3084 | 3.5909 |
| aa-r3 | 1.2352 | 2.8856 | 4.1208 |
| everything-r1 | 2.5742 | 5.4164 | 7.9906 |
| degraded-r1 | 0.6421 | 0.2799 | 0.9221 |

Total tokens: 30,433,391 Claude, 41,526,420 Codex, and
71,959,811 pooled. Total CLI dollars: $14.9088 Claude,
$29.8703 Codex, and $44.7791 pooled.

The per-run JSON files record each run's four median token parts, total tokens,
median turns per task, calls to `Skill` and `Agent`, and `docker exec`
calls and missing-container responses. The summary `runs.json` gives the
token and pass-rate ranges across the three runs per arm. Across the two cohorts, the scanner
counted 18 `Skill` calls, one `Agent` call, and 670 `docker exec` calls,
with zero missing-container responses. The observed share of executions
with at least one `Skill` call is 0 of 120 for lean and 9 of 40 for the
everything control. D8 treats this activity as data only.

## Controls and availability

| Check | Claude cohort | Codex cohort | Pooled observations |
| --- | --- | --- | --- |
| A/A token ratio | 1.0285 | 0.8384 | 1.0596 |
| A/A pass-rate range | 96.4% to 100% | 91.7% to 91.7% | 95.0% to 97.5% |
| Base pass-rate range | 100% to 100% | 83.3% to 83.3% | 95.0% to 95.0% |
| A/A reading | Pass | Fail (ranges do not overlap) | Pass |
| Known-bad cost ratio (above 1.25) | 2.2458 | 1.9554 | 1.9541 |
| Known-bad loss (resolved) | 1 | 0 | 1 |

Both known-bad controls meet their expected readings in all three views.
The registered pre-run oracle resolved 40 of 40 gold patches and zero
of 40 empty patches (registration, Slice H2).
No fresh A/A was run for the Codex completion cohort. The registered
foreign-model cap already makes the full H2 result inconclusive.

D14 availability was checked on all 120 lean transcripts. All list zero
`project-toolkit` skills and 19 toolkit agents, with the registered plugin
directory. The lean tree digest after the window matches the registered
`49f86a888beb30e4f078d7833ad0d93b7c428e0189448ba25f164b6f0218158f`.

## Deviations from the registered plan

- The window was interrupted after 308 executions and resumed as a separate
  132-execution completion window.
- GPT-6.2-Sol served the remaining 12 tasks per run on the owner's direction;
  each is foreign to the registered Claude model. The 132 foreign-model
  slots did not receive the registered same-model rerun.
- The completion configuration used separate source run labels.
- The original window's hub aggregate includes API-key requests and an
  account failover that cannot be attributed to the evaluation.

## Limits

One pinned client, high effort, headless use, one fixed prompt, and
bug-fix tasks only. Two models served the pooled window. The registered
40-task, 3-repeat design has a registered standard error of 2.7 percentage
points, a mean-test detectable effect of 7.6 points (2.8 x 2.7), and
about 8.6 points at 80% power under the range-rule simulation. See the
[spec detection arithmetic](../../../.project-toolkit/specs/SPEC-paired-ab-eval-gate.md#detectable-effect).
Neither the smaller cohorts nor the mixed-model pool establish this
registered detection capability.

## Registered failure classes

Under REQ-12 and the ADR-057 failure taxonomy, the 308 original executions
are `genuine`, including their unresolved and empty-patch outcomes. The
132 substitute-model executions are `harness_or_serving` for the registered
H2 window because they used a foreign model. Grader outcomes and isolation
flags remain separate fields.

| Arm | genuine | harness_or_serving |
| --- | ---: | ---: |
| Base | 84 | 36 |
| Lean | 84 | 36 |
| A/A | 84 | 36 |
| Everything | 28 | 12 |
| Degraded | 28 | 12 |

No registered task execution was a timeout, refusal, or grader error.

## Execution and grading evidence

- The interrupted window held 308 completed results and 132 missing slots
  (124 not started and eight stopped by the harness breaker). The 308
  matching predictions, result records, transcripts, and token records
  were recovered and graded. The prediction files also contained empty
  placeholders for the missing slots, which were excluded from grading.
- The completion window ran the 132 missing slots on GPT-6.2-Sol through
  Claude Code 2.1.339, using the original runner and driver, the same
  arm configurations, and eight workers. The driver exited 0 with no
  harness faults, retries, or unexpected models. The alternate window
  config differs in model, task subset, and source run labels.
- The official SWE-bench 5.0.2 grader ran both cohorts on the Verified test
  split. The 22 reports account for 440 submitted predictions, with 400
  resolved, one unresolved, and 39 empty patches. There were zero grader
  errors, infrastructure failures, or ambiguous failures.
- The registered transcript scanner found 15 isolation-invalid executions,
  all in the Codex cohort. This reduces the adjusted resolved count to 385.
  The scanner's rule was applied without individual exceptions.
- All 440 executions have token counts. No missing-usage imputation is
  required.

The [per-task results](per-task-results.csv) record the model, raw grader
outcome, isolation-adjusted outcome, token counts, availability fields,
registered-model validity, and patch digest for every run and task.
[Machine-readable summary](runs.json) contains cohort and combined metrics,
registration and runner digests. The [grader receipts](grader-receipts.json)
contain the 22 grader report and prediction digests. The per-run files contain the full metrics for the
[Claude cohort](runs-claude.json), [Codex cohort](runs-codex.json), and
[pooled observations](runs-pooled.json). The original 40 task IDs are in [ids_h2.json](ids_h2.json).
