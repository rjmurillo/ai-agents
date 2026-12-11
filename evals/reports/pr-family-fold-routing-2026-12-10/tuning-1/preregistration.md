# pr family fold routing eval, tuning round 1, preregistration, 2026-12-10

This file is committed before any scored run of tuning round 1. It fixes the text, the arms, the queries, and the pass rule. It extends `evals/reports/pr-family-fold-routing-2026-12-10/preregistration.md`, which spent its 2 description rounds. Owner decision D4 of 2026-12-10 ("C: More tuning rounds") authorizes up to 3 more rounds. The 1-in-12 margin stays: no override, no hidden skills.

## Shape

Shape 1: retune the `pr` description, at most 200 characters, with all six predecessors folded. No other skill text changes. This round is tuning round 1 of at most 3.

Frozen text (197 characters, file `description.txt`):

> PR work: address review comments (/pr-review 1234), check a reviewer or bot claim, babysit or triage open PRs to merge, take over a PR or agent branch, modernize old PR, maintainer PR/issue verdict

The text was frozen before the held-out pool was written. The frontmatter `metadata.routing` block does not reach the model listing, so the registered change is the description alone.

## Arms

- Before arm: every skill frontmatter under `.claude/skills` at `origin/main` `20bc3a8eb6` (2026-12-10), 87 skills. It holds the six predecessors and no `pr`. This is the post trim catalog (PR #8105), so it replaces the `bfa03762d` catalog of the first registration. The before arm of every pool reruns on it.
- After arm: the merge head `e3a40b1796` (2026-12-10) of the fold branch, 82 skills, with the `pr` description replaced by the frozen text. Only `review` differs from the before arm besides the six removed entries and `pr`.
- `arms.json` (sha256 prefix ebb5b9ea716248d8) holds both arms.

## Queries

- Main pool: the 24 fold queries and 12 controls of `evals/reports/pr-family-fold-routing-2026-12-10/queries.json` (sha256 prefix 293333217e04225c). It is a dev pool for this text: earlier rounds were written from its misses.
- Held-out pool: `held-out/queries.json` (sha256 prefix f28a9b00a1bf4bab), 18 fold queries (3 per predecessor) and 3 controls (`github`, `review`, `merge-resolver`). A separate sonnet subagent wrote it after the text froze and before any run. It saw only the post trim descriptions of the six predecessors and nine neighbors. It saw no result, no frozen text, and no earlier query. The correct pick is the predecessor in the before arm and `pr` in the after arm.

## Method

Harness `evals/skill-description-routing/route_cli.py`, one `claude --print` run per query and arm, `Skill` the only tool, 2 workers, `CLAUDE_CONFIG_DIR=$HOME/.claude-hub`. Models `claude-sonnet-5-5` and `claude-opus-5-5`. Caps: the host default and `--char-budget 80000`. A row whose `served` differs from the requested model is an error row and reruns. Scoring: the first `Skill` call of each run.

## Pass rule

Per pool, pool the fold rows across 2 models and 2 caps. With N rows per arm, the margin is floor(N/12): 8 on the 96 main rows and 6 on the 72 held-out rows. A pool passes when after correct rows are at least before correct rows minus the margin. The round passes when both pools pass. Controls are reported and do not gate. The margin is not overridden.

## Dev work before the freeze

Unscored dev runs at the default cap on 72 fold queries (24 main, 18 burned held-out, 30 written by a separate subagent), both models, 144 rows per text. The before arm scored 135 of 144, so the floor is 123. Seven texts scored 110 to 122 of 144. The best, this round's text, scored 122. No shape 1 text reached the floor on the dev pool. The round runs anyway, as the first gated test of the best text. These dev rows are not in the report and do not gate.

## If the round fails

`SKILL.md` keeps the round 2 text, so the ADR-127 receipt stays valid and no new receipt is bought. The tested text lives in `arms.json`. The next round moves to shape 2: fold a subset and keep the worst-routing members as their own skills.

## If the round passes

The text goes into `src/claude/skills/pr/SKILL.md` and its mirrors, a new candidate receipt is recorded, and the ADR-131 row is amended with a debate log.
