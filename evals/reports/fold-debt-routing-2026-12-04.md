# Fold-debt routing eval, 2026-12-04

Draft PR #8001 ran the first RoutingEval for the 12 folded skills listed in [ADR-131 Decision 4](../../.project-toolkit/architecture/ADR-131-skill-catalog-listing-budgets-and-dispositions.md#4-record-of-merged-folds-and-shorten-batches). To pass, each folded skill had to reach its surviving owner at no worse than before minus margin, at both caps. The first run passed at the default cap and failed at the 80000 cap. At 80000, `review` lost routes for `security-detection` and `taste-lints`, and `test` lost routes for `style-enforcement` and `validation-authority`. Draft PR #8001 closed on 2026-12-04.

This report measures the `review` and `test` descriptions changed to restore those routes.

## Change

| Skill | Before (main `e213c9cdfc`, 2026-12-04) | After |
|---|---|---|
| `review` | Pre-merge gate after /test: spec compliance, then risk axes. Use for merge-readiness, pre-push quality, taste lints, golden principles, security-file checks. Not PR comments (pr-comment-responder). | Merge gate after /test: spec, risk axes. For merge-readiness, pre-push quality, taste lints (too long/complex), golden principles, did I touch security paths. Not PR comments (pr-comment-responder). |
| `test` | Prove a change works in six gates, check style, or judge a failed validator. Use after build. Not implementation or first tests (use build) or a PR (use ship). | Prove a change works in six gates, check style (.editorconfig, CRLF), or obey a failing linter. After build. Not first tests (use build) or a PR (use ship). |

`scripts/skill_description_budget.json` is unchanged. The listing check passes in every tree.

## Method

Harness: `evals/skill-description-routing/route_cli.py`, stub bodies, `Skill` as the only tool, 2 workers. Margin: the harness G1 margin, -0.03. The margin was set before the runs; ADR-131 registers no margin for the fold debt (Decision 2 item 2).

Iteration: three description rounds ran before this one. Each round changed only `review` and `test` text, and each round's after arm was rerun in full. This report holds the final round only. Single-run Sonnet results moved between rounds by up to 3 of 33 with no text change in the moved skill, so the deciding 80000-cap fold runs use 3 runs per query.

### Fold-debt eval

Before arm: catalog at `fa2695d6d2` (2026-11-29, 121 skills), the first parent of #7913. After arm: the branch head (105 skills). Queries: the 33 queries at `fa2695d6d2` aimed at the 12 folded skills. Before target: the folded skill. After target: its surviving owner. A row is correct when the first `Skill` call names the target.

The before-arm rows are shared across rounds, because the before catalog does not change. The run files keep every row; the last row per arm and query id counts.

| Cap | Model | Runs per query | Before correct | After correct | Delta | Result |
|---|---|---|---|---|---|---|
| 80000 | claude-sonnet-5-5 | 3 | 93 of 99 | 93 of 99 | +0.000 | PASS |
| 80000 | claude-opus-5-5 | 3 | 93 of 99 | 93 of 99 | +0.000 | PASS |
| default | claude-sonnet-5-5 | 1 | 22 of 33 | 30 of 33 | +0.242 | PASS |
| default | claude-opus-5-5 | 1 | 24 of 33 | 31 of 33 | +0.212 | PASS |

At the 80000 cap, every folded skill reaches its owner on the same number of runs as before, on both models.

| Folded skill | Owner | Sonnet before, after | Opus before, after |
|---|---|---|---|
| `security-detection` | `review` | 9, 9 of 9 | 9, 9 of 9 |
| `taste-lints` | `review` | 9, 9 of 9 | 9, 9 of 9 |
| `golden-principles` | `review` | 6, 6 of 6 | 6, 6 of 6 |
| `pr-quality` | `review` | 6, 6 of 9 | 6, 6 of 9 |
| `style-enforcement` | `test` | 9, 9 of 9 | 9, 9 of 9 |
| `validation-authority` | `test` | 6, 6 of 6 | 6, 6 of 6 |
| `pr-review` | `pr-comment-responder` | 6, 6 of 9 | 6, 6 of 9 |
| `analysis-provenance` | `evidence-provenance` | 6, 6 of 6 | 6, 6 of 6 |
| 4 memory skills | `memory` | 36, 36 of 36 | 36, 36 of 36 |

At the default cap, no folded skill reaches its owner less often than before, on either model. Counts are correct runs out of scored runs, 1 run per query, from `fold-default-*.jsonl`. The Opus file holds rerun rows; as above, the last row per arm and query id counts:

| Folded skill | Owner | Sonnet before, after | Opus before, after |
|---|---|---|---|
| `security-detection` | `review` | 1, 3 of 3 | 2, 3 of 3 |
| `taste-lints` | `review` | 2, 2 of 3 | 3, 3 of 3 |
| `golden-principles` | `review` | 2, 2 of 2 | 2, 2 of 2 |
| `pr-quality` | `review` | 0, 2 of 3 | 0, 2 of 3 |
| `style-enforcement` | `test` | 2, 3 of 3 | 2, 3 of 3 |
| `validation-authority` | `test` | 1, 2 of 2 | 1, 2 of 2 |
| `pr-review` | `pr-comment-responder` | 0, 2 of 3 | 0, 2 of 3 |
| `analysis-provenance` | `evidence-provenance` | 2, 2 of 2 | 2, 2 of 2 |
| 4 memory skills | `memory` | 12, 12 of 12 | 12, 12 of 12 |

### Shorten gate

The description change must also pass this eval's own gates G1 to G4 (`evals/skill-description-routing/README.md`). Before arm: main at `e213c9cdfc`; the before-arm descriptions are identical at `49eef33d6e` (2026-12-04). After arm: the branch head. Queries: the 21 queries aimed at `review` and `test`, plus 26 aimed at 8 neighbor skills (`analyze`, `build`, `code-qualities-assessment`, `doc-accuracy`, `pr-comment-responder`, `security-review`, `security-scan`, `ship`), to catch routes the new text takes from them. Cap: 80000. Scored with `score.py`.

| Model | Runs per query | Pairs | Correct delta | Wrong delta | G1 | G2 | G3 | G4 |
|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 3 | 141 | +0.064 | -0.050 | pass | pass | pass | pass |
| claude-opus-5-5 | 1 | 47 | +0.043 | -0.021 | pass | pass | pass | pass |

## Run facts

Every scored row was served by the requested model. `listed` is constant per arm: fold 139 before and 123 after, shorten 123. Wall seconds per invocation: fold 80000 cap 275 (Sonnet) and 453 (Opus); fold default 102 and 92; shorten 451 (Sonnet) and 148 (Opus). An Opus provider failure errored 68 after-arm rows in an earlier round; those rows reran, and no error row is scored.

Token totals over the scored rows (input, cache read, cache creation, output):

| Run | Input | Cache read | Cache creation | Output |
|---|---|---|---|---|
| Fold, 80000 cap, Sonnet x3 | 1102 | 3638735 | 3110397 | 56431 |
| Fold, 80000 cap, Opus x3 | 1044 | 3359551 | 3124335 | 57716 |
| Fold, default cap, Sonnet | 364 | 1002538 | 866349 | 19735 |
| Fold, default cap, Opus | 356 | 966083 | 860380 | 20029 |
| Shorten, Sonnet x3 | 1612 | 5334056 | 3525295 | 115463 |
| Shorten, Opus | 442 | 1345306 | 1174898 | 40745 |

## Limits

- The query author saw only the `fa2695d6d2` descriptions. The description author saw the queries, so the after text can favor these queries.
- The default-cap rows ran once per query.
- Description visibility is not measured per run. At the 80000 cap, the 2026-11-26 run showed every description in both arms (`evals/skill-description-routing/README.md`, The listing cap); this run assumes the same. At the default cap, which skills keep a description is not recorded.
- In the Opus shorten run, the 26 queries aimed at unchanged neighbor skills score G1 false on their own (-0.038): one query, `security-review:paraphrase`, went from `security-review` to no skill. The per-model gate over all 47 queries passes, and no query moved to `review` or `test`.
- No Copilot CLI arm: `route_cli.py` drives only the Claude Code CLI.

## Files

| File | Content |
|---|---|
| `fold-debt-routing-2026-12-04/fold-lifted-x3-*.jsonl` | Fold eval, 80000 cap, 3 runs per query |
| `fold-debt-routing-2026-12-04/fold-default-*.jsonl` | Fold eval, default cap |
| `fold-debt-routing-2026-12-04/shorten-*.jsonl` | Shorten gate runs |
| `fold-debt-routing-2026-12-04/changed.json` | Shorten gate input for `score.py` |

The query files are not committed; rebuild them from tracked sources:

- Fold queries: the rows of `evals/skill-description-routing/queries.json` at `fa2695d6d2` whose `skill` is one of the 12 folded skills (33 rows).
- Shorten queries: the rows of `evals/skill-description-routing/queries.json` at `e213c9cdfc` whose `skill` is `review`, `test`, or one of the 8 neighbor skills above (47 rows).
- 3-run sets: each row three times, with `#r1`, `#r2` and `#r3` appended to its `id`.
