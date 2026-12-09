# Description trim routing eval plan, 2026-12-09

This plan was committed before any scored run. It fixes the arms, the queries, and the pass rule.

## Arms

- Before: every `.claude/skills` frontmatter at `670cdb8d2` (origin/main, 2026-12-09), 103 skills.
- After: the same tree at the trim branch head that holds this plan. 49 descriptions differ (`changed.json`).
- `arms.json` holds both arms. `extract_arms.py` built it; no skill is added or removed, so the stock extractor works.

## Queries

`queries.json` holds 488 queries:

- 341 rows copied from `evals/skill-description-routing/queries.json`. Every row runs, not only the rows aimed at the 49 trimmed skills, so a trimmed skill that starts to take a neighbor's queries shows up.
- 147 held-out rows (`kind: heldout`), 3 per trimmed skill. The author of the new descriptions wrote them after commit `fef5ce67d` and before any scored run.

Amendment before any scored run. A first run started at `76d584656` and stopped after 3 minutes, unread, because `pre_pr.py` failed two description gates (Skill SKIP Clause Routing in 4 families, and a path-like `Build/Release` in `pipeline-validator`). The fix changed 8 descriptions, and 6 more got shorter to keep the saving above 2,600. These 14 descriptions changed after the held-out queries were written. The held-out queries stay as committed. The partial rows of the stopped run are not in this folder and never reach a score.

## Runs

`route_cli.py`, models `claude-sonnet-5-5` and `claude-opus-5-5`, host default cap and `--char-budget 80000`, 2 workers per invocation, every call through the owner's hub (`CLAUDE_CONFIG_DIR=$HOME/.claude-hub`). That is 4 runs of 976 rows each.

## Pass rule, per trimmed skill X

- Pool: every query whose target is X (first-set rows plus held-out rows), in all 4 runs. N is the run count of the pool. Every pool has at least 5 queries, so N is 20 or more.
- Allowed drop: k = floor(N / 12). This is the registered margin of 1 query run in 12 (ADR-131 Amendment 2026-12-08 D3), rounded down.
- Gate 1, own routes: after-arm correct runs >= before-arm correct runs - k.
- Gate 2, intrusions: after-arm runs where a query aimed at another skill first picks X <= before-arm count + k.
- The held-out subset and the first-set subset are also reported on their own. They do not gate.
- `score.py` G1 to G4 on the 80000-cap runs are reported for each model (ADR-131 Decision 2 item 2, shorten).

## Retune rule

A skill that fails gate 1 or gate 2 gets one retune: restore the trigger or pointer text the trim cut. It then reruns with 3 new held-out queries written after the retune, plus its existing pool, in all 4 runs. A skill that fails again gets its original description back. The PR still needs a saving of at least 2,600 ListingChars after any revert.

## Known confound

At the host default cap the after arm is shorter, so it shows more descriptions than the before arm. That favors the after arm. The 80000-cap runs show every description in both arms and decide a disagreement.
