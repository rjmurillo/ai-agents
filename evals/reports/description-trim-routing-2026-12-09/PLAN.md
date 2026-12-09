# Description trim routing eval plan, round 2, 2026-12-09

This plan was committed before any round 2 run. It fixes the arms, the queries, and the pass rule. Round 1 (`round1/`, with its own `PLAN.md`) is diagnostic data. It does not admit the final descriptions.

## Why a second round

The owner raised the target twice during round 1, from 2,600 to 3,000 and then to 3,400 ListingChars, because three folds save less than ADR-131 estimated. Round 1 also failed three skills (`autoplan`, `git-advanced-workflows`, `programming-advisor`). In each, a verbatim query routed to no skill after its quoted trigger was cut. Round 2 keeps every quoted trigger, restores `autoplan` to main's text, and cuts filler and pointers that no collision needs.

## Arms

- Before: every `.claude/skills` frontmatter at `d562b4799` (origin/main, 2026-12-09), 100 skills.
- After: the same tree at the branch head that holds this plan (descriptions from commit `b97b1be86`). 47 descriptions differ (`changed.json`). `autoplan` and `ai-agents-external-claims` match main.
- `arms.json` holds both arms. The stock `extract_arms.py` built it.

## Queries

The run file is `evals/skill-description-routing/queries.json` at `d562b4799` (347 rows) followed by `heldout-queries.json` (243 rows), 590 rows in all:

- 147 round 1 held-out rows (`kind: heldout`, ids `*:r1-heldout-N`). They were written before round 1 and are first-set rows here.
- 96 round 2 held-out rows (`kind: heldout-r2`), 2 per changed skill plus 2 for `ai-agents-external-claims`. The description author wrote them after commit `b97b1be86` and before any round 2 run.

## Runs

`route_cli.py`, models `claude-sonnet-5-5` and `claude-opus-5-5`, host default cap and `--char-budget 80000`, 2 workers per invocation, every call through the owner's hub (`CLAUDE_CONFIG_DIR=$HOME/.claude-hub`). That is 4 runs of 1,180 rows each.

## Pass rule, per changed skill X

- Pool: every query whose target is X, in all 4 runs. N is the run count of the pool. k = floor(N / 12), the registered margin of 1 query run in 12 (ADR-131 Amendment 2026-12-08 D3), rounded down.
- Gate 1, own routes: after-arm correct runs >= before-arm correct runs - k.
- Gate 2, intrusions: after-arm runs where a query aimed at another skill first picks X <= before-arm count + k.
- The round 2 held-out subset is also reported on its own. It does not gate.
- `score.py` G1 to G4 on the 80000-cap runs are reported for each model.

## Retune rule

A skill that fails gets its round 1 text back if round 1 passed it, else main's text. No further rewording without a new round and new held-out queries. The PR needs a saving of at least 3,400 ListingChars after any revert.
