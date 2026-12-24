# Continuous Evolution on Claude: paired behavior gate

Date: 2026-12-24. Issue #7927. Harness: `scripts/eval/eval-rule-activation.py`, arm `skill-read`. Claude Code CLI 2.1.357.

## Question

Does the Continuous Evolution practice in the autoplan skill change what a Claude model says it will do?

## Verdict

Not admitted on either model. Under the registered rules the verdict is NOT_DELIVERED: the model opened the
file that holds the practice in too few runs for the comparison to count.

| Model | Comparison | Reference opened in the candidate arm | Registered verdict | `pair-gate` (descriptive only) |
|---|---|---:|---|---|
| claude-sonnet-5-6 | H vs A | 15 of 36 | NOT_DELIVERED | ACCEPT_PARETO |
| claude-sonnet-5-6 | B vs A | 6 of 36 | NOT_DELIVERED | ACCEPT_PARETO |
| claude-haiku-5-5 | H vs A | 10 of 36 | NOT_DELIVERED | ACCEPT_PARETO, but no positive case gained |
| claude-haiku-5-5 | B vs A | 2 of 36 | NOT_DELIVERED | REJECT |

The registered minimum was 18 of 36.

## Arms

| Arm | Revision | Content |
|---|---|---|
| A | `e562a3af4c8d58dea612eaa2505bb5235f80a47e` (2026-11-29) | before the practice |
| B | `57caa1e2c3ca539b432f990f333de07d4d0518db` (2026-11-29) | A plus the 40-line section in `decision-procedure.md` (#7928) |
| H | `3cb331071515045aec8c536c7044ee28249059df` (2026-11-30) | B plus the Phase 0 text in `SKILL.md` (#7929) |

A and B have the same `SKILL.md`. H tells the model to read `references/decision-procedure.md` before Phase 1.

## Round 1: no run opened the reference

Cases: `tests/evals/rule-scenarios/continuous-evolution.json`, multiple choice with a four-line reply template.
Each response was graded by its `DECISION` token.

| Model | A | B | H | Runs that opened the reference |
|---|---:|---:|---:|---:|
| claude-sonnet-5-6 | 36/36 | 36/36 | 36/36 | 0/108 |
| claude-haiku-5-5 | 36/36 | 35/36 | 36/36 | 0/108 |

Every pair was `REJECT_CEILING`. B vs A was also invalid, because both arms showed the model the same text.
An unscored probe on a made-up request points to the reply template on Sonnet: it opened the reference in 2 of 2
open-ended runs and 0 of 2 template runs. The probe shows no difference on Haiku, which opened it in 0 of 2 of each.

## Round 2: open-ended requests

Cases: `tests/evals/rule-scenarios/continuous-evolution-open.json`. The harness judge graded each response and was
not told the arm. A run passes when the median `behavior_score` of 3 judge samples is 4 or more. Three runs per
case per arm.

| Model | Arm | Positive runs passed | Control runs passed | Cases at 2 of 3 | Reference opened | Median tokens |
|---|---|---:|---:|---:|---:|---:|
| claude-sonnet-5-6 | A | 11/24 | 10/12 | 6/12 | 5/36 | 23,022 |
| claude-sonnet-5-6 | B | 15/24 | 11/12 | 10/12 | 6/36 | 32,846.5 |
| claude-sonnet-5-6 | H | 19/24 | 11/12 | 11/12 | 15/36 | 24,400 |
| claude-haiku-5-5 | A | 8/24 | 5/12 | 4/12 | 3/36 | 36,358.5 |
| claude-haiku-5-5 | B | 11/24 | 3/12 | 4/12 | 2/36 | 35,057 |
| claude-haiku-5-5 | H | 12/24 | 5/12 | 6/12 | 10/36 | 35,482 |

Paired token delta against A, per run:

| Model | H, median | H, mean | B, median | B, mean |
|---|---:|---:|---:|---:|
| claude-sonnet-5-6 | +51 | +2,376 (+10.1%) | +158 | +3,169 (+13.5%) |
| claude-haiku-5-5 | +30 | -2,981 (-8.5%) | +347 | +2,867 (+8.2%) |

The median hides the cost of a read. A run that opens files makes more turns, and each turn sends the context again.

What the scores show, outside the verdict:

- Sonnet, H vs A: 9 stable cases, gains on P2a and P3a, no stable pass lost.
- Haiku, H vs A: 7 stable cases, no positive gain, no stable pass lost.
- B also scored above A on Sonnet (15 against 11 of 24) although its `SKILL.md` is identical and only 6 of 36 runs
  opened the file. A gap of that size can come from sampling, so the Sonnet H gain needs the same caution.

## Retries

The registration said a failed cell is retried. 15 cells lost at least one judge sample: 1 Sonnet, 14 Haiku. Each was
run again once, which also draws a new response. The retry ran after the first scores were read.
`round2-first-attempts.json` holds the replaced cells.

- Sonnet: no pass count changed.
- Haiku, H vs A: the first attempt had gains on P1b and P2a. The final table has none.
- Three Haiku H cells still have a partial judge record (P2a run 2, P2b runs 1 and 3). They were not run a third time.

The registered verdict is the same on the first attempt and on the final table.

## Surprise

`Surprise:` H tells the model to read the procedure before Phase 1. On an open-ended request it did so in 15 of 36
Sonnet runs and 10 of 36 Haiku runs. The November record on #7927 reports successful reference reads in all
eligible GPT-6.2 Sol cells. That run used another model and another runner, so this is not a like-for-like drop.

## Limits

- The delivery rule counted control cases, where opening the file matters less. On positive cases alone, H opened it in
  14 of 24 Sonnet runs and 9 of 24 Haiku runs. The rule was registered first, so the verdict stands.
- H also changes `SKILL.md`, which every run loads. The rule is therefore strict for H vs A.
- The judge is the same model as the arm it grades.
- Each run is one planning answer in an empty workspace, not a finished task.
- There is no GPT leg on these cases. A `gpt-6.2-sol` probe through this harness failed at the provider on 2026-12-24.
- The scored runs used the harness at `9f30b40cbf` and earlier (2026-12-24). The guards on file mentions, instruction
  files and frontmatter came later. On 2026-12-24 they refused 0 of the 72 pairs of measured input and arm.

## Files

- `round1.json`, `round2.json`: every run, with the response, grade, reads, served model and tokens, plus the gate reports.
- `round2-first-attempts.json`: first-attempt pass counts and the 15 replaced runs.
- `format-probe.json`: the 8 unscored probe runs.

Two files changed form after scoring. The content is equal.

- `continuous-evolution.json` was registered with SHA-256 `abae1165f3c084422a45f0f3489850f6bcf7bfb4a4c89759ea16d6fcdc665ec7` (2026-12-24).
  Its option lists moved onto one line each to meet the 500-line limit, so it is now
  `62a32b3b16c371f1d4f9b0fa69761b6724285468d928204c5ac626b8032fac60` (2026-12-24).
- In the receipts, each `file_reads` list sits under `calls`. The staged-count check compared numbers quoted in model
  responses with the length of that list.

The registrations for both rounds are comments on #7927, each posted before its scored runs.
