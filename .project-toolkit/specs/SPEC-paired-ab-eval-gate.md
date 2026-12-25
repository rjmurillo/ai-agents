# Paired A/B evaluation and the gate that turns it into a verdict

Status: Draft, 2026-11-29. Owner: Richard Murillo.
Scope: one evaluation design and one verdict rule for the `project-toolkit` plugin against the base model: arms, runs, slices, controls, decision table, report. It does not design the harness code.
Evidence of record: `evals/reports/swe-bench-verified-toolkit-ab-2026-11-29.md`.
Related: #7914 (tracking, `Refs` only), #7877, #7646, `.project-toolkit/specs/PRD-toolkit-net-improvement-over-base-model.md`, `.project-toolkit/specs/SPEC-skill-catalog-listing-caps.md`, `.project-toolkit/specs/SPEC-skill-activation-on-plain-tasks.md`, `.project-toolkit/specs/SPEC-plugin-passive-context-cost.md`.

## Direction of record

The owner wrote on 2026-11-29:
"The fix is not done until the paired re-eval proves a NET improvement over the base model.
[...] rerun the eval: base model vs toolkit, same tasks, same model, one variable changed,
multiple runs per arm, failed runs counted, medians and spread for pass rate and tokens per task.
Pass bar: higher pass rate at comparable cost, or equal pass rate at materially lower cost.
Parity at 2x cost is a fail and gets reported as one."

Only the quoted text is the owner's. The rest is measurement, repository record, or this spec's reading.
Reading: "one variable changed" means the plugin is installed and nothing else changes.
Reading: "materially lower cost" means lower than the base arm. The other reading, lower than today's toolkit, is an owner input.

## Problem

The runs of 2026-11-28 and 2026-11-29 cannot carry a verdict against the owner's bar. Five defects:

1. One run per toolkit arm. Two base runs differ on 4 of 45 hard instances (2026-11-29), so one toolkit run cannot be told from noise.
2. No threshold was registered before the scores. A reader can argue every cell after the fact.
3. The serving model changed in a rate-limit window, and the client's own usage summary did not show it. Only the per-message record did. 7 runs mixed models and 47 ran on the other model only (2026-11-28).
4. The runner is not in the repository. A search of `scripts/`, `evals/`, `src/`, and `tests/` at `df26bfb752` (2026-11-29) for `run_arm.py` and `swebench` found no runner.
5. The tasks score bug fixes only. Review, push, ship, and PR work is what users run, and no task scores it.

One pair changes one variable. On the 40 sampled instances (2026-11-29), toolkit as shipped resolved 34 of 40 against 34 of 40 for the base arm. Median tokens per task were 175,410 against 86,930, so R = 2.02. The hard-slice toolkit arms had rule files copied in by hand. This spec calls them "toolkit with rules copied in", never "plugin only".

## Step 0 First Principles

### Q1 Demand Reality
The owner, 2026-11-29: "The fix is not done until the paired re-eval proves a NET improvement over the base model." The owner also asked for the durable parts to be documented.

### Q2 Status Quo
A maintainer runs each arm once with a script outside the repository. A table shows resolved counts and cost. No rule says which table is a pass, so the reader decides after seeing the numbers.
Reframing: kept. The owner set the bar. This spec fixes the rule before the scores exist.

### Q3 Desperate Specificity
The owner needs one answer: does the plugin meet the bar, yes or no. The 40-instance pair reads "parity at about 2x cost" today (2026-11-29). No registered rule produced that reading.

### Q4 Narrowest Wedge
Register the rule. Run each arm 3 times on one held-out slice of 40 tasks, with an A/A check and a known-bad arm. Estimate $34.18 in CLI dollars at 2026-11-28 prices (see Spend).

### Q5 Observation
The evidence report records: two base runs disagree on 4 of 45 hard instances; no toolkit arm differs from the base arm by more than that; 330 Sonnet-only runs with the toolkit loaded made 0 Skill calls (2026-11-29).

### Q6 Future-fit
The gate takes a tree commit, a client version, a model, and a slice list. A new model or plugin version reuses the rule with a new registration.

## Prior Art and Constraints

| Prior art | Decision |
|---|---|
| `.project-toolkit/architecture/ADR-057-prompt-behavioral-evaluation.md`, amendment 2026-11-28 | Reuse failure classes, served-model check, oracle and known-bad check, noise floor formula (for the detectable effect only). Do not claim it governs this gate. |
| `evals/reports/plugin-skill-preamble-2026-11-28.md` and `evals/reports/skill-description-routing-2026-11-26.md` | Reuse the report conventions: gate written and hashed before scores, "Deviations from the registered plan", "Limits", every discordant pair. |
| `.project-toolkit/specs/SPEC-plugin-eval-migration.md` | Honor its rule on forced calls. Its cost-hold mode uses mean dollars; this gate uses tokens per task, the owner's unit. |
| `scripts/eval/_claude_skill_harness/run.py` | Reuse argv builder, isolated workspace, init-event check. It offers read-only tools and a fixture workspace (#7877). It has no edit or shell tool, so it cannot run a task arm yet. |
| `claude plugin eval` with `--ablation` (ADR-057 line 421) | Assumption: it cannot run edit-tool tasks in a fixture workspace. Not tested. Owner: harness implementer. |

The ADR-057 amendment states: "A baseline and a candidate that differ in judge model, pinned model, or `claudeVersion` are not compared." (`.project-toolkit/architecture/ADR-057-prompt-behavioral-evaluation.md:431`)
Both arms therefore run in one window on one client version. The 2.1.332 numbers of 2026-11-28 are not the baseline.
SPEC-plugin-eval-migration forbids forced calls: "Do not rewrite the prompts to force a tool call." (`.project-toolkit/specs/SPEC-plugin-eval-migration.md:107`)
So the toolkit arm gets a plain task prompt that names no skill.
Search ran 2026-11-29 over `evals/`, `scripts/eval/`, `.project-toolkit/specs/`, and ADR-057. Hindsight was not searched.

## User stories

Format from the user-story skill. Split by workflow steps: register, run, judge, report.
1. As the owner, I want every threshold and the decision table committed before any run, so that no cell can be argued after the fact.
   Given a committed registration, When the runs finish, Then the verdict comes from that table with no edit.
2. As the owner, I want both arms on the same tasks, model, and client version in one window, so that the plugin is the only difference.
   Given a registered run list, When a turn comes from another model, Then that task run is reported and rerun.
3. As the owner, I want spread and a stated detectable effect, so that I know which differences the design cannot see.
   Given 3 runs per arm, When a pass by the second rule prints, Then it says "no harm detected at this sample size".

## Ontology

| Name | Meaning |
|---|---|
| Base arm | Claude Code with no plugin |
| Toolkit arm | The same Claude Code with the `project-toolkit` plugin installed and nothing else changed |
| Plain task prompt | A prompt that states the task and names no skill |
| Run | One pass of one arm over one slice |
| Slice | A fixed list of task ids |
| Task run | One task in one run. The unit of a rerun and of a served-model check |
| Pass rate | Resolved tasks divided by all tasks in the slice, for one run. A failed run counts as not resolved |
| Tokens per task | Input + output + cache creation + cache read tokens of one task run. No repository record defines it; this spec does |
| Cost ratio R | Median tokens per task of the toolkit arm divided by the same for the base arm, on the same tasks |
| Registration | One committed file: thresholds, slices, `r`, model, client version, plugin tree SHA, decision table |

## Requirements

Protocol, one requirement per clause of the owner's direction.
REQ-1. Two arms. Compare the base arm with the toolkit arm.
REQ-2. Same tasks. Both arms run the same slice and prompts, in a fresh workspace per task run.
REQ-3. Same model. Both arms use one model, one effort level, and one client version. Provisional default, owner sets: claude-sonnet-5-5, high effort.
REQ-4. One variable. The harness builds the toolkit arm from a plugin tree at a recorded commit SHA through the client's own plugin loading path. It copies in no rule file, instruction template, instruction file, or setting. It records a tree hash and fails the run if the init event does not list the plugin. The base arm runs the same command with the plugin step removed.
REQ-5. Multiple runs. Each arm runs `r` runs. Provisional default, owner sets: `r` = 3. The arms run interleaved task by task in one window.
REQ-6. Failed runs counted. An error, a timeout, or an empty patch is not resolved and stays in the denominator.
REQ-7. Medians and spread. Pass rate: median over runs, with minimum and maximum. Tokens per task: per run the median over tasks, then the median over runs, with minimum and maximum. The four token parts and dollars print beside it.
REQ-8. Registration. Before any run, one commit holds everything in the Registration term. The report states its SHA-256, commit SHA, and ISO date. A change is a new registration and new runs.
REQ-9. Decision table. Every outcome maps to exactly one verdict, in the stated order (see Decision table).
REQ-10. Detectable effect and fail-fast tokens. The registration and report state it for the chosen `n` and `r`, with the arithmetic. Fail-fast rule (proposal, owner sets): a task run with no usage record enters tokens per task twice, once without a value and once with the largest tokens per task seen in that slice. Both ways give a verdict. If they reach different cells, the result is Inconclusive. This stops an arm that fails early from reading cheap.
REQ-11. Served-model check. Read the model of every assistant message from the transcript, not the run summary. A task run with a turn from another model is invalid, listed by count and id, and rerun.
REQ-12. Failure classes. Each task run gets one ADR-057 class (see Failure classes). The report prints class counts per arm.
REQ-13. Controls. Each window holds an A/A check and a known-bad arm (see Controls).
REQ-14. Isolation. The test container has no network. A scan of every shell command in every transcript looks for fetches of the fix (clone, fetch, download, URL, `gh` calls). A run with a match is invalid.
REQ-15. Check availability before registration closes. If availability fails, report measurements without a verdict. Record activation on the gate runs for diagnosis only.
REQ-16. Slices. One held-out slice decides the verdict. The two used slices are diagnostics.
REQ-17. Counter-metric. Until a review and PR counter-metric runs, the report's first paragraph states that a pass covers bug-fix tasks only.
REQ-18. Harness. The runner lives in the repository, in Python, in the existing eval structure, and reuses the parts named in Integrations.
REQ-19. Report. Contents as in Report. A result of parity at about 2x cost is a fail and is reported as one.
REQ-20. Spend. The registration states task runs and estimated dollars. The report states actual dollars.

## Decision table

Every threshold is "provisional default, owner sets" unless a row says otherwise. Check validity first, then availability, then the grid. Each result lands in one row.

| Step | Test | Result |
|---|---|---|
| 1 | After allowed reruns, invalid task runs exceed the invalid-run cap; or the REQ-10 two-way check reaches different cells; or the A/A check fails twice; or either known-bad control fails to show its expected failure | Inconclusive. No verdict. Cap: not set, owner sets. |
| 2 | The availability check fails | Measurement only. The report may print R and the grid cell it would fall in. No verdict. |
| 3 | Otherwise | The grid cell |

Pass-rate outcome, from the run ranges of `r` runs:
- Higher: toolkit median above base median, and the ranges do not overlap.
- Lower: base median above toolkit median, and the ranges do not overlap. The owner set no default; this is the mirror of "higher".
- Equal: the medians are identical. This is equality of observed medians only.
- Uncertain: the medians differ and the ranges overlap. Overlap alone does not establish equality.

Bands on R: materially lower is at most 0.80. Comparable is above 0.80 and at most 1.25. Above 1.25 and below 1.75 is non-comparable. About 2x is 1.75 or more. The 1.75 edge is this spec's proposal. The measured one-variable token ratio is 2.02; the dollar ratio is about 1.753 using the unrounded sums in `runs.json` (2026-11-29). The token ratio governs this gate. Both columns above 1.25 give the same verdict.

| Outcome | R at most 0.80 | R above 0.80, at most 1.25 | R above 1.25, below 1.75 | R at least 1.75 |
|---|---|---|---|---|
| Higher | Pass by the first rule | Pass by the first rule | Fail: gain at non-comparable cost | Fail: gain at about 2x cost |
| Equal | Pass by the second rule | Fail: no net improvement | Fail: no net improvement at higher cost | Fail: parity at about 2x cost. Reported under that name. |
| Lower | Fail: loss at lower cost | Fail: loss | Fail: loss at higher cost | Fail: loss at about 2x cost |
| Uncertain | Inconclusive | Inconclusive | Fail: no demonstrated gain at non-comparable cost | Fail: no demonstrated gain at about 2x cost |

Sanity rows (one run each, so classification only): the 40-instance pair (34 against 34, R = 2.02) lands in "parity at about 2x cost". The two hard-slice base runs (32 and 30 of 45, 2026-11-29) measure repeat variability; neither is an A/A window with the registered repeat count.

What "equal pass rate" means. The proposal needs identical observed medians, not mere overlap. A pass by the second rule claims equal observed medians and a measured cost reduction at this sample size. It does not establish equality of population pass rates. The owner sets whether a registered non-inferiority margin and its confidence bound are also needed; the sample size must support that margin.

Cells the owner's words do not settle: a gain at R above 1.25 (Fail here), parity at R between 0.80 and 1.25 (Fail, "no net improvement"), and the R edges. R has no spread clause. The grid uses the ratio of the two medians and the report prints the range of R over run pairs. The two hard-slice base medians, 190,409 and 173,939, give a ratio of 1.09 (2026-11-29). The owner input on cost thresholds covers whether R's range must stay inside a band.

## Detectable effect

Inputs, measured 2026-11-29: two base runs on the 45 hard instances disagree on 4. Run A resolved 3 only, run B resolved 1 only. The per-task difference d is -1, 0, or +1. The sum of d squared is 4. The mean of d is 2/45 = 0.0444.
- s squared = (4 - 45 x 0.0444 squared) / 44 = 0.0889, so s = 0.298.
- Standard error at `r` = 1, `n` = 45: 0.298 / sqrt(45) = 0.0444, or 4.4 points. For `r` runs, divide by sqrt(`r`).
- Detectable effect, 80% power, two-sided 5%: 2.8 x standard error.
- ADR-057 floor: t(0.975, df) x standard error, with t = 2.015 for `n` = 45 and 2.023 for `n` = 40.

| `n` | `r` | Standard error (points) | ADR-057 floor (points) | Detectable effect, mean test (points) | Instances |
|---|---|---|---|---|---|
| 45 | 3 | 2.6 | 5.2 | 7.2 | 3.2 |
| 40 | 3 | 2.7 | 5.5 | 7.6 | 3.0 |

At `r` = 1 the mean test gives 12.4 and 13.2 points; at `r` = 5, 5.6 and 5.9.

The registered rule is the range rule, so it governs. The mean test is the best case. Simulation, 200,000 trials per cell. Assumption (owner: harness implementer): per-run counts are normal with standard deviation sqrt(`n` x 0.0889 / 2), which is 1.41 at `n` = 45 and 1.33 at `n` = 40, and runs are independent. Chance of "Higher" by true gain at `r` = 3:

| True gain (points) | 0 | 3 | 5 | 7 | 9 | 12 |
|---|---|---|---|---|---|---|
| `n` = 45 | 5% | 25% | 47% | 70% | 87% | 97% |
| `n` = 40 | 5% | 23% | 44% | 66% | 83% | 96% |

At no true difference the chance is 1 in 20 per direction, so two identical arms produce non-overlapping ranges 1 time in 10. The range rule reaches 80% power at about 8 points for `n` = 45 and about 8.6 for `n` = 40 (interpolated). If the toolkit is truly 3 points worse, the ranges overlap 75% of the time at `n` = 45. At 5 points, 53%. So the rule can miss even a loss above 8 points, and frequently misses a loss of 3 points.

Sensitivity. The worst paired comparison on record has 8 discordant of 42 clean instances (forced router against base run A, 2026-11-29). The paired differences sum to zero, so s = sqrt(8/41) = 0.442. Using the same mean-test approximation gives 2.8 x 0.442 / sqrt(45 x 3) = 10.6 points. Independent repeats reduce that approximation by 1/sqrt(r); correlated repeats may not. Assumption: the hard-slice spread holds on the held-out slice.

## Failure classes

ADR-057 classes each run `genuine`, `timeout`, `harness_or_serving`, `refusal`, or `grader_error`. (`.project-toolkit/architecture/ADR-057-prompt-behavioral-evaluation.md:440`)
It states: "A `timeout`, `harness_or_serving`, or `grader_error` run is unscored and reduces n." (`.project-toolkit/architecture/ADR-057-prompt-behavioral-evaluation.md:426`)

| Event in a task run | ADR-057 class | ADR-057 treatment | Treatment in this gate |
|---|---|---|---|
| Grader resolves the task | `genuine` | Passed | Resolved |
| Grader does not resolve a non-empty patch | `genuine` | Failed | Not resolved |
| Empty patch, or agent error | Assumption: `genuine`, or `refusal` if the model declined | Failed | Not resolved, in the denominator |
| Timeout | `timeout` | Unscored, reduces n | Not resolved, in the denominator even when the partial patch passes grading. The patch grade may be reported separately as a diagnostic. |
| Grader or container fault | `grader_error` | Unscored, one rerun | Regrade the same patch. Never rerun the agent. Report the regrade. |
| A turn from another model | `harness_or_serving` | Unscored, reduces n | Invalid. Rerun the task run. Never dropped without a report line. |

The difference on timeouts. ADR-057 leaves a timeout unscored and reduces n. The owner says failed runs are counted. For this gate the owner's direction governs and ADR-057 stays unchanged. An ADR-057 amendment is the owner's decision (the owner input on failed and timed-out runs). The invalid-run cap and any run extension are not set. Proposal, owner sets: one rerun per task run. A task run still invalid after it counts as not resolved.

The floor does not govern this gate. ADR-057 says it "binds the keep decision of a hillclimb, not the regression gate". (`.project-toolkit/architecture/ADR-057-prompt-behavioral-evaluation.md:437`) This gate is a different decision with a different runner. The formula appears here only to state the detectable effect and an optional margin.

## Controls

An A/A check and a known-bad arm run in the same window and on the same client version as the gate runs.
- A/A. A second set of `r` base runs on the held-out slice is compared with the first. Their ranges must overlap and R must be in the comparable band. The A/A control tests reproducibility, not the product pass criterion. Two identical arms produce non-overlapping ranges 1 time in 10 by chance. Rule (proposal, owner sets): one fresh A/A is allowed after a failed one, and both are reported. A second failure makes the result Inconclusive and the harness suspect. Rerunning until one passes is not allowed.
- Known-bad, cost. The "everything loaded" arm (3.22 times base tokens on the sampled slice, 2026-11-29) must read Fail on cost.
- Known-bad, loss. That arm resolved 35 of 40 against 34 for base (2026-11-29), so it cannot show that the harness detects a real loss. A degraded arm is needed, with a pass rate below base by more than the detectable effect. Its construction (for example a low turn cap) is an Assumption, owner: harness implementer. It must read Lower.
- Oracle, no model spend. Each held-out gold patch must resolve and an empty patch must not. The gold check of 2026-11-28 resolved 3 of 3. ADR-057 holds the same idea: "One case any correct harness satisfies must score 1.0 and its inverted copy 0.0." (`.project-toolkit/architecture/ADR-057-prompt-behavioral-evaluation.md:439`)

A control failure means no verdict from that window.

## Entry conditions

The owner decision D8 B2 (2026-12-06) supersedes the original PRD's activation requirement for this gate.
The [H1 registration](../../evals/reports/swe-bench-paired-ab-h1-2026-12-06/registration.md) and
[H2 registration](../../evals/reports/swe-bench-paired-ab-h2-2026-12-09/registration.md) both apply this rule.
Step 2 checks availability alone. Once validity and availability checks pass, the grid uses pass rate and R even when no skill starts.
H2 defines availability for its lean arm in D14. The table below describes the full toolkit.

| Condition | Test | Last measured |
|---|---|---|
| Availability: every shipped skill has a description in the listing | Compare the shipped skill-name set of the candidate tree with the toolkit entries in the `skill_listing` attachment. Every shipped skill must appear exactly once with a non-empty description. Missing entries, duplicates, or name-only entries fail. Record client version, context window, and candidate tree hash. | 67 of 104 at `26bcb3c068` (2026-11-29). Not measured at `df26bfb752` (2026-11-29). |

The catalog spec owns availability. It states "a description for every shipped skill". (`.project-toolkit/specs/SPEC-skill-catalog-listing-caps.md:118`)
It asks the catalog thread to "report ListingChars per tree". (`.project-toolkit/specs/SPEC-skill-catalog-listing-caps.md:139`)
REQ-6 of the catalog spec asks for the measured Claude Code budget per context window.

### Activation as a diagnostic

For plain task prompts, report the share of toolkit-arm task runs in which the model starts a `Skill` call before the first edit.
Count only runs served entirely by the requested model. The target in the activation spec does not affect this verdict.
On 2026-11-28, Sonnet started a skill in 0 of 330 Sonnet-only runs. Another model started a skill in 51 of 54 runs. Exclude those runs from the Sonnet share.

## Slices

| Slice | Content | Use |
|---|---|---|
| Hard | 45 instances (2026-11-29) labeled "1-4 hours" or ">4 hours" | Diagnostic |
| Sampled | 40 instances (2026-11-29), seed 20261128, ">4 hours" excluded | Diagnostic |
| Held-out | 40 fresh instances | The verdict |

The hard and sampled slices share 3 instances: `django__django-13212`, `django__django-13837`, and `sphinx-doc__sphinx-11510`. The union is 82 tasks (2026-11-29, set intersection of the two id lists).

Contamination risk. The activation fix may be tuned on the used slices (2026-11-29). Selection: if several fix variants run and the best is kept, it carries luck, and two base runs already differ by 4 of 45. Fit: a fix may fire on these prompts and nowhere else. A pass on the used slices alone shows a fix that fits them.
Constraint. The base arm resolved 34 of 40 on the sampled slice (2026-11-29). A fresh slice of that kind leaves 6 failures, 15 points of headroom. The first rule needs about 3 of them, so the second rule is the likelier path.

| Option | Description | Task runs, `r` = 3, two arms | Dollars | Note |
|---|---|---|---|---|
| H1 | One fresh draw of 40, excluding all 82 used ids, same rule as the sampled slice, new seed. Ids hashed and committed before the fix freezes. | 240 | $18.63 | Mean-test effect 7.6 points |
| H2 | Two fresh draws of 40, gated as 80 | 480 | about $37.3 | About 5.4 points |
| H3 | Gate on the used slices, stated as not held out | 510 | about $61 | Exploratory only |

Recommendation: H1, with H3 as a diagnostic that does not gate. Freeze the plugin tree SHA and client version before the held-out ids run. Tuning rounds that touch held-out ids must be 0. The owner sets the option. H2 is the next step if the owner wants a gain below 7 points resolved.

## Counter-metric for review and PR work

Search, rechecked at `df26bfb752` (2026-11-29) over the four skill folders under `evals/skills/` (review, push-pr, ship, pr-comment-responder), `evals/code-review-catch-rate/`, and `scripts/eval/eval-e2e-delivery.py`.

- 29 cases exist for the four skills (2026-11-29): review 8, push-pr 4, ship 12, pr-comment-responder 5. All 29 prompts carry `allowed_tools: ["Skill", "Read", "Glob", "Grep"]`. Example: `evals/skills/review/S1/prompt.md:7`. The model has read-only tools and the case grades a stated-intent answer.
- Their 45 grader files (29 type "llm", 16 type "regex") all set `arm: "both"`, so a with-skill and a without-skill arm exist in the case format. I read no result of these cases.
- The catch-rate corpus tests agent text. The reviewer sees "The introducing diff and its commit subject." (`evals/code-review-catch-rate/README.md:21`) Its baseline reads "3/32". (`evals/code-review-catch-rate/README.md:39`) At that size it cannot show a small loss.
- The e2e delivery script scores a plan: "plan quality, NOT delivered code". (`scripts/eval/eval-e2e-delivery.py:11`)

Finding: in the paths searched, no eval scores review, push, ship, or PR work as delivered work in a tool session with the plugin on and off. Issue #7877 touched the gap: it added read-only tools and fixture files to the skill harness. Issue #8416 covers edit and shell tools.
Requirement that follows: REQ-17 keeps the claim bounded. Proposed guardrail, the owner decides whether a pass requires it: the 29 cases (2026-11-29) with and without the plugin, scored by their graders, plus the catch-rate corpus in two arms. The breach threshold is not set. A pass on this gate does not cover review or PR work.

## Integrations

- `scripts/eval/_claude_skill_harness/run.py` builds the argv, uses a fresh workspace, and fails the run when the init event does not list the installed skill. Issue #7877 added `tools` (`Read`, `Glob`, `Grep`) and `prepare` for fixture files. A task arm also needs edit and shell tools, which the module refuses. Reuse the module. Do not copy it.
- Issue #7646 asks every claude-cli runner to record its transport block. The new runner records it.
- `scripts/eval/_claude_stream.py` records the model of each assistant message. The served-model check reads that field. (`scripts/eval/_claude_stream.py:4`)
- The official SWE-bench grader, version recorded in the registration, grades patches in a container with no network.
- Failure mode: the gateway returns 429 for the requested model and the client switches models. REQ-11 catches it.

## Data model

- Registration: identity is its commit SHA. Invariant: committed before the first run, with its SHA-256.
- Task run: identity is (arm, slice, run index, task id, rerun index). Invariant: carries models per message, class, four token parts, dollars, status, patch size, plugin tree hash. A Verdict is one row of the decision table for one Registration.

## Failure modes

- A serving change hides in a run summary (REQ-11). Identical arms produce non-overlapping ranges by chance (one fresh A/A, then Inconclusive). A task run with no usage reads cheap (REQ-10). The agent fetches the fix (REQ-14).
- The plugin loading path differs from a user install. Assumption: the `--plugin-dir` flag of 2026-11-28 equals an install for this purpose. Owner: harness implementer.
- No pass is reachable on cost. Mitigation: one cheap R check (about $4, the $3.95 toolkit-as-shipped price) before `r` = 3 spend. The owner decides whether to stop.

## Security

The agent runs untrusted task repositories in a per-run home and config directory. The test container has no network. No credential enters a report. Transcripts stay outside the repository; publish counts and ids only.

## Observability

Proof metric: the verdict row for the held-out slice. Secondary: activation share, turns per task, cached context read per turn (23k tokens base against 46k to 55k for toolkit arms with rules, hard slice, 2026-11-29). Guardrails: failed-run share and other-model task run share, per arm.

## Report

The verdict report lives in `evals/reports/`. Contents:
1. First paragraph: the verdict row and the bug-fix-only statement (REQ-17).
2. Method block: harness, model, effort, client version, plugin tree SHA, registration commit with SHA-256 and ISO date, slices, `r`, base commit, window, arms.
3. Per-arm, per-run table: resolved, pass rate, median tokens per task, four token parts, dollars, class counts, invalid count.
4. Median and range per arm, R, the grid cell, and every discordant pair.
5. Control results, the availability result, and the activation share as a separate diagnostic.
6. Tokens, dollars, and actual task runs against the registered count.
7. Limits: one model, one effort level, headless, single prompt, bug-fix tasks only, the detectable effect.
8. Deviations from the registered plan, one line each, or "none".

A result of parity at about 2x cost prints as "Fail: parity at about 2x cost".

## Spend

Basis: CLI-reported dollars at 2026-11-28 prices from the evidence report. They are not metered invoices (Assumption, owner: the dollar figure tracks real spend). Base: $2.26 on the sampled slice, $4.81 and $5.08 on the hard slice. Toolkit as shipped: $3.95 on the sampled slice. Hard-slice toolkit arms had rules copied in: $9.03 to $11.82 in recorded non-null dollars, summed per arm from `cost_usd` in the baseline `runs.json`. Plugin only on the hard slice is not measured.

| Package | Arithmetic | Task runs | Dollars |
|---|---|---|---|
| A: H1 gate, `r` = 3 | 3 x (2.26 + 3.95) | 240 | $18.63 |
| A: A/A, 3 base runs | 3 x 2.26 | 120 | $6.78 |
| A: known-bad, 1 run each | 6.51 (everything loaded) + 2.26 (degraded arm, Assumption: costs at most base) | 80 | $8.77 |
| A total | 18.63 + 6.78 + 8.77 | 440 | $34.18 |
| B: used slices as diagnostics, `r` = 3 | 3 x (7.20 + 12.98) | 510 | $60.54 |
| A plus B | 34.18 + 60.54 | 950 | $94.72 |

Package B uses a base of $7.20 (hard-slice mean of 4.81 and 5.08, plus 2.26) and a toolkit figure of $12.98 (3.95 plus 9.03 for the hard-slice full-listing arm with rules copied in). B is a proxy, not a bound. Fired skills can add turns. On the other model, fired runs took a median of 17 to 33 turns against 4 to 7 for the base arm on the same instances, with model and window also different (2026-11-28).
ADR-057 spend line: "If cumulative monthly cost exceeds $50 or cumulative time exceeds 2 hours, reassess methodology scope." (`.project-toolkit/architecture/ADR-057-prompt-behavioral-evaluation.md:160`)
The one-time $260 exception covers "all migration passes" only. (`.project-toolkit/architecture/ADR-057-prompt-behavioral-evaluation.md:447`)
Gap (2026-11-29): package A is $15.82 under $50. Package A plus B is $44.72 over. In the ten tabled benchmark arms, recorded non-null CLI dollars sum to $72.83 (hard slice $60.11, sampled slice $12.72). Mixed-model runs and runs without cost records are excluded from that sum. This is not total spend to date. Whether the line covers runs made outside the repository is not recorded. The owner sets the spend line for this evaluation (owner input on spend).

## Out of scope

- The activation fix, passive context cost, and catalog size (own specs, in Related). Edits to any ADR, script, or eval. Other models, clients, and benchmarks.

## Later stage

- The review and PR counter-metric, which needs edit and shell tools that #7877 did not add. Owner: Richard.
- A run extension for an Inconclusive result. Not set. The owner declares it and its size before the first run.
- A second base run on the sampled slice and a third on the hard slice, to measure spread.

## Open questions

Owner inputs, by topic name in "Owner inputs" of `.project-toolkit/specs/PRD-toolkit-net-improvement-over-base-model.md`:
1. Cost thresholds and the "materially lower" reading: R edges, the 1.75 label edge, a spread clause.
2. Pass-rate rule (range rule or ADR-057 floor), and a non-inferiority margin.
3. Decision unit: held-out slice only, or each slice. Held-out option H1, H2, or another.
4. Failed and timed-out runs against ADR-057. Invalid-run cap, reruns, and run extension.
5. Whether a review and PR guardrail is required for a pass.
6. The spend line for this evaluation. The pinned client version and context window, with the catalog thread.
7. Whether `--plugin-dir` equals an install, and the runner's location. Owner: harness implementer.

## CVA summary

Common: every verdict needs arms, runs, a registered rule, and validity checks. Varies: model, client version, slice, thresholds, cost unit. Relationship: one Registration per window. A new model or tree is a new Registration.

## Buy-vs-build decision

Context, not core: an eval runner serves one decision.
Alternatives: (a) `claude plugin eval` with `--ablation`, Assumption that it cannot run edit-tool tasks in a fixture workspace; (b) the evidence run's scripts, which are not in the repository; (c) the skill harness extended by #7877 and #8416.
Recommendation: build on (c), which keeps the isolation and init checks already in the repository.

## Complexity classification

Engineering tier: not estimated. Most of the cost is runs, not code. Problem domain: Complicated. Methodology: registered thresholds, controls, owner review. An ADR-057 amendment on failed runs is the owner's decision; this spec makes none.

## Spec process record

- Step 0: Q1 to Q6 filled from the owner's 2026-11-29 words and the evidence report. Step 0.5: bounded search on 2026-11-29, listed under Prior Art. `chestertons-fence` was not run.
- PM skills: `derisk-measurement-advisor`, `launch-metrics`, and `assumption-mapping` shaped the measurement notes this spec builds on. `user-story` (persona, want, benefit, Given, When, Then) shaped the stories. For `user-story-splitting` I read the pattern list and applied pattern 1, workflow steps.
- Repository skill: `spec`, through the format of `.project-toolkit/specs/SPEC-skill-catalog-listing-caps.md`. Recheck of the measurement notes (2026-11-29): standard errors, floors, and the `n` = 45 power table were recomputed and held. The `n` = 40 power row was assumed there. This spec simulated it.
- Not run: `requirements-interview`, `threat-modeling`, `pre-mortem`, critic review. The implementing thread runs a critic pass before `/plan`.
