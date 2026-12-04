# World-model-diagnostic fold routing eval, 2026-12-04

PR #8012 folds `world-model-diagnostic` into `work-operating-model`. ADR-131 Decision 2 item 2 requires queries aimed at the removed skill to reach the surviving owner no worse than baseline.

## Method

- Harness: `evals/skill-description-routing/route_cli.py`, one `claude --print` run per query and arm, `Skill` the only tool.
- Before arm: every skill frontmatter at `origin/main` `d536ad6c4` (105 skills, includes `world-model-diagnostic`). After arm: PR head tree (104 skills, `work-operating-model` description names the diagnostic).
- Queries: the 3 `work-operating-model:diagnostic-*` rows (the three removed `world-model-diagnostic:*` queries, retargeted), the 3 original `work-operating-model` rows, and the 6 `autoplan` and `analyze` rows as neighbor controls. 12 queries, 2 arms, 4 runs (2 models x 2 caps), 96 rows.
- Models: `claude-sonnet-5-5`, `claude-opus-5-5`. Every row's `served` equals the requested model. Error rows: 0.
- Caps: host default, and `--char-budget 80000`.
- The `outcome` column in the rows is relative to `work-operating-model`. In the before arm, a pick of `world-model-diagnostic` is the correct baseline route and scores `wrong` there. This report scores by `picked`.

## Result

| Run | Before arm: diagnostic queries to `world-model-diagnostic` | After arm: diagnostic queries to `work-operating-model` | Own `work-operating-model` queries, after | Controls correct, before and after |
|---|---|---|---|---|
| sonnet, default cap | 3 of 3 | 3 of 3 | 3 of 3 | 5 of 6 and 5 of 6 |
| sonnet, 80000 | 3 of 3 | 3 of 3 | 3 of 3 | 5 of 6 and 5 of 6 |
| opus, default cap | 3 of 3 | 3 of 3 | 3 of 3 | 5 of 6 and 5 of 6 |
| opus, 80000 | 3 of 3 | 3 of 3 | 3 of 3 | 5 of 6 and 5 of 6 |

The one missed control in each run is `autoplan:verbatim`, which picked no skill in both arms.

Pass condition: after rate is no worse than baseline minus the margin. Baseline 3 of 3, after 3 of 3, at both caps and both models. The registered margin is not set (ADR-131 Decision 2 item 2), and the result needs none.

An earlier run with the description unchanged scored 1 of 3, 0 of 3, 1 of 3, 1 of 3 on the after arm. Picks went to `autoplan`, `analyze`, and `ai-agents-diagnostics-toolkit`. The description now names the diagnostic and its AI readiness use, 185 characters, under the 200 cap. `scripts/skill_description_budget.json` is unchanged.

## Cost

Run seconds (sum of rows): sonnet default 72, sonnet 80000 70, opus default 93, opus 80000 101. Per-row token counts are in each row's `usage`.

## Limits

- Not run: Copilot CLI arm (ADR-131 REQ-7). The harness drives Claude Code only.
- The skills-shown-with-description versus name-only split is not computed. Every row reports `listed` of 122 or 123 entries.
- 3 queries per skill is a small sample.
