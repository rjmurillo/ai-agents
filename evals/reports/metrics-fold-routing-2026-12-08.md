# Metrics fold routing eval, 2026-12-08

The `metrics` skill folds into `observability` (ADR-131, Amendment 2026-12-08, CutList row `metrics`). ADR-131 Decision 2 item 2 requires queries aimed at the removed skill to reach the surviving owner no worse than baseline minus the registered margin.

## Pass rule

Written before any score was read. The margin is 1 query run in 12, pooled across models and caps (Amendment 2026-12-05, registered for this row by Amendment 2026-12-08 D3).

- Tuned set: over the 3 retargeted `metrics` queries, 2 models and 2 caps (12 runs), after-arm picks of `observability` are at least before-arm picks of `metrics` minus 1.
- Held-out set: the same rule on 3 queries written after the description froze.
- Watched, not gating: the 3 own `observability` queries, and controls `quality-grades` (named in the old `metrics` description) and `ai-agents-diagnostics-toolkit` (it pointed at `metrics`).

## Method

- Harness: `evals/skill-description-routing/route_cli.py`, one `claude --print` run per query and arm, `Skill` the only tool.
- Before arm: every skill frontmatter under `.claude/skills` at `105e47688` (2026-12-08), 104 skills, includes `metrics`. Built with `extract_arms.py`.
- After arm: the before arm without `metrics`, and with the new `observability` frontmatter (103 skills). The description changed once, before the first run, and did not change after it.
- Description before (199 chars): "Use when you say `query agent logs`, `find slow tool calls`, `show agent errors`, or `what to log`. Query and analyze agent JSONL event logs for debugging, performance analysis, and decision tracing."
- Description after (179 chars): "Query agent JSONL event logs and collect agent usage metrics from git history. Use for `query agent logs`, `find slow tool calls`, `show agent errors`, or `collect agent metrics`."
- The after frontmatter also sets `user-facing: true` (it was `false`), because users now ask for metrics through this skill. The routing role stays `conditional-adjunct`.
- Queries (`queries.json`): the 3 `metrics:*` rows retargeted to `observability:metrics-*`, the 3 `observability` rows, 3 `quality-grades` rows, 3 `ai-agents-diagnostics-toolkit` rows. 12 queries, 2 arms, 4 runs, 96 rows.
- Models: `claude-sonnet-5-5`, `claude-opus-5-5`. Every row's `served` equals the requested model. Error rows: 0.
- Caps: host default, and `--char-budget 80000`. `listed` is constant in each arm: 122 before, 121 after, in every run.
- The `outcome` column is relative to the query's `skill` field. In the before arm a pick of `metrics` is the correct baseline route and scores `wrong` there. This report scores by `first`.

## Result

| Run | Before: metrics queries to `metrics` | After: metrics queries to `observability` | Own `observability` queries, before and after | Controls correct, before and after |
|---|---|---|---|---|
| sonnet, default cap | 3 of 3 | 3 of 3 | 3 of 3 and 3 of 3 | 6 of 6 and 6 of 6 |
| sonnet, 80000 | 3 of 3 | 3 of 3 | 3 of 3 and 3 of 3 | 6 of 6 and 6 of 6 |
| opus, default cap | 3 of 3 | 3 of 3 | 3 of 3 and 3 of 3 | 6 of 6 and 6 of 6 |
| opus, 80000 | 3 of 3 | 3 of 3 | 3 of 3 and 3 of 3 | 6 of 6 and 6 of 6 |

Pooled: 12 of 12 before, 12 of 12 after. Pass.

## Held-out queries

`held-out/queries.json` holds 3 queries written after the description froze, aimed at what `metrics` did: agent coverage over a window, infrastructure review share, and backlog provenance by `source:*` label.

| Run | Before: to `metrics` | After: to `observability` |
|---|---|---|
| sonnet, default cap | 1 of 3 | 1 of 3 |
| sonnet, 80000 | 2 of 3 | 1 of 3 |
| opus, default cap | 2 of 3 | 2 of 3 |
| opus, 80000 | 2 of 3 | 2 of 3 |

Pooled: 7 of 12 before, 6 of 12 after. The after arm is 1 run below baseline, on the margin. Pass.

- `metrics-heldout-3` (backlog provenance) picked `github` in all 8 runs, in both arms. The old `metrics` description did not name backlog provenance either.
- `metrics-heldout-2` (infrastructure review share) picked no skill in 3 of 4 sonnet runs. The one difference between arms is sonnet at 80000: `metrics` before, no skill after.

## Cost

Run seconds (sum of rows), input tokens including cache reads and writes, output tokens:

| Run | Seconds | Input tokens | Output tokens |
|---|---|---|---|
| sonnet default | 65 | 630,636 | 2,641 |
| sonnet 80000 | 58 | 630,539 | 2,485 |
| opus default | 57 | 635,261 | 3,175 |
| opus 80000 | 59 | 635,484 | 3,446 |
| held-out, sonnet default | 28 | 158,156 | 1,947 |
| held-out, sonnet 80000 | 21 | 158,132 | 1,438 |
| held-out, opus default | 18 | 159,328 | 1,089 |
| held-out, opus 80000 | 17 | 159,321 | 1,090 |

Wall seconds per invocation, from `route_cli.py`: 35, 30, 29, 31 for the main runs, and 15, 12, 9, 9 for the held-out runs, in the same order.

## Limits

- Not run: Copilot CLI arm (ADR-131 REQ-7). `route_cli.py` starts `claude --print`. A search of `evals/` and `scripts/eval/` on 2026-12-08 found `scripts/eval/_routing_live.py`, which can start `copilot`, but it runs the routing benchmark scenarios, not a before and after frontmatter catalog. No harness runs this comparison on Copilot CLI.
- The skills-shown-with-description versus name-only split (REQ-5) is not computed. `route_cli.py` records only `listed`, the entry count, not which skills show a description.
- 3 tuned and 3 held-out queries are a small sample. The held-out result sits on the margin.
- The arms hold the `.claude/skills` catalog (104 and 103 skills, 17 of them repo-local), not the `src/copilot-cli/skills` catalog (86 and 85).
