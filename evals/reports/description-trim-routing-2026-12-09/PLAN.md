# Description trim routing eval plan, round 4 (deciding), 2026-12-09

This plan was committed before any round 4 run. It fixes the arms, the queries, and the pass rule. Earlier rounds are diagnostic data: `round1/` (complete), `round2-partial/` (stopped at 302 rows when the target rose), and `round3/` (complete, 7 skills failed). None of them admits the final descriptions.

## Why a fourth round

Round 3 failed 7 skills. The brief allows a retune and a rerun with new held-out queries. Round 4 restores the text each miss points at:

- `adr-review` and `adr-generator`: their round 1 text, which passed round 1 and keeps "apply open-debate findings" and the cross-pointers.
- `decision-question`: "ask the user to choose".
- `git-advanced-workflows`: "or recovering lost commits".
- `skill-doctor`: `check ADR drift`.
- `autoplan`: main's text. Round 3's shorter text sent `autoplan` queries to `analyze`, which caused the `analyze` failure; `analyze` keeps its round 3 text.

To hold the saving above 3,800, round 4 also trims 12 skills that passed round 3 with no own-route loss beyond the margin.

## Arms

- Before: every `.claude/skills` frontmatter at `824ea71ee` (origin/main, 2026-12-09), 89 skills. Main gained the plan, technical-writing, and memory folds after round 3; none of them changed a description this PR edits.
- After: the branch head that holds this plan. 48 descriptions differ (`changed.json`). `autoplan` matches main.
- `arms.json` holds both arms. The stock `extract_arms.py` built it.

## Queries

The run file is `evals/skill-description-routing/queries.json` at `824ea71ee` (347 rows) followed by `heldout-queries.json` (329 rows), 676 rows in all:

- 233 earlier held-out rows written before the final text of their skill: 147 round 1 (`heldout`), 50 round 2 (`heldout-r2-prior`), and 36 round 3 (`heldout-r3-prior`). They are first-set rows here.
- 96 held-out rows written after the final text of their skill (`heldout-final`): 62 earlier rows for the 31 skills whose text did not change after the round they came from, and 34 round 4 rows for the 17 skills that changed in round 4. The description author wrote each set after the text it tests and before any run on that text.

## Runs

`route_cli.py`, models `claude-sonnet-5-5` and `claude-opus-5-5`, host default cap and `--char-budget 80000`, 2 workers per invocation, every call through the owner's hub (`CLAUDE_CONFIG_DIR=$HOME/.claude-hub`). That is 4 runs of 1,352 rows each.

## Pass rule, per changed skill X

- Pool: every query whose target is X, in all 4 runs. N is the run count of the pool. k = floor(N / 12), the registered margin of 1 query run in 12 (ADR-131 Amendment 2026-12-08 D3), rounded down.
- Gate 1, own routes: after-arm correct runs >= before-arm correct runs - k.
- Gate 2, intrusions: after-arm runs where a query aimed at another skill first picks X <= before-arm count + k.
- The `heldout-final` subset is also reported on its own. It does not gate.
- `score.py` G1 to G4 on the 80000-cap runs are reported for each model.

## Failure rule

This is the second tuning round. A skill that fails gets main's text back, with no further rewording in this PR. If the reverts drop the saving below 3,800 ListingChars, the report gives the gap, and the PR stays a draft per the brief.
