# pr family fold routing eval, tuning rounds, 2026-12-10

Owner decision D4 of 2026-12-10 ("C: More tuning rounds") reopened the `pr` fold after the first report (`evals/reports/pr-family-fold-routing-2026-12-10.md`) failed. It allows at most 3 more rounds. The 1-in-12 margin stays, with no override and no hidden skills. Each round has its own registration, committed before any scored run, under `evals/reports/pr-family-fold-routing-2026-12-10/tuning-<n>/`.

Before arm for every round: the 87 skills of `.claude/skills` at `origin/main` `20bc3a8eb6` (2026-12-10), the catalog after the description trim of PR #8105. After arm: the fold branch after the merge of that commit, 82 skills. Models `claude-sonnet-5-5` and `claude-opus-5-5`, host default cap and `--char-budget 80000`, 2 workers, error rows 0. Pass rule per pool: after correct rows at least before correct rows minus floor(N/12).

## Round summary

| Round | Shape | Main pool (floor) | Held-out pool (floor) | Result |
|---|---|---|---|---|
| 1 | shape 1, all six folded, new 197 character text | 85 of 96 (84) PASS | 59 of 72 (61) FAIL | FAIL by 2 rows |

## Round 1

Registration: `tuning-1/preregistration.md`. Text, 197 characters (`tuning-1/description.txt`):

> PR work: address review comments (/pr-review 1234), check a reviewer or bot claim, babysit or triage open PRs to merge, take over a PR or agent branch, modernize old PR, maintainer PR/issue verdict

The held-out pool is 18 fold queries and 3 controls from a new sonnet subagent that saw only the post trim descriptions of the six predecessors and nine neighbors. It wrote them after the text froze.

| Pool | Before | After | Floor | Result |
|---|---:|---:|---:|---|
| Main, 24 queries, 96 rows | 92 | 85 | 84 | PASS |
| Held-out, 18 queries, 72 rows | 67 | 59 | 61 | FAIL |

Held-out by member, pooled over 12 rows, before then after: `maintainer-review` 7 then 7, `reviewer-findings` 12 then 7, `takeover` 12 then 10, `modernize` 12 then 11, `pr-babysit` 12 then 12, `pr-comment-responder` 12 then 12.

Held-out misses after:

| Query | Misses | Picked |
|---|---:|---|
| `h1:reviewer-findings-3` (lint feedback says a helper is dead code, prove it) | 4 | `destructive-change-safety` |
| `h1:maintainer-review-2` (two PRs fix one bug, which wins) | 4 | no call (before arm: no call in 3 of 4) |
| `h1:takeover-1` (finish Dana's branch, keep her as author) | 2 | `git-advanced-workflows` |
| `h1:maintainer-review-3`, `h1:modernize-2`, `h1:reviewer-findings-1` | 1 each | no call, `git-advanced-workflows`, no call |

The before arm missed 5 of 72 held-out rows: `h1:maintainer-review-2` 3 and `h1:maintainer-review-3` 2, all no call. The floor is 61 for that reason.

Main pool misses after: `pr:babysit-paraphrase` 4 (no call), `pr:babysit-autofix-verbatim` 4 (no call 3, `pr-autofix` 1), `pr:findings-verbatim` 2, `pr:findings-close` 1. Main by member, before then after: `pr-babysit` 24 then 16 of 24 (two surfaces), `reviewer-findings` 12 then 9, the other four at or above before.

Controls, not gating: main 46 of 48 before and 45 of 48 after (`github:verdict-only` went to `pr` in 1 run, the `review:paraphrase` pick of `code-review` is the plugin skill); held-out 12 of 12 in both arms.

Dev work before the freeze, unscored, default cap, 72 fold queries (24 main, 18 first held-out, 30 from a separate subagent), both models: before arm 135 of 144 (floor 123). Seven texts scored 122 (this text), 121, 120, 118, 115, 112, and 110. Trade-offs were zero-sum across members: front-loading the claim check lifted `reviewer-findings` from 13 to 17 of 22 and cost `maintainer-review`, `pr-babysit`, and `takeover` 3 to 5 rows each.
