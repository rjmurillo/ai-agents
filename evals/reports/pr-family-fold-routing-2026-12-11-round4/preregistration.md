# pr family fold routing eval, round 4, preregistration, 2026-12-11

This file is committed before any scored run of round 4. It fixes the text, the arms, the queries, and the pass rule. Round 4 follows the three rounds in `evals/reports/pr-family-fold-routing-2026-12-10-tuning.md`. The brief for this round allows one scored round. A failure ends the work: no round 5.

## Shape

Six members fold into `pr`: `pr-comment-responder`, `pr-babysit`, `maintainer-review`, `reviewer-findings`, `takeover`, `modernize`. The three-member shape of round 3 saves 805 characters of the Copilot listing and cannot reach the 15,000 goal, so it is not used. Only the `pr` description changes from the tree at merge commit `501e0da4eb`.

Frozen text (197 characters, file `description.txt`):

> PR work: address review comments (/pr-review 1234), is a reviewer or bot claim true (dead code, race)?, babysit or triage PRs to merge, take over a PR, modernize old PR, maintainer PR/issue verdict

Before the freeze, unscored dev runs at the default cap on 144 queries (every fold query of rounds 1 to 3, deduplicated), both models, tried 7 texts. They scored 204 to 242 of 288 correct. The frozen text scored 238 of 288 on a 205 character variant and 242 on a 205 character relative; the frozen 197 character form itself had no dev run. Dev rows are not in the report and do not gate. The frozen text passed `scripts/validation/check_skill_skip_clauses.py` on the merged tree ("82 skill(s), 7 multi-member family/families") and the description contract tests (`tests/skills/pr`, `tests/skills/skillforge`, `tests/validation/test_check_skill_skip_clauses.py`: 1901 passed, 1 skipped).

## Arms

- Before arm: every skill frontmatter of `.claude/skills` at current main `cf5010cd1e` (2026-12-11), 88 skills. It holds the six predecessors and the staged `pr` skill of PR #8114 (description "Inspect the PR dispatch closure files...").
- After arm: the fold branch at `9259c22bb3` (2026-12-11), 82 skills, `pr` carrying the frozen text.
- `arms.json` (sha256 prefix 2e504f6c0ed992b0) holds both arms.

## Queries

Every query of rounds 1 to 3 is training data: the main pool and the 144 dev queries were used to pick the text.

- Main pool (`main/queries.json`, sha256 prefix 293333217e04225c): the 24 fold queries and 12 controls used since the first report. A dev pool by construction, as in round 1. The correct pick is the predecessor in the before arm and `pr` in the after arm.
- Held-out pool (`held-out/queries.json`): 18 fold queries (3 per predecessor) and 3 controls (`github`, `review`, `merge-resolver`), the same size and coverage as round 1. A fresh writer subagent that saw none of the earlier rounds wrote it. It got only the pre-fold descriptions of the six predecessors and nine neighbors from main (`cf5010cd1e`). It was not told the candidate text, any result, or any earlier query. The pool is committed before any scored run.

Note on the before arm: main carries a staged `pr` skill. A query whose correct before pick is a predecessor scores the same in both arms by the rule above (target = predecessor in before, `pr` in after).

## Method

Harness `evals/skill-description-routing/route_cli.py`, one `claude --print` run per query and arm, `Skill` the only tool, 2 workers, `CLAUDE_CONFIG_DIR=$HOME/.claude-hub`. Models `claude-sonnet-5-5` and `claude-opus-5-5`. Caps: the host default and `--char-budget 80000`. An error row, or a row whose `served` differs from the requested model, reruns. Scoring: the first `Skill` call of each run.

## Pass rule

Per pool, pool the fold rows across 2 models and 2 caps. With N rows per arm the margin is floor(N/12): 8 on the 96 main rows, 6 on the 72 held-out rows. A pool passes when after correct rows are at least before correct rows minus the margin. The round passes when both pools pass. Controls are reported and do not gate. The margin is not overridden.

## If the round fails

Push the round 4 report as evidence, leave PR #8106 draft, report the failure rows. No round 5.

## If the round passes

Make the ADR-127 candidate receipt for `pr`, fix every red gate, set the ADR-131 PR-family row to admitted citing the round 4 report, set the ceilings to the measured values, update the PR body, mark the PR ready. Do not merge.
