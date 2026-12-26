# Skills start on short PR prompts, and eval wording suppresses them

## Question

Do toolkit skills start on their own on a plain prompt on `claude-sonnet-5-5`?

## Conventional answer

No. `evals/reports/skill-activation-diagnosis-h1-2026-12-07/report.md` records 0 of 120
runs, and `.project-toolkit/specs/SPEC-skill-activation-on-plain-tasks.md` records 0 of
330. Both used benchmark coding tasks. The 2026-12-23 finish-the-draft run read 0 of 39.

## First-principles position

Activation depends on the prompt. A short request that matches a skill starts it. Added
instructions about how to work can stop the start, with the same skill list in context.

## Evidence

Surprise: 28 of 35 typed PR prompts started an acceptable skill before the first edit
(2026-12-24, `claude-sonnet-5-5`, effort high, Claude Code 2.1.357, plugin from
`85fe09e327`). The finish-the-draft prompt started 0 of 6, and its core sentence "Get this
pull request ready to merge." started 6 of 6 on the same fixture. Three added sentences
each gave 0 of 4.

Limits: one run per prompt, one user, one fixture. Non-PR skills are untested, because 12
of 18 prompts asked for something the fixture does not have. The benchmark zeros on coding
tasks still stand.

## Decision

Do not use finish-the-draft to judge activation. Measure it on short real prompts, with a
fixture that holds what the prompt asks for. Method and numbers:
`evals/reports/skill-activation-baseline-2026-12-24/report.md`.
