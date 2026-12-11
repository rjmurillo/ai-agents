# pr family fold routing eval, tuning round 2, preregistration, 2026-12-10

This file is committed before any scored run of tuning round 2. Owner decision D4 of 2026-12-10 ("C: More tuning rounds") allows at most 3 rounds after the first report. Round 1 (`tuning-1/`) failed the held-out pool by 2 rows. The 1-in-12 margin stays: no override, no hidden skills.

## Shape

Shape 2 of the D4 brief: fold a subset into `pr` and keep the worst-routing members as their own skills. ADR-131 Decision 5 approves the direction "merge into `pr`". A subset is a partial execution of it.

- Folded into `pr`: `pr-comment-responder`, `maintainer-review`, `takeover`, `modernize`.
- Kept as their own skills: `reviewer-findings` and `pr-babysit`.

The subset comes from the per-member failure rows of the failed run and of round 1, not from this round's queries:

| Member | Failed run, held-out of 12 (before 12) | Round 1, held-out of 12 | Dev pool of 22 or 28 (before) |
|---|---|---|---|
| `reviewer-findings` | 9 and 7 | 7 | 13 (19) |
| `pr-babysit` | 8 and 8 | 12 | 23 (26) |
| `takeover` | 9 and 9 | 10 | 19 (22) |
| `maintainer-review` | 11 and 7 | 7 (before 7) | 19 (21) |

`reviewer-findings` is the worst in every pool and `pr-babysit` is the second worst in the failed run. Keeping both leaves `pr` four procedures to carry. Keeping `takeover` too was not needed on the dev pool.

Frozen `pr` text (199 characters, `description.txt`):

> PRs: address review comments (/pr-review 1234), take over or finish someone else's PR, fork, branch or agent thread keeping credit, modernize an old PR, maintainer verdict (merge, close or supersede)

The kept `pr-babysit` description changes one thing: its pointer "use pr-comment-responder" becomes "use pr", because the target of that pointer is folded. Frozen text (162 characters):

> Watch one PR with one watcher, or triage open PRs by tier and merge. Use for `babysit this PR`, `pr-autofix`, `monitor open prs`. Do NOT use for threads (use pr).

The `reviewer-findings` description is unchanged. `arms.json` (sha256 prefix cf17ab601486eaa2) holds both arms. The text froze before the held-out pool was written.

## Arms

- Before arm: every skill frontmatter under `.claude/skills` at `origin/main` `20bc3a8eb6` (2026-12-10), 87 skills. Identical to the before arm of round 1, so the main pool before rows are the round 1 before rows, copied into `main/`.
- After arm: 84 skills. The four folded predecessors are absent, `pr` is present with the frozen text, and `reviewer-findings` and `pr-babysit` are present.

## Queries

- Main pool: the 24 fold queries and 12 controls of `evals/reports/pr-family-fold-routing-2026-12-10/queries.json` (sha256 prefix 293333217e04225c). It is a dev pool. Gating rows are the 15 queries aimed at the four folded members (60 rows over 2 models and 2 caps). The 9 queries aimed at `reviewer-findings` (3), `pr-babysit` (3), and `pr-autofix` (3) score against the kept skill and do not gate.
- Held-out pool: `held-out/queries.json` (sha256 prefix 85aac1b206aa990b), 6 queries per predecessor (36) and 3 neighbor controls. A separate sonnet subagent wrote it after the text froze and before any run. It saw only the post trim descriptions of the six predecessors and nine neighbors, and it was not told which members stay. Gating rows are the 24 queries aimed at the four folded members (96 rows). The 12 kept member queries (48 rows) and the 3 neighbor queries do not gate. They show whether `pr` takes requests that belong to a kept skill.

## Method

Harness `evals/skill-description-routing/route_cli.py`, one `claude --print` run per query and arm, `Skill` the only tool, 2 workers, `CLAUDE_CONFIG_DIR=$HOME/.claude-hub`. Models `claude-sonnet-5-5` and `claude-opus-5-5`. Caps: the host default and `--char-budget 80000`. A row whose `served` differs from the requested model is an error row and reruns. Scoring: the first `Skill` call of each run. A row is correct when it names the query's target. The target is the predecessor in the before arm, `pr` in the after arm for a folded member, and the kept skill itself in the after arm for a kept member.

## Pass rule

Per pool, pool the gating rows across 2 models and 2 caps. With N rows per arm the margin is floor(N/12): 5 on the 60 main rows and 8 on the 96 held-out rows. A pool passes when after correct rows are at least before correct rows minus the margin. The round passes when both pools pass. Controls and kept member rows are reported and do not gate. The margin is not overridden.

## Dev work before the freeze

Unscored dev runs at the default cap on 72 fold queries (24 main, 18 first held-out, 30 written by a separate subagent), both models. For the four folded members the before arm scored 90 of 94 rows scaled to the same 94 row base, so the floor is 83 of 94. Shape 2 texts scored 86, 87, and 86 of 94. The text of this round scored 87. Kept members scored 19 to 26 of 22 or 28 against 19 to 26 before, within 2 rows. These rows are not in the report and do not gate. A held-out set with 6 queries per member keeps one query that misses in every cell from using the whole margin.

## Ship requirements if the round passes

`reviewer-findings` and `pr-babysit` return as skills with their case trees under `evals/skills/`, restored from `origin/main`. The `pr` skill drops their procedures from its body. A new candidate receipt is recorded for `pr`. `check_skill_rewrite_evidence.py` must exit 0 at the final head. The ADR-131 row records the subset, with a debate log.

## If the round fails

Round 3 is the last. Stop after it and keep the PR draft.
