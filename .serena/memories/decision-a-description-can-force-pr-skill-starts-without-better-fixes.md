# A description can force `pr` skill starts without better fixes

## Question

Does a skill description change make a skill start on `claude-sonnet-5-5` when edit tools
are present, and does the start pay for itself?

## Conventional answer

A description alone does not move it: `probe-desc` read 0 of 5
(`evals/reports/skill-activation-diagnosis-h1-2026-12-07/report.md`). The goal of issue
7914 treats more starts as progress.

## First-principles position

A start is a cost until the result improves. Count starts, tokens, side effects, and the
work result together.

## Evidence

Surprise: one changed `pr` description took detailed pull request prompts from 9 of 27 to
27 of 27 starts (2026-12-24, plugin from `d435894955`). In the 18 runs that gained a start,
median tokens rose from 162,919 to 272,648 (1.67 times), 4 runs pushed a commit that the
prompt did not ask for, and the fix rate did not rise (27 of 27 before, 26 of 27 after).

Held-out PR-type prompts: 13 of 21 starts on the old text, 14 of 21 on the new one.

Limits: 9 button-template prompts, small tasks with seeded bugs, one model.

## Decision

Do not ship a description because it raises starts. Require a better result, or the same
result at a cost inside the bound. Method and numbers:
`evals/reports/skill-activation-fixtures-2026-12-24/report.md`.
