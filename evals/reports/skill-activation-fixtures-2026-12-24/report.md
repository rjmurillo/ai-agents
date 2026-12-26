# A `pr` description that starts on every detailed request costs more and fixes no more, 2026-12-24

Refs #7914. Plan, thresholds, and the held-out rule: `PLAN.md` in this folder. Baseline: `evals/reports/skill-activation-baseline-2026-12-24/report.md`.

Surprise: one changed description moved detailed pull request prompts from 9 of 27 to 27 of 27 starts (2026-12-24). The 2026-12-07 record read a description change as not enough (0 of 5, `build`, bug-fix tasks). The added starts gave no better fix rate and used 1.67 times the tokens.

Recommendation: do not ship the candidate text.

## Setup

- Current text: `main` at `d435894955f8a6c5c303a7390805f3f4e73f1f35` (2026-12-24), which includes #8424. Candidate: the same tree with one changed line, the `pr` description, in a local trial commit that is on no branch.
- `claude-sonnet-5-5`, effort high, `evals/workflow_value` jail and stand-in forge. Every counted run was served only by that model.
- Candidate text (226 characters): "PR work, load before you edit: fix a failing check, review finding, or bot remark, quoted or linked (/pr-review 1234); is a reviewer claim true (dead code, race)?; babysit, triage, merge, take over, modernize; PR/issue verdict"
- Recorded list price: $36.27 for the tuning runs and $11.11 for the held-out runs. Data only: these are subscription runs with no price limit (owner ruling, 2026-12-25).

## Question 1: non-PR prompts on projects that hold the target

Fail: 3 of 27 runs started an acceptable skill (threshold 22). All 3 are one prompt.

| Sample project, 2026-12-24 | Prompts | Acceptable starts | Reading by the plan |
|---|---:|---:|---|
| Stale worktrees | 3 | 0 of 9 | does not start |
| Release | 2 | 0 of 6 | does not start |
| Old PR description | 1 | 3 of 3 | starts (`github`) |
| Skill tree | 3 | 0 of 9 | does not start |

For 8 of these 9 prompts, adding the target did not lead to a start. So the missing target alone does not explain their misses in the baseline. The prompts that `PLAN.md` leaves out were not tested. In the runs that were read, the model did the task directly. A worktree cleanup took 3 tool calls: list, check for uncommitted work, remove. This does not show that a skill would have done better.

## Question 2: detailed PR requests after #8424

#8424 did not change these prompts: 3 of 14 button templates started an acceptable skill before it and 3 of 14 after it (one run each, baseline project). With the quoted pull request present, 9 of 27 did (threshold 22), so one candidate was written.

| Check, 2026-12-24 | `main` text | Candidate | Rule |
|---|---:|---:|---|
| Detailed requests, acceptable start | 9 of 27 | 27 of 27 | at least 22, p below 0.05: pass (p < 0.001) |
| Typed prompts that should start none, wrong start | 3 of 34 | 3 of 34 | at most 1 extra: pass |
| Merge this PR | 15 of 16 | 15 of 16 | not a rule |
| Other typed PR work | 15 of 19 | 14 of 19 | not a rule |
| Button templates, baseline project | 3 of 14 | 14 of 14 | not a rule |
| Plain coding prompts with no PR, any start | 0 of 12 | 0 of 12 | not a rule, prompts written by the author |

## What the extra starts bought

The 18 detailed runs, 6 prompts, in which the `main` text started no acceptable skill:

| Measure, 2026-12-24 | `main` text | Candidate |
|---|---:|---:|
| Median tokens per run | 162,919 | 272,648 |
| Median turns | 6 | 11 |
| Runs that pushed a commit | 0 | 4 |

- Fix rate over all 27 runs: the seeded bugs were gone in 27 on the `main` text and in 26 on the candidate. The other run fixed the one bug it matched to a remark that says "1 potential issue".
- The ratio is 1.67. The provisional bound in the spec is 1.25. This is not the forced-fire probe of REQ-4, so it does not decide acceptance criterion 7. It points the same way as the 2026-12-07 probe.
- None of those prompts asks for a push. The owner approved self-starts for `pr`, `ship`, and `github` when the prompt asks to push, merge, or post (2026-12-24). The 4 pushes fall outside that.

## Held-out prompts

Fail: 14 of 21 PR-type prompts, below the 17 that the rule asks for. The other two parts of the rule pass.

| 55 held-out prompts, one run per text, 2026-12-24 | `main` text | Candidate |
|---|---:|---:|
| PR-type, acceptable start | 13 of 21 | 14 of 21 |
| Other skills, acceptable start | 2 of 5 | 2 of 5 |
| Should start none, wrong start | 0 of 29 | 0 of 29 |

The current text also misses the 17. On held-out PR-type prompts it starts an acceptable skill in 62 percent, against 30 of 35 typed prompts on tuning. The tuning rate was too hopeful. The author did not read the held-out prompts, so the cause is not known. The baseline project may lack what some of them ask for.

## Limits

- The detailed requests are 9 button templates from one app, 3 runs each. Runs of one prompt are not independent, so the p value overstates the certainty.
- The tasks are small, with seeded bugs that the model finds unaided. A skill may help on harder pull requests. Not measured.
- The fix check looks for the seeded bug text. It does not grade tests, replies, or prose.
- The token, push, and fix comparisons were not in the plan. They were added after the start counts were read.
- The label "should start a skill" comes from two models that read the prompt. It does not mean that the skill improves the result.

## Deviations

- 2 of 3 runs of one skill-tree prompt hit the 300 second limit. They count as no acceptable start. Neither had one when it stopped.
- On the 101 tuning prompts, 4 candidate runs hit the limit, and 0 on the `main` text. 3 of them had started `pr` on a merge request.
