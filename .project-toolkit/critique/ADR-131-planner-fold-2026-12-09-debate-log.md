# ADR Debate Log: ADR-131 planner fold row, 2026-12-09

## Summary

- **Rounds**: 2 of 10
- **Outcome**: Consensus after fixes (critic READY in round 2)
- **Final Status**: unchanged (accepted)
- **Scope**: `.project-toolkit/architecture/ADR-131-skill-catalog-listing-budgets-and-dispositions.md`, the `planner`, `requirements-interview`, `execution-plans` row of the Amendment 2026-12-08 table only: Admitting RoutingEval, Estimated listing saving, and Status cells, plus the frontmatter `date`.
- **Panel**: reduced, architect and critic. The edit changes one table row. It changes no executable enforcement and no rule another gate reads.
- **Prior debate logs**: `ADR-131-github-url-intercept-fold-2026-12-08-debate-log.md`, `ADR-131-reflect-checkpoint-fold-2026-12-08-debate-log.md`, and the earlier ADR-131 logs, all closed.

## Evidence

- `evals/reports/planner-fold-routing-2026-12-09.md` and its rows: round 1 tuned pool 33 of 36 after against 33 of 36 before; held-out 24 of 24 against 24 of 24; round 0 27 of 36 and 17 of 24; 0 error rows of 392.
- `scripts/skill_description_budget.py`: `src/copilot-cli/skills` ListingChars 22,322 at `0a807c707` (2026-12-08), against main's ceiling of 23,133 at `efdcb043f` (2026-12-08). 811 saved; the `plan` description grew from 181 to 200 chars.

## Round 1 Summary

### Agent Positions

| Agent | Position | Rationale |
|---|---|---|
| architect | Accept with fixes (verdict: ACCEPT_WITH_FIXES) | Recomputed both pools from the rows: 0 runs below baseline, floor 30 of 36. Cite the evaluated description commit, not the `wip` commit `0f43c309d`; cite the fold PR; state the removal checklist result. |
| critic | Revise (verdict: REVISE) | Every number matches the rows, and the five `arms.json` files differ only in the four affected skills. Name the held-out leakage from round-0 failure shapes, label the pass pool as the tuned pool, state the small sample, say why the control drop does not gate, fix the `670cdb8d2` date, and anchor the 22,322 count to a SHA. |

### Fixes applied

- The Admitting RoutingEval cell says "tuned pool", states that the description author wrote the held-out set after round 0, and states that the 3-run margin equals one query that misses in all 4 runs.
- The saving cell anchors 22,322 to `0a807c707` (2026-12-08).
- The Status cell cites the evaluated description at `21dff6d49` and the removal checklist result (`build_all.py --check` exit 0, no retired tree in any mirror, the notice in `docs/training/install-on-every-host.md`). It states that the `pre-mortem:verbatim` drop sits outside Decision 2 item 2, which binds queries aimed at a removed skill.
- After the PR opened, the Status cell also names fold PR #8080, as architect asked. No other text changed.
- The report dates `670cdb8d2` as 2026-12-08 and adds two Limits bullets: held-out leakage and the tuned pool.

### Open items, not changed

- Critic noted that the 3 of 16 control drop has no stated significance test. Not applied: the report records the observed counts and the repeat run, and Decision 2 item 2 sets no control threshold.

## Round 2 Summary

The critic re-read the row and the report Limits section at `20327b3c7` (2026-12-08) after the round 1 fixes. Architect accepted in round 1 with fixes, and every fix it named is in the row.

| Agent | Position | Rationale |
|---|---|---|
| critic | Ready (verdict: READY) | The tuned-pool label, the held-out leakage, the small-sample margin, the control drop outside Decision 2 item 2, and both date anchors are in the row and the report. The ADR diff has 2 hunks: the row and the frontmatter date. The declined significance test is acceptable because the row records the counts and the repeat run. |

The critic did not check the PR number, the `build_all.py --check` result, the mirror scan, or the 22,322 figure. The PR body carries the command evidence for those.
