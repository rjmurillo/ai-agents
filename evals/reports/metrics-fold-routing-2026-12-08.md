# Metrics fold routing eval, 2026-12-08

The `metrics` skill folds into `observability` (ADR-131, Amendment 2026-12-08, CutList row `metrics`, PR #8076). ADR-131 Decision 2 item 2 requires queries aimed at the removed skill to reach the surviving owner no worse than baseline minus the registered margin.

Result: pass, on the limit. The pooled held-out set scores 16 of 24 before and 14 of 24 after.

## Pass rule

The margin is 1 query run in 12, pooled across models and caps (Amendment 2026-12-05, registered for this row by Amendment 2026-12-08 D3). This report reads it as a rate: 2 runs in 24.

Written before any score was read:

- Tuned set: over the 3 retargeted `metrics` queries, 2 models and 2 caps (12 runs), after-arm picks of `observability` are at least before-arm picks of `metrics` minus 1.
- Held-out set: the same rule on 3 queries written after the description froze.

Written after scores were on screen:

- The description changed after the first run (see "Description change"). So a second held-out set of 3 queries was written after the final description froze.
- The gate is the 6 held-out queries pooled (24 runs per arm), at the 2-in-24 rate. Neither the brief nor ADR-131 splits the pool by query set.

Watched, not gating: the 3 own `observability` queries, the `what to log` probe, and controls `quality-grades` (named in the old `metrics` description) and `ai-agents-diagnostics-toolkit` (it pointed at `metrics`).

## Method

- Harness: `evals/skill-description-routing/route_cli.py`, one `claude --print` run per query and arm, `Skill` the only tool.
- Before arm: every skill frontmatter under `.claude/skills` at `105e47688` (2026-12-08), 104 skills, includes `metrics`. Built with `extract_arms.py`.
- After arm: the before arm without `metrics`, and with the shipped `observability` frontmatter (103 skills).
- Description before (199 chars): "Use when you say `query agent logs`, `find slow tool calls`, `show agent errors`, or `what to log`. Query and analyze agent JSONL event logs for debugging, performance analysis, and decision tracing."
- Description shipped (194 chars): "Query agent JSONL event logs and collect agent usage metrics from git history. Use for `query agent logs`, `find slow tool calls`, `show agent errors`, `what to log`, or `collect agent metrics`."
- The after frontmatter also sets `user-facing: true` (it was `false`), because users now ask for metrics through this skill. The routing role stays `conditional-adjunct`.
- Models: `claude-sonnet-5-5`, `claude-opus-5-5`. Caps: host default, and `--char-budget 80000`. Every row's `served` equals the requested model. Error rows: 0. `listed` is constant in each arm: 122 before, 121 after, in every run.
- The `outcome` column is relative to the query's `skill` field. In the before arm a pick of `metrics` is the correct baseline route and scores `wrong` there. This report scores by `first`.

## Description change

The first run used a 179-char description that dropped the `what to log` trigger: "Query agent JSONL event logs and collect agent usage metrics from git history. Use for `query agent logs`, `find slow tool calls`, `show agent errors`, or `collect agent metrics`." A review found that no query in the set tested `what to log`. A probe of 2 queries (`what to log`, and a paraphrase about which events new code must emit) scored 8 of 8 before and 0 of 8 after. The description took the trigger back (194 chars), and every set ran again. The first-run rows are in `first-run/`, with the probe in `first-run/probe/`.

No query in the tuned or held-out sets drove the change. The description did not change after the second run.

## Result at the shipped description

| Set | Queries | Before | After | Difference |
|---|---|---|---|---|
| Tuned (`queries.json`) | 3 | 12 of 12 to `metrics` | 12 of 12 to `observability` | 0 |
| Held-out 1 (`held-out/`) | 3 | 8 of 12 | 6 of 12 | -2 |
| Held-out 2 (`held-out-2/`) | 3 | 8 of 12 | 8 of 12 | 0 |
| Held-out pooled (gate) | 6 | 16 of 24 | 14 of 24 | -2, on the limit |
| All metrics queries pooled | 9 | 28 of 36 | 26 of 36 | -2 |
| Own `observability` queries | 3 | 12 of 12 | 12 of 12 | 0 |
| `what to log` probe (`probe/`) | 2 | 8 of 8 | 8 of 8 | 0 |
| Controls | 6 | 24 of 24 | 24 of 24 | 0 |

Held-out 1 alone is 2 runs below baseline, past 1 in 12 on that set.

Per query, held-out:

- `metrics-heldout-2` (security review share of infrastructure changes): on sonnet, `metrics` in 3 of 4 before runs across both runs, no skill in all 4 after runs. On opus it reaches `observability` in every after run. This query drives the held-out-1 loss.
- `metrics-heldout-3` (backlog provenance by `source:*` label): `github` in every run, both arms. The old `metrics` description did not name backlog provenance either.
- `metrics-heldout2-3` (defect lineage recheck): no arm picks the target skill. Picks are `autoplan`, no skill, and `ai-agents-failure-archaeology` before, and `ai-agents-failure-archaeology` in every after run.

Run-to-run noise: on identical before-arm frontmatter, held-out 1 scored 7 of 12 in the first run and 8 of 12 in the second. The change is `metrics-heldout-2` on sonnet at the default cap.

## First run, 179-char description

| Set | Before | After |
|---|---|---|
| Tuned | 12 of 12 | 12 of 12 |
| Held-out 1 | 7 of 12 | 6 of 12 |
| `what to log` probe | 8 of 8 | 0 of 8 |

## Cost

Second run. Run seconds (sum of rows), input tokens including cache reads and writes, output tokens:

| Set | Run | Seconds | Input tokens | Output tokens |
|---|---|---|---|---|
| Tuned | sonnet default | 64 | 630,870 | 2,833 |
| Tuned | sonnet 80000 | 62 | 630,624 | 2,523 |
| Tuned | opus default | 56 | 635,514 | 3,153 |
| Tuned | opus 80000 | 59 | 635,414 | 3,266 |
| Held-out 1 | sonnet default | 29 | 158,640 | 2,158 |
| Held-out 1 | sonnet 80000 | 20 | 158,204 | 1,389 |
| Held-out 1 | opus default | 19 | 159,588 | 1,321 |
| Held-out 1 | opus 80000 | 19 | 159,499 | 1,290 |
| Held-out 2 | sonnet default | 25 | 171,751 | 1,744 |
| Held-out 2 | sonnet 80000 | 19 | 158,484 | 1,329 |
| Held-out 2 | opus default | 20 | 159,567 | 1,314 |
| Held-out 2 | opus 80000 | 19 | 159,504 | 1,241 |
| Probe | sonnet default | 10 | 105,110 | 451 |
| Probe | sonnet 80000 | 12 | 105,050 | 478 |
| Probe | opus default | 11 | 105,701 | 623 |
| Probe | opus 80000 | 10 | 105,710 | 563 |

Wall seconds per invocation, from `route_cli.py`, in the order tuned, held-out 1, held-out 2, probe (sonnet default, sonnet 80000, opus default, opus 80000 in each): 32, 32, 29, 30; 16, 12, 10, 10; 13, 10, 11, 10; 5, 6, 5, 5. The first run cost about the same per set.

## Limits

- Not run: Copilot CLI arm (ADR-131 REQ-7). `route_cli.py` starts `claude --print`. A search of `evals/` and `scripts/eval/` on 2026-12-08 found `scripts/eval/_copilot_cli.py` and `scripts/eval/_providers.py`, which are prompt transports for the eval harness, and `scripts/eval/_routing_live.py`, which runs the routing benchmark scenarios. None compares before and after frontmatter catalogs on Copilot CLI.
- The skills-shown-with-description versus name-only split (REQ-5) is not computed. `route_cli.py` records only `listed`, the entry count, not which skills show a description.
- 6 held-out queries are a small sample. The pooled result sits on the limit, and one query moved between runs on identical frontmatter.
- The arms hold the `.claude/skills` catalog (104 and 103 skills, 17 of them repo-local), not the `src/copilot-cli/skills` catalog (86 and 85).
