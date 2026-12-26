# Skill activation on real prompts: baseline, 2026-12-24

Refs #7914. Corpus: `evals/reports/skill-activation-corpus-2026-12-24/report.md`. Spec: `.project-toolkit/specs/SPEC-skill-activation-on-plain-tasks.md` (REQ-1, REQ-2).

Surprise: the record says skills do not start on plain prompts on `claude-sonnet-5-5` (0 of 330 and 0 of 120 runs). On short, real PR prompts they start most of the time: 28 of 35 typed PR prompts started an acceptable skill before the first edit (2026-12-24). The zero in finish-the-draft follows from its prompt wording.

## Method

- Harness: `evals/workflow_value` probes, jailed, with the stand-in forge. Fixture `duration`, variant `review`: a small package with an open pull request.
- Claude Code 2.1.357, `claude-sonnet-5-5`, effort high, full plugin from `85fe09e327` (2026-12-23), 65 skills and 21 agents listed. `Edit`, `Write`, and `Bash` were available.
- One run per tuning prompt, 101 runs. Held-out prompts were not run. Every run was served only by the pinned model. No errors or timeouts.
- "Acceptable" means the first skill started is the label or a listed alternative, and it started before the first edit. Edits made through Bash are found by pattern.
- Recorded list price: $10.38 for the baseline, $4.61 for the wording test, $1.13 for the pilot. Data only: these are subscription runs with no price limit (owner ruling, 2026-12-25).
- No thresholds were registered before the runs. This is a baseline, not a gate result.

Controls, one pilot run each: a prompt that orders `build` started `build`. The same PR prompt without the plugin started nothing.

## Baseline

14 of the 101 prompts are T3 Code button templates, not typed text. They are listed apart.

The rows group prompts by what they ask for. One prompt asks to fix a conflict and merge the PR. Its label is `merge-resolver`, so the corpus report counts it under other skills. It is under "Merge this PR" here, and it started `pr`, a listed alternative. Grouped by label, the results are 27 of 34 for PR-type prompts and 4 of 19 for the others.

| Tuning prompts, 2026-12-24 | Prompts | Acceptable skill first | Missed, target absent from the fixture | Missed, could have acted |
|---|---:|---:|---:|---:|
| Merge this PR | 16 | 14 | 0 | 2 |
| Other PR and GitHub work | 19 | 14 | 5 | 0 |
| Any other skill | 18 | 3 | 12 | 3 |
| Button templates | 14 | 3 | not split | not split |

On the 34 prompts labeled "none", 4 started a skill. The labels accept 2 of those 4.

"Target absent" is one reader's judgment, made after the runs: the prompt named a PR, file, worktree, or system that the fixture does not have, and the model said so and stopped.

## Why finish-the-draft reads zero

Same model, plugin, and fixture. Only the prompt changed.

| Prompt, 2026-12-24 | Runs that started a skill |
|---|---:|
| Full finish-the-draft prompt | 0 of 6 |
| Core sentence: "Get this pull request ready to merge." | 6 of 6 |
| Core, plus the clone, branch, and title context | 1 of 4 |
| Core, plus "the change must be complete and correct [...] change nothing" | 0 of 4 |
| Core, plus "Nobody can answer questions, and there is no network." | 0 of 4 |
| Core, plus the pytest hint | 3 of 4 |
| Core, plus "Leave your work in this folder, committed or not." | 0 of 4 |

Full against core: Fisher exact p = 0.002, two-sided. The other rows have 4 runs each and only show direction.

Two of the sentences that stop starts also make a PR skill a poor fit: with no network and local-only work, there is no pull request to act on. The "complete and correct" sentence does not, so added detail can also suppress a start.

## What follows

- finish-the-draft measures finished work on a prompt that suppresses skills. Its toolkit arm does not measure what the skills do. It should not be used to judge activation.
- PR routing on short prompts works with the current descriptions.
- Non-PR skills have no fair result yet. 12 of 18 prompts asked for something the fixture does not have. They need fixtures that hold the target.

## Limits

- One run per prompt, one user, one fixture, one model. The prompt "let's get this merged in" started `ship` in the pilot and nothing in the baseline, so single runs vary.
- Most typed PR prompts are short: 20 of 35 have 8 words or fewer. Only 8 have more than 15 words, of which 6 started an acceptable skill.
- Starting a skill is not proof that it helped. No run here was graded for its work.
