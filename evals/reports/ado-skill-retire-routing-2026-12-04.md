# Retire routing eval for the two Azure DevOps skills, 2026-12-04

ADR-131 Decision 5 approved the retire of `windows-image-updater` and `pipeline-validator` (2026-12-01). Decision 2 item 2 admits a retire only when queries aimed at the retired skill reach a wrong skill no more often than before, plus the margin. Draft PR #8001 ran that eval. Every cell failed, and PR #8001 closed without merge on 2026-12-04. The owner then decided to keep both skills (ADR-131, Amendment 2026-12-04, Azure DevOps).

## Method

Harness: `evals/skill-description-routing/route_cli.py`, stub bodies, `Skill` as the only tool, 2 workers. Margin: the harness margin, +0.03 on the wrong-route rate. ADR-131 registers no margin for this Disposition (Decision 2 item 2).

- Before arm: the catalog at `8ccc4a30f8` (2026-12-03), 106 skills in the arm file.
- After arm: the same catalog without the two skills, 104 skills in the arm file.
- Queries: the `close` and `paraphrase` rows of `evals/skill-description-routing/queries.json` at `8ccc4a30f8` (2026-12-03) for the two skills, 4 queries, each run 3 times (`#r1` to `#r3`), 12 rows per arm.
- Outcome: `correct` when the first `Skill` call names the aimed skill, `none` when the model calls no skill, `wrong` when it calls another skill. The after arm has no correct target, so each row is `none` or `wrong`.

## Result

| Cap | Model | Before | After | Wrong-route rate before, after | Delta | Result |
|---|---|---|---|---|---|---|
| default | claude-sonnet-5-5 | 12 correct | 7 none, 5 wrong | 0.000, 0.417 | +0.417 | FAIL |
| default | claude-opus-5-5 | 12 correct | 4 none, 8 wrong | 0.000, 0.667 | +0.667 | FAIL |
| 80000 | claude-sonnet-5-5 | 12 correct | 7 none, 5 wrong | 0.000, 0.417 | +0.417 | FAIL |
| 80000 | claude-opus-5-5 | 12 correct | 4 none, 8 wrong | 0.000, 0.667 | +0.667 | FAIL |

Wrong routes in the after arm, by first skill called:

| Cap | Model | `pr-babysit` | `autoplan` | `analyze` |
|---|---|---|---|---|
| default | claude-sonnet-5-5 | 2 | 2 | 1 |
| default | claude-opus-5-5 | 4 | 4 | 0 |
| 80000 | claude-sonnet-5-5 | 1 | 4 | 0 |
| 80000 | claude-opus-5-5 | 4 | 4 | 0 |

Under the harness rule, a route to `autoplan` counts as wrong, like a route to any skill other than the aimed one. Without the `autoplan` rows the result does not change: wrong-route rates are 0.250 (default) and 0.083 (80000) on Sonnet, and 0.333 at both caps on Opus, each above +0.03.

`pr-babysit` watches pull requests. Its multi-PR automation and merge procedure are GitHub-specific (`src/claude/skills/pr-babysit/SKILL.md`, 2026-12-04), and it has no pipeline validation or image update steps.

## Run facts

Every row was served by the requested model, and no row has an error. `listed` is 124 in the before arm and 122 in the after arm in every run. Wall seconds summed over the 24 rows: default cap 161 (Sonnet) and 182 (Opus); 80000 cap 166 (Sonnet) and 183 (Opus).

| Run | Input | Cache read | Cache creation | Output |
|---|---|---|---|---|
| Default cap, Sonnet | 126 | 345043 | 317628 | 7792 |
| Default cap, Opus | 128 | 302440 | 323166 | 9134 |
| 80000 cap, Sonnet | 128 | 345049 | 317174 | 7809 |
| 80000 cap, Opus | 128 | 304384 | 321424 | 8547 |

## Limits

- 4 queries is a small set, and the 3 runs of a query are not independent samples, so the effective sample is 4 queries. The result does not depend on it: the rule needs a wrong-route delta at or below +0.03, and the smallest observed delta is +0.417.
- Description visibility is not split per run (REQ-5). At the default cap, which skills keep a description is not recorded.
- No Copilot CLI arm: `route_cli.py` drives only the Claude Code CLI.

## Files

| File | Content |
|---|---|
| `ado-skill-retire-routing-2026-12-04/default-*.jsonl` | Default cap runs |
| `ado-skill-retire-routing-2026-12-04/lifted-*.jsonl` | 80000 cap runs |

The query and arm files are not committed. Rebuild them from tracked sources:

- Queries: the 4 rows of `evals/skill-description-routing/queries.json` at `8ccc4a30f8` named in Method, each three times with `#r1`, `#r2` and `#r3` appended to its `id`.
- Before arm: the `SKILL.md` frontmatter of each skill under `.claude/skills` at `8ccc4a30f8`.
- After arm: the before arm without `windows-image-updater` and `pipeline-validator`.
