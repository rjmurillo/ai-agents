# planner fold routing eval, 2026-12-09

The fold PR moves `planner`, `requirements-interview`, and `execution-plans` into `plan`. `spec` stays a separate skill. ADR-131 Decision 2 item 2 requires queries aimed at a removed skill to reach the surviving owner no worse than baseline minus the registered margin. Amendment 2026-12-08 D3 registers the margin for this row: 1 query run in 12, pooled across models and caps.

Result: PASS in round 1, after one description tuning round. Round 0 failed.

## Method

- Harness: `evals/skill-description-routing/route_cli.py`, one `claude --print` run per query and arm, `Skill` the only tool, 2 workers (1 for held-out). Every run had `CLAUDE_CONFIG_DIR=$HOME/.claude-hub` set, so the harness used the hub login. No run asked for a credential.
- Before arm: every `.claude/skills` frontmatter at `670cdb8d2` (2026-12-08), 103 skills, including the three removed skills. After arm: the working tree after the fold, 100 skills. The only frontmatter that differs between the arms is `plan`. The round-1 after-arm `plan` frontmatter equals `src/claude/skills/plan/SKILL.md` at `21dff6d49`. Both arms predate the `metrics` fold (#8076), so both hold `metrics`.
- Queries (`round-<n>/queries.json`): the 9 queries of the three removed skills from `evals/skill-description-routing/queries.json`, retargeted at `plan`; the 3 original `plan` queries; and 5 neighbor controls (`spec` verbatim, close, and paraphrase; `build:verbatim`; `pre-mortem:verbatim`). 17 queries, 2 arms, 4 runs, 136 rows per round.
- Models: `claude-sonnet-5-5` and `claude-opus-5-5`. In every row, `served` equals the requested model. Error rows: 0 of 392 across all files.
- Caps: the host default and `--char-budget 80000`.
- Scoring is by the first `picked` skill. For a retargeted query, the correct pick in the before arm is the removed skill, and in the after arm it is `plan`. The rows' `outcome` column scores against `plan`, so a correct before-arm pick shows `wrong` there. Scoring ran in an inline script, not `score.py`, for that reason.
- Held-out queries (`round-<n>/held-out/queries.json`): 6 per round, 2 per removed skill. Each set was written after that round's description edit and before any run of that round. The author of the description also wrote the held-out queries.

## Round 0 (failed)

Description: "Plan specs into milestones and tasks; run or resume a plan file; interview me on requirements; track execution plan progress. Use for `plan how to build this`. Not scope (spec) or code (build)." (193 chars)

| Set | Before | After | Margin floor | Verdict |
|---|---|---|---|---|
| Retargeted queries, pooled | 33 of 36 | 27 of 36 | 30 of 36 | FAIL |
| Held-out, pooled | 24 of 24 | 17 of 24 | 22 of 24 | FAIL |

Every after-arm miss was an interview or execution-plan query. "interview me on this" picked no skill in all 4 runs, because the description no longer quoted the phrase. A spec audit query went to `spec`. "move its execution plan to abandoned" went to `ai-agents-docs-of-record`.

## Round 1 (passed)

The description changed once, to quote the interview trigger and name the audit and close cases: "Milestones from a spec; run or resume plan files; \"interview me on this\", grill requirements, audit spec ambiguity; update or close execution plans. Use for `plan how to build this`. Not scope (spec)." It is 200 chars, which is 19 more than the old `plan` description (181) and inside the 20-char growth rule.

| Run | Before: retargeted to the removed skill | After: retargeted to `plan` | Own `plan` queries, before and after | Controls correct, before and after |
|---|---|---|---|---|
| sonnet 5.5, default cap | 8 of 9 | 9 of 9 | 3 of 3 and 3 of 3 | 5 of 5 and 4 of 5 |
| sonnet 5.5, 80000 | 9 of 9 | 8 of 9 | 3 of 3 and 3 of 3 | 4 of 5 and 4 of 5 |
| opus 5.5, default cap | 8 of 9 | 8 of 9 | 3 of 3 and 3 of 3 | 5 of 5 and 4 of 5 |
| opus 5.5, 80000 | 8 of 9 | 8 of 9 | 3 of 3 and 3 of 3 | 5 of 5 and 5 of 5 |

Pooled retargeted queries: 33 of 36 after, against a baseline of 33 of 36. The pass condition is that the after arm is no worse than the baseline minus 1 run in 12, so at least 30 of 36. Result: PASS, 0 runs below baseline.

Held-out, round 1: 24 of 24 after, against 24 of 24 to the removed skills before. PASS.

The retargeted misses in both arms are `interview-paraphrase` ("Here is our 12-section draft design doc; find ambiguities and ask pointed questions anchored in the text."): 3 runs picked no skill in each arm.

### Controls

`pre-mortem:verbatim` is the truncated phrase "run a pre-mortem on". It picked no skill in 3 of 4 after-arm runs and in 1 of 4 before-arm runs. A repeat (`round-1/control-repeat/`, 3 repetitions per arm and run, 24 rows per arm) gave `pre-mortem` 6 of 12 after and 7 of 12 before. Across all 16 runs per arm: 7 of 16 after, 10 of 16 before. The other misses picked no skill. The `pre-mortem` description did not change. The query has no object, so both arms sit near a 50% base rate. The margin rule binds the retargeted queries, not the controls. This report records the control drop as observed and does not count it as a fold regression. The four `spec` and `build` controls scored 16 of 16 in both arms.

## Cost

Run seconds are the sum of rows. Token columns are summed from each row's `usage`.

| File | Rows | Seconds | Input | Cache read | Cache creation | Output |
|---|---|---|---|---|---|---|
| `round-0/default-claude-sonnet-5-5.jsonl` | 34 | 260 | 204 | 668,924 | 427,816 | 16,843 |
| `round-0/lifted-claude-sonnet-5-5.jsonl` | 34 | 299 | 196 | 653,878 | 416,878 | 21,574 |
| `round-0/default-claude-opus-5-5.jsonl` | 34 | 298 | 146 | 434,464 | 415,700 | 25,510 |
| `round-0/lifted-claude-opus-5-5.jsonl` | 34 | 262 | 150 | 449,405 | 427,374 | 22,299 |
| `round-0/held-out/*` (4 files) | 48 | 322 | 242 | 697,781 | 636,779 | 23,227 |
| `round-1/default-claude-sonnet-5-5.jsonl` | 34 | 287 | 202 | 694,427 | 416,205 | 21,486 |
| `round-1/lifted-claude-sonnet-5-5.jsonl` | 34 | 281 | 202 | 681,382 | 415,823 | 18,241 |
| `round-1/default-claude-opus-5-5.jsonl` | 34 | 274 | 144 | 435,461 | 414,982 | 22,826 |
| `round-1/lifted-claude-opus-5-5.jsonl` | 34 | 279 | 148 | 448,355 | 415,063 | 23,283 |
| `round-1/held-out/*` (4 files) | 48 | 338 | 244 | 785,974 | 587,431 | 25,476 |
| `round-1/control-repeat/*` (4 files) | 24 | 99 | 100 | 191,561 | 291,246 | 5,777 |

## Limits

- Not run: the Copilot CLI arm (ADR-131 REQ-7). `route_cli.py` starts `claude --print`, and this repository has no Copilot CLI routing harness. Recorded as debt in the ADR-131 row, as PR #8077 did.
- Not computed: the split between skills shown with a description and skills shown by name only (REQ-5). `route_cli.py` records only `listed`, the entry count.
- `extract_arms.py` reads skill names from the after tree only, so it cannot build a before arm that holds a removed skill. The before arm here comes from `git show` at `670cdb8d2`. `.claude/skills/<name>` is a symlink, so the build read the link target and then showed `src/claude/skills/<name>/SKILL.md` at that ref. The after arm reads the working tree. This is the workaround PR #8077 used.
- `score.py` scores against the query's `skill` field. A retargeted before-arm query has a different correct target than its after-arm row, so scoring ran inline.
- 3 queries per removed skill, plus 2 held-out per round, is a small sample. With baselines of 33 of 36 and 24 of 24, the eval can show a drop below the margin, not a gain. The 3-run margin equals one query that misses in all 4 runs; `interview-paraphrase` already misses 3 runs in each arm.
- `plan:interview-verbatim` ("interview me on this") is a phrase the round-1 description quotes, so that query favors the after arm.
- After the run, a later commit added `metadata.routing.intents` to the plan template for the trigger phrase resolution gate. The description that the arms read did not change, and the skill listing does not show `metadata`, so the arms stay valid.
- The round-1 held-out queries came from the author of the round-1 description, after the round-0 failures. Two of them share a round-0 failure shape: "move its execution plan to completed" (round 0 missed "to abandoned") and a spec ambiguity audit query (round 0 sent one to `spec`). The held-out pool is therefore not independent of the tuning.
- The retargeted pool is the tuning pool: the round-1 description was tuned on its round-0 misses.
