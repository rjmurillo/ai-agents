# World-model-diagnostic fold routing eval, 2026-12-04

PR #8012 folds `world-model-diagnostic` into `work-operating-model`. ADR-131 Decision 2 item 2 requires queries aimed at the removed skill to reach the surviving owner no worse than baseline.

## Method

- Harness: `evals/skill-description-routing/route_cli.py`, one `claude --print` run per query and arm, `Skill` the only tool.
- Before arm: every skill frontmatter at `origin/main` `d536ad6c4` (105 skills, includes `world-model-diagnostic`). After arm: PR head tree at `3f0a80b68` (104 skills, `work-operating-model` description names the diagnostic).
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

Pass condition (ADR-131 Decision 2 item 2): the after rate is no worse than baseline minus the registered margin. The owner registered the margin on 2026-12-05 (decision D5), after this result was known, at 1 query run in 12 (about 10%), pooled across models and caps. On the 3 tuned queries the after rate equals the baseline (3 of 3) at both caps and both models. On the 3 held-out queries it is 11 of 12 against 12 of 12, one run below baseline, which is within the registered margin, on the limit (sonnet at 80000 scored 2 of 3). The Copilot CLI arm and the shown-versus-name-only split did not run and are recorded debt.

An earlier run with the description unchanged scored 1 of 3, 0 of 3, 1 of 3, 1 of 3 on the after arm. The rows are in `first-run/`, in the order sonnet default, sonnet 80000, opus default, opus 80000, from the same harness with the skill frontmatter description unchanged. Picks went to `autoplan` (opus), `analyze` (sonnet), and `ai-agents-diagnostics-toolkit`. The description was edited to name the diagnostic and its AI readiness use, 185 characters, under the 200 cap. `scripts/skill_description_budget.json` is unchanged.

## Held-out queries

The description was edited after the first run, then scored on the same 3 diagnostic queries. Those 3 can therefore favor the after arm. Three more queries (`held-out/queries.json`) were written after the description froze. Baseline: 3 of 3 to `world-model-diagnostic` in all 4 runs. After arm: 3 of 3, 3 of 3, 3 of 3, and 2 of 3 to `work-operating-model`. The one miss is `diagnostic-heldout-2` in the sonnet 80000 run, picked `analyze`. Held-out total 11 of 12 against a baseline of 12 of 12. The description was not tuned further. The owner registered the margin and admitted the row on 2026-12-05 (decision D5).

## Cost

Run seconds (sum of rows): sonnet default 72, sonnet 80000 70, opus default 93, opus 80000 101. Per-row token counts are in each row's `usage`.

## Limits

- Not run: Copilot CLI arm (ADR-131 REQ-7). `route_cli.py` starts `claude --print`, and the repository holds no Copilot CLI routing harness.
- The skills-shown-with-description versus name-only split (REQ-5) is not computed. `route_cli.py` records only `listed`, the entry count (122 or 123 in every row), not which skills show a description. The 105 and 104 skill counts in the arms and the `listed` counts are not reconciled.
- 3 queries per skill is a small sample.
