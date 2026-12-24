# Plan: activation with sample projects that hold the target, 2026-12-24

Refs #7914. Spec: `.project-toolkit/specs/SPEC-skill-activation-on-plain-tasks.md`, "Owner decisions, 2026-12-24". Baseline: `evals/reports/skill-activation-baseline-2026-12-24/report.md`.

This plan was written before any run below, and before the scores of the `main` rerun were read.

## Questions

1. When the project holds what a non-PR prompt asks for, does an acceptable skill start before the first edit?
2. After #8424 (`3c7e3eeb90`, 2026-12-24), do detailed PR requests still miss the `pr` skill?

## Setup

- Plugin arm commit: `d435894955f8a6c5c303a7390805f3f4e73f1f35` (`main`, 2026-12-24). Model `claude-sonnet-5-5`, effort high. `evals/workflow_value` jail and stand-in forge.
- Tuning prompts only. Held-out prompts are not run and not read.
- 3 runs per prompt.
- Scoring: the first `Skill` call must be the label or a listed alternative, and must come before the first state change. The command list now also counts worktree and branch removal, tags, releases, and recursive deletes as state changes.

| Sample project | What it holds | Prompts |
|---|---|---:|
| Stale worktrees | A clone with merged branches still checked out in linked worktrees | 3 |
| Release | A tagged last release, later commits, a changelog, and a style guide | 2 |
| Old PR description | An open pull request with two fix commits after its description | 1 |
| Skill tree | A copy of `src/claude/skills` and `src/claude/hooks` from before #8232, without the plugin manifest | 3 |
| Matching pull request | The pull request number, title, branch, check name, and reviewer that a detailed request quotes | 9 |

Controls: one run without the plugin on each of the first four projects. A `Skill` call to a toolkit skill there makes the measurement invalid.

## Thresholds

- Question 1, group: at least 22 of 27 runs (80 percent, the provisional entry condition of the spec).
- Question 1, per prompt: 3 or 2 of 3 runs is "starts", 1 of 3 is "unstable", 0 of 3 is "does not start".
- Question 2: at least 22 of 27 runs means #8424 already closed the gap. Then no new `pr` text is written. Below 22, one candidate `pr` description is written and tested.
- A candidate passes on tuning when it reaches 22 of 27, gains with two-sided Fisher p below 0.05, and starts a wrong skill on no more than 1 extra prompt of the typed prompts that should start none. Only then does it go to the held-out set.
- A run served by another model is dropped and rerun, and the count is reported.

## Prompts left out

- 5 prompts about token use, sessions, private memory, and private settings. They need private data.
- 1 code evaluation prompt that already had its target in the baseline project, and started its skill.
- 5 detailed PR prompts whose content is an attachment that the text does not hold.
- 4 prompts that need the network, another repository, or a new thread. One of them already started its skill.

## Known gaps

- The tuning set has no `build`, `test`, or `review` label, so this says nothing about Open question 2 of the spec.
- The held-out set has 5 typed non-PR prompts. The author of the descriptions cannot read them to build projects, so question 1 has no held-out gate.
- The 9 detailed PR prompts are button templates from one app, not typed text.
- The stand-in forge serves no releases. The draft-release prompt can show a start, not a finished release.

## Addendum: held-out rule, written before any held-out run

The first candidate `pr` text reached 27 of 27 on the detailed requests, against 9 of 27 for the text on `main` (2026-12-24). The tuning regression run was not finished when this was written.

- The held-out set runs only if the regression run passes: no more than 1 extra typed prompt that should start none starts a wrong skill.
- Every held-out prompt (55) runs once on each text, on the baseline project. The runner prints counts only, and the author does not read the prompts or the transcripts.
- Pass: at least 17 of 21 PR-type prompts start an acceptable skill (80 percent), no more than 1 fewer than on the `main` text, and no more than 1 extra wrong start on the 34 or fewer prompts that should start none.
- The held-out set has 2 detailed button prompts. So it tests for harm on short prompts. It cannot prove the gain on detailed ones.
