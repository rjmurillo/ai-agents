# pr family fold routing eval, tuning rounds, 2026-12-10

Owner decision D4 of 2026-12-10 ("C: More tuning rounds") reopened the `pr` fold after the first report (`evals/reports/pr-family-fold-routing-2026-12-10.md`) failed. It allows at most 3 more rounds. The 1-in-12 margin stays, with no override and no hidden skills. Each round has its own registration, committed before any scored run, under `evals/reports/pr-family-fold-routing-2026-12-10/tuning-<n>/`.

Before arm for every round: the 87 skills of `.claude/skills` at `origin/main` `20bc3a8eb6` (2026-12-10), the catalog after the description trim of PR #8105. After arm: the fold branch after the merge of that commit, 82 skills. Models `claude-sonnet-5-5` and `claude-opus-5-5`, host default cap and `--char-budget 80000`, 2 workers, error rows 0. Pass rule per pool: after correct rows at least before correct rows minus floor(N/12).

## Round summary

| Round | Shape | Main pool (floor) | Held-out pool (floor) | Result |
|---|---|---|---|---|
| 1 | shape 1, all six folded, new 197 character text | 85 of 96 (84) PASS | 59 of 72 (61) FAIL | FAIL by 2 rows |
| 2 | shape 2, four folded, `reviewer-findings` and `pr-babysit` kept | 60 of 60 (51) PASS | 72 of 96 (83) FAIL | FAIL by 11 rows |
| 3 | shape 2, three folded, `reviewer-findings`, `pr-babysit`, `maintainer-review` kept | 47 of 48 (40) PASS | 88 of 96 (87) PASS | PASS, 1 row over the held-out floor |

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

## Round 2

Registration: `tuning-2/preregistration.md`. Shape 2: `pr-comment-responder`, `maintainer-review`, `takeover`, and `modernize` fold into `pr`. `reviewer-findings` and `pr-babysit` stay as skills, the two worst members of the failed run. Text, 199 characters (`tuning-2/description.txt`):

> PRs: address review comments (/pr-review 1234), take over or finish someone else's PR, fork, branch or agent thread keeping credit, modernize an old PR, maintainer verdict (merge, close or supersede)

The kept `pr-babysit` description points to `pr` instead of `pr-comment-responder`. The held-out pool is 36 fold queries (6 per predecessor) and 3 controls from a second new sonnet subagent, written after the text froze and not told which members stay. Gating rows are the 24 queries aimed at the four folded members. The main before rows are the round 1 before rows (same catalog, same queries).

| Pool | Before | After | Floor | Result |
|---|---:|---:|---:|---|
| Main, 15 gating queries, 60 rows | 56 | 60 | 51 | PASS |
| Held-out, 24 gating queries, 96 rows | 91 | 72 | 83 | FAIL |

Held-out by member, pooled over 24 rows, before then after: `maintainer-review` 21 then 12, `modernize` 22 then 20, `pr-comment-responder` 24 then 20, `takeover` 24 then 20. Kept members, non-gating: `reviewer-findings` and `pr-babysit` rows were 48 in total; the misses were `h2:reviewer-findings-3` 2, `h2:reviewer-findings-5` 2, `h2:pr-babysit-4` 2, `h2:pr-babysit-5` 1, and no kept query went to `pr`.

Held-out misses after, folded members: `h2:maintainer-review-6` 4 (`github`), `h2:maintainer-review-2` 4 (`github` 3, no call 1), `h2:maintainer-review-5` 4 (no call), `h2:takeover-3` 4 (`autoplan`), `h2:pr-comment-responder-6` 4 (`github` 3, no call 1), `h2:modernize-6` 2 (no call), `h2:modernize-3` 2. Controls, not gating: held-out 53 of 60 after against 54 of 60 before; main 78 of 84 after against 82 of 84 before (`pr:babysit-autofix-close` went to `pr` in 2 runs, `pr:babysit-paraphrase` no call in 2, `review:paraphrase` is the plugin skill `code-review`).

The failure is `maintainer-review`: 9 rows of the 19 lost. Requests to rule on, close, or supersede a PR or issue go to `github` or make no call, in the before arm too (3 rows), and the shortened `pr` clause "maintainer verdict" does not carry them.

## Round 3

Registration: `tuning-3/preregistration.md`. Shape 2: `pr-comment-responder`, `takeover`, and `modernize` fold into `pr`. `reviewer-findings`, `pr-babysit`, and `maintainer-review` stay as skills. Text, 186 characters (`tuning-3/description.txt`):

> PR work: address review comments (/pr-review 1234); take over another person's or agent's PR, fork or branch keeping credit; modernize an aging PR: still wanted? rebase, redo or close it

The kept `pr-babysit` description points to `pr` instead of `pr-comment-responder`. The held-out pool is 48 fold queries (8 per predecessor) and 3 controls from a third new sonnet subagent, written after the text froze and not told which members stay. Gating rows are the 24 queries aimed at the three folded members. The main before rows are the round 1 before rows.

| Pool | Before | After | Floor | Result |
|---|---:|---:|---:|---|
| Main, 12 gating queries, 48 rows | 44 | 47 | 40 | PASS |
| Held-out, 24 gating queries, 96 rows | 95 | 88 | 87 | PASS |

The held-out pool passes with 1 row to spare. By model and cap, after: sonnet 22 of 24 and opus 22 of 24 at both caps. Held-out by member, pooled over 32 rows, before then after: `modernize` 31 then 32, `pr-comment-responder` 32 then 28, `takeover` 32 then 28.

Held-out misses after, folded members: `h3:pr-comment-responder-7` 4 (`github`), `h3:takeover-3` 4 (`autoplan` 3, no call 1). Main misses after, gating: `pr:respond-pr-review-verbatim` 1 (no call).

Kept members and neighbors, not gating: held-out 95 of 108 after against 93 of 108 before. The kept-member misses were `h3:pr-babysit-6` 4 (`pr` 3, `github` 1), `h3:pr-babysit-7` 2, `h3:reviewer-findings-5` 2, `h3:reviewer-findings-7` 3, and `h3:maintainer-review-6` 2 (no call). One kept-member query set the largest leak: `pr` took `h3:pr-babysit-6` in 3 of 4 runs. Main controls 93 of 96 after against 94 of 96 before (`pr:babysit-autofix-close` went to `pr` in 1 run, `review:paraphrase` picked the plugin skill `code-review` in 2).

Dev work before the freeze, unscored: five texts of this shape scored 96, 92, 91, 96, and 99 of 108 on the dev pool (floor 95), and the text of this round scored 99. The dev pool held the round 2 held-out queries, which the text was tuned against.

Not run: the Copilot CLI arm and the shown-versus-name-only split (no harness), as in the first report.
