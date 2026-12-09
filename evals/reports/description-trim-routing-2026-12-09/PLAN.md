# Description trim routing eval plan, round 3 (deciding), 2026-12-09

This plan was committed before any round 3 run. It fixes the arms, the queries, and the pass rule. Round 1 (`round1/`) is complete diagnostic data. Round 2 (`round2-partial/`) stopped after 302 of 4,720 rows when the owner raised the target again. Neither admits the final descriptions.

## Why a third round

The owner raised the target to 3,800 ListingChars, because three more folds save less than ADR-131 estimated. Round 3 also fixes two quoted phrases that the Skill Trigger Phrase Resolution gate flagged in round 2 (`create a skill` on `skillforge`, `generate spec` on `spec`). It cuts 26 descriptions further where round 1 showed that the skill routes without its quoted trigger, and it retries a shorter `autoplan` that keeps `handle it`.

## Arms

- Before: every `.claude/skills` frontmatter at `d562b4799` (origin/main, 2026-12-09), 100 skills.
- After: the branch head that holds this plan (descriptions from commit `6bd05e551`). 49 descriptions differ (`changed.json`).
- `arms.json` holds both arms. The stock `extract_arms.py` built it.

## Queries

The run file is `evals/skill-description-routing/queries.json` at `d562b4799` (347 rows) followed by `heldout-queries.json` (295 rows), 642 rows in all:

- 147 round 1 held-out rows (`kind: heldout`). They are first-set rows here.
- 52 round 2 held-out rows for the 26 skills that changed again in round 3 (`kind: heldout-r2-prior`). They are first-set rows here.
- 96 held-out rows written after the final text of their skill (`kind: heldout-final`): 44 round 2 rows for the 23 skills whose text did not change after round 2 (including `ai-agents-external-claims` and its round 2 queries), and 52 round 3 rows for the 26 skills that changed. The description author wrote each set after the text it tests and before any run on that text.

## Runs

`route_cli.py`, models `claude-sonnet-5-5` and `claude-opus-5-5`, host default cap and `--char-budget 80000`, 2 workers per invocation, every call through the owner's hub (`CLAUDE_CONFIG_DIR=$HOME/.claude-hub`). That is 4 runs of 1,284 rows each.

## Pass rule, per changed skill X

- Pool: every query whose target is X, in all 4 runs. N is the run count of the pool. k = floor(N / 12), the registered margin of 1 query run in 12 (ADR-131 Amendment 2026-12-08 D3), rounded down.
- Gate 1, own routes: after-arm correct runs >= before-arm correct runs - k.
- Gate 2, intrusions: after-arm runs where a query aimed at another skill first picks X <= before-arm count + k.
- The `heldout-final` subset is also reported on its own. It does not gate.
- `score.py` G1 to G4 on the 80000-cap runs are reported for each model.

## Retune rule

A skill that fails gets main's text back. No further rewording in this PR. The PR needs a saving of at least 3,800 ListingChars after any revert; if a revert drops it below, the report says so and gives the gap.
