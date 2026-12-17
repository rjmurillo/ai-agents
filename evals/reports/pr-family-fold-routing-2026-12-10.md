# pr family fold routing eval, 2026-12-10

Result: FAIL. The main pool passes at the registered margin in both description rounds. The held-out pool fails it in both rounds. The fold does not meet ADR-131 Decision 2 item 2, so the `pr` row stays "approved in direction, not admitted".

The registration is `evals/reports/pr-family-fold-routing-2026-12-10/preregistration.md`. It was committed before any scored run.

## Verdict

| Pool | Before correct | After, round 1 | After, round 2 | Floor (margin) | Round 1 | Round 2 |
|---|---:|---:|---:|---:|---|---|
| Main, 24 queries, 96 rows | 92 | 86 | 86 | 84 (8) | PASS | PASS |
| Held-out, 18 queries, 72 rows | 72 | 61 | 55 | 66 (6) | FAIL | FAIL |

The margin is 1 query run in 12, pooled across 2 models and 2 caps (ADR-131 Amendment 2026-12-08 D3): floor(N/12). Both rounds are the 2 rounds the registration allows, so no tuning round is left. The held-out result decides.

## Descriptions

Both fit the 200-character cap in `scripts/skill_description_budget.json`. Round 1 was written from the failures of an earlier, unadmitted attempt on branch `refactor/fold-pr-lifecycle-skills`. Round 2 was written from the round 1 main-pool misses only.

| Round | Text | Characters |
|---|---|---:|
| 1 | Work a pull request: answer review comments (/pr-review 1234), check a reviewer's claim, watch CI until merge, pr-autofix, take over someone's PR, modernize an old PR, maintainer merge/close verdict. | 199 |
| 2 | Work one PR: address review comments (/pr-review 1234), verify a bot or reviewer finding, babysit or keep an eye on it to merge, pr-autofix, take over a PR, modernize an old PR, maintainer verdict. | 197 |

The branch head carries the round 2 text, the last registered round. Round 1 scored higher on the held-out pool, and it is not selected for that reason. The round 2 text and its arms were fixed before the round 1 held-out rows ran. The round 1 entry is in `round1-pr-entry.json`.

## Main pool by model and cap

| Cap | Model | Before | Round 1 | Round 2 |
|---|---|---:|---:|---:|
| default | claude-sonnet-5-5 | 23 of 24 | 21 of 24 | 20 of 24 |
| default | claude-opus-5-5 | 24 of 24 | 22 of 24 | 22 of 24 |
| lifted (80000) | claude-sonnet-5-5 | 22 of 24 | 20 of 24 | 22 of 24 |
| lifted (80000) | claude-opus-5-5 | 23 of 24 | 23 of 24 | 22 of 24 |
| **Pooled** | | **92 of 96** | **86 of 96** | **86 of 96** |

Main pool misses after, by query, in runs of 4:

| Query | Round 1 | Round 2 |
|---|---|---|
| `pr:babysit-paraphrase` | 3, no `Skill` call | 0 |
| `pr:babysit-autofix-paraphrase` | 2 (`loop`, `github`) | 2 (`autoplan`, `loop`) |
| `pr:babysit-autofix-close` | 0 | 1 (`github`) |
| `pr:findings-verbatim` | 2, no call | 1, no call |
| `pr:findings-close` | 3 (`security-review` 2, no call 1) | 0 |
| `pr:findings-paraphrase` | 0 | 2 (no call, `evidence-provenance`) |
| `pr:takeover-paraphrase` | 0 | 2 (`autoplan`) |
| `pr:maintainer-paraphrase` | 0 | 1, no call |
| `pr:modernize-paraphrase` | 0 | 1, no call |

Before-arm misses: `pr:respond-pr-review-verbatim` 3 (no call), `pr:babysit-autofix-close` 1 (`github`).

## Held-out pool by model and cap

| Cap | Model | Before | Round 1 | Round 2 |
|---|---|---:|---:|---:|
| default | claude-sonnet-5-5 | 18 of 18 | 16 of 18 | 12 of 18 |
| default | claude-opus-5-5 | 18 of 18 | 14 of 18 | 14 of 18 |
| lifted (80000) | claude-sonnet-5-5 | 18 of 18 | 15 of 18 | 14 of 18 |
| lifted (80000) | claude-opus-5-5 | 18 of 18 | 16 of 18 | 15 of 18 |
| **Pooled** | | **72 of 72** | **61 of 72** | **55 of 72** |

The before arm is at the ceiling, so the floor is 66 and the after arm may miss at most 6 rows. Per predecessor, pooled over 12 rows:

| Predecessor | Before | Round 1 | Round 2 |
|---|---:|---:|---:|
| `pr-comment-responder` | 12 | 12 | 12 |
| `modernize` | 12 | 12 | 12 |
| `takeover` | 12 | 9 | 9 |
| `reviewer-findings` | 12 | 9 | 7 |
| `maintainer-review` | 12 | 11 | 7 |
| `pr-babysit` | 12 | 8 | 8 |

Held-out misses after, by query:

| Query | Round 1 | Round 2 |
|---|---|---|
| `held:pr-babysit-2` (15 dependabot and renovate PRs, sort and merge the safe ones) | 4 (`github`) | 4 (`github`) |
| `held:takeover-2` (abandoned agent-thread branch, keep credit) | 3 (`autoplan`, `git-advanced-workflows` 2) | 3 (same) |
| `held:reviewer-findings-3` (is the O(n^2) claim correct) | 2, no call | 3 (no call 2, `analyze`) |
| `held:reviewer-findings-2` | 1, no call | 0 |
| `held:reviewer-findings-1` | 0 | 2 (`analyze`) |
| `held:maintainer-review-2` (close or supersede an old issue) | 1 (`github`) | 4 (`github`) |
| `held:maintainer-review-3` | 0 | 1, no call |

Without the six `pr-babysit` rows, the five other predecessors are 53 of 60 (round 1) and 47 of 60 (round 2) against 60 of 60 before, a floor of 55. Dropping `pr-babysit` from the fold does not pass on this evidence. It is an owner option that needs its own eval.

The held-out failure is not one model. Round 1: sonnet 31 of 36, opus 30 of 36. Round 2: sonnet 26 of 36, opus 29 of 36.

## Controls, not gating

| Pool | Before | Round 1 | Round 2 |
|---|---:|---:|---:|
| Main, 12 queries, 48 rows | 46 of 48 | 43 of 48 | 46 of 48 |
| Held-out, 3 queries, 12 rows | 12 of 12 | 12 of 12 | 12 of 12 |

- `review:paraphrase` picked `code-review` in 2 runs in every arm. It is a plugin skill outside this repository.
- Round 1 sent `github:verdict-only` ("Don't touch any review threads or push anything. Just tell me whether PR 4521 can merge") to `pr` in 3 runs. Round 2 sent it to `github` in all 4.

## Method

- Harness: `evals/skill-description-routing/route_cli.py`, one `claude --print` run per query and arm, `Skill` the only tool, 2 workers, `CLAUDE_CONFIG_DIR=$HOME/.claude-hub` (the owner hub). Every row names the requested model in `served`. Error rows: 0 in all 24 files.
- Models: `claude-sonnet-5-5` and `claude-opus-5-5`. Caps: the host default and `--char-budget 80000`.
- Before arm: 87 skills under `src/claude/skills` and `.claude/skills` at `origin/main` `bfa03762d`, with the six predecessors and no `pr`. After arm: 82 skills in the fold branch.
- The two arms differ in the six removed entries, the `pr` entry, and one more: the `review` description went from 198 to 180 characters in the fold, because it named a predecessor. No other frontmatter differs (checked by comparing the two arms skill by skill).
- Queries: `queries.json` (24 fold queries and 12 controls) and `held-out/queries.json` (18 fold queries and 3 controls). A separate sonnet subagent wrote the held-out set. It saw only the pre-fold descriptions of the six predecessors and three neighbors, and it wrote before any scored run.
- Scoring: the first `Skill` call of each run, against the query's target for the arm. The target is the predecessor in the before arm and `pr` in the after arm.
- Files: `main/` and `held-out/` hold one JSONL per arm round, model, and cap. `arms.json` holds the round 2 arms.

## Cost

Token columns sum the `usage` object of the rows. Seconds sum row seconds. Each set is 4 files, one per model and cap.

| Set | Rows per file | Seconds | Cache read | Cache creation | Output |
|---|---:|---:|---:|---:|---:|
| Main before | 36 | 578.7 | 1,894,662 | 1,616,020 | 25,500 |
| Main round 1 after | 36 | 512.2 | 1,816,685 | 1,567,091 | 31,766 |
| Main round 2 after | 36 | 536.5 | 1,863,054 | 1,568,686 | 33,274 |
| Held-out before | 21 | 301.1 | 1,133,437 | 945,556 | 14,690 |
| Held-out round 1 after | 21 | 311.4 | 1,064,367 | 916,792 | 20,152 |
| Held-out round 2 after | 21 | 319.6 | 1,076,353 | 916,375 | 22,299 |

## Limits

- Not run: the Copilot CLI arm. `route_cli.py` drives `claude --print` only, and the repository has no Copilot CLI routing harness. Recorded as debt.
- Not computed: the split between skills shown with a description and skills shown by name only. The harness records `listed` and no per-entry split. Recorded as debt.
- The main pool is not independent of tuning: round 2 was written from round 1 main-pool misses. The held-out pool is the independent signal, and the round 1 and round 2 texts were each scored on it once.
- The held-out pool is small. One query that misses in all 4 cells moves the pooled result by 4 rows. `held:pr-babysit-2` alone is 4 of the 11 misses in round 1 and 4 of the 17 in round 2.
- 200 characters cannot carry six procedures. An earlier attempt on branch `refactor/fold-pr-lifecycle-skills` (`bb14296b1`) used a 200-character description too and scored held-out 61 of 72 against 69 of 72.
- Each run is one sample at the hub's default sampling. The same query can pick a different skill on another day.
- The ADR-127 gated-change evidence is a separate artifact and passes: `evals/skill-rewrites/pr/`.
