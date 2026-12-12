# github-url-intercept fold routing eval, 2026-12-08

The fold PR moves `github-url-intercept` into `github`. ADR-131 Decision 2 item 2 requires queries aimed at the removed skill to reach the surviving owner no worse than baseline minus the registered margin. Amendment 2026-12-08 D3 registers the margin for this row: 1 query run in 12, pooled across models and caps.

## Method

- Harness: `evals/skill-description-routing/route_cli.py`, one `claude --print` run per query and arm, `Skill` the only tool, 2 workers.
- Before arm: every `.claude/skills` frontmatter at `105e47688` (2026-12-08), 104 skills, includes `github-url-intercept`. After arm: the working tree at fold commit `72677928e` (no skill file changed between that commit and the arm build), 103 skills. The `github` description in the after arm names the URL trigger: "BLOCKING for any github.com or gist URL or \"analyze this PR\": read via API, never fetch HTML." Both arms are in `arms.json` in the report folder.
- Queries (`queries.json`): the 3 `github:url-*` rows (the three removed `github-url-intercept:*` queries, retargeted), the 4 original `github` rows, and 5 neighbor controls (`analyze` verbatim and close, `pr-comment-responder` verbatim and close, `review:close`). 12 queries, 2 arms, 4 runs (2 models x 2 caps), 96 rows.
- Held-out queries (`held-out/queries.json`): 3 URL queries (an issue comment fragment, an Actions job URL, a compare URL), written after fold commit `72677928e` and before any scored run, by the same author as the description. 3 queries, 2 arms, 4 runs, 24 rows.
- Models: `claude-sonnet-5-5`, `claude-opus-5-5`. Every row's `served` equals the requested model. Error rows: 0 of 120.
- Caps: host default, and `--char-budget 80000`.
- Scoring is by the first `picked` skill. For a URL query the correct pick is `github-url-intercept` in the before arm and `github` in the after arm. The rows' `outcome` column is relative to `github`, so a correct before-arm URL pick scores `wrong` there.

## Result

| Run | Before arm: URL queries to `github-url-intercept` | After arm: URL queries to `github` | Own `github` queries, before and after | Controls correct, before and after |
|---|---|---|---|---|
| sonnet, default cap | 3 of 3 | 3 of 3 | 4 of 4 and 4 of 4 | 5 of 5 and 5 of 5 |
| sonnet, 80000 | 3 of 3 | 3 of 3 | 3 of 4 and 4 of 4 | 5 of 5 and 5 of 5 |
| opus, default cap | 3 of 3 | 3 of 3 | 4 of 4 and 4 of 4 | 5 of 5 and 5 of 5 |
| opus, 80000 | 3 of 3 | 3 of 3 | 4 of 4 and 4 of 4 | 5 of 5 and 5 of 5 |

The one own-query miss is in the before arm: `github:verbatim` ("create a PR") picked `push-pr` (sonnet at 80000).

Pooled URL queries: 12 of 12 after, against a baseline of 12 of 12. Pass condition: after no worse than baseline minus 1 run in 12, so at least 11 of 12. Result: PASS, 0 runs below baseline.

## Held-out queries

The description changed only in fold commit `72677928e`, before any scored run; no description edit followed a scored run. The same author wrote the description and the held-out queries. The 3 held-out queries test it on URL shapes the first set does not hold. Baseline: 3 of 3 to `github-url-intercept` in all 4 runs. After arm: 3 of 3 to `github` in all 4 runs. Pooled: 12 of 12 against 12 of 12. PASS.

## Cost

Run seconds (sum of rows): sonnet default 86, sonnet 80000 91, opus default 90, opus 80000 99; held-out 16 to 17 per run.

| File | Input | Cache read | Cache creation | Output |
|---|---|---|---|---|
| `default-claude-sonnet-5-5.jsonl` | 138 | 362,440 | 294,867 | 5,647 |
| `lifted-claude-sonnet-5-5.jsonl` | 142 | 388,737 | 297,701 | 6,124 |
| `default-claude-opus-5-5.jsonl` | 134 | 351,080 | 297,333 | 6,229 |
| `lifted-claude-opus-5-5.jsonl` | 134 | 351,291 | 298,121 | 6,806 |
| `held-out/default-claude-sonnet-5-5.jsonl` | 36 | 84,119 | 74,079 | 892 |
| `held-out/lifted-claude-sonnet-5-5.jsonl` | 36 | 84,113 | 74,142 | 921 |
| `held-out/default-claude-opus-5-5.jsonl` | 36 | 84,549 | 74,867 | 1,031 |
| `held-out/lifted-claude-opus-5-5.jsonl` | 36 | 84,554 | 74,840 | 1,075 |

## Limits

- Not run: Copilot CLI arm (ADR-131 REQ-7). `route_cli.py` starts `claude --print`. A search found no Copilot CLI routing harness: `git grep -lE "copilot (-p|--prompt)|\"copilot\"," -- 'evals/**/*.py' 'scripts/eval/**/*.py'` returned no file on 2026-12-08.
- The skills-shown-with-description versus name-only split (REQ-5) is not computed. `route_cli.py` records only `listed`, the entry count (122 before, 121 after in every row), not which skills show a description. The 104 and 103 skill counts in the arms and the `listed` counts are not reconciled.
- Scoring ran in an inline script, not `score.py`: `score.py` scores against the query's `skill` field, and a before-arm URL query has a different correct target (`github-url-intercept`) than its after-arm row (`github`).
- 3 first-set and 3 held-out queries per skill is a small sample. Both arms scored 12 of 12, so the eval can show only a drop below 11 of 12, not a gain.
- `github:url-verbatim` ("analyze this PR") is a phrase the after-arm `github` description quotes, so that query favors the after arm.
- `extract_arms.py` reads skill names from the after tree only, so it cannot build a before arm that holds a removed skill. The before arm here comes from `git show` at `105e47688`: `.claude/skills/<name>` is a symlink, so the build read the link target and then showed `src/claude/skills/<name>/SKILL.md` (or the repo-local path) at that ref. The after arm reads the working tree.
