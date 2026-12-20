# ADR-131 reduced-panel debate log for 2026-12-17

## Summary

- Record reviewed in place, [ADR-131](../architecture/ADR-131-skill-catalog-listing-budgets-and-dispositions.md).
- Prior debate log. [ADR-131 debate log 3](ADR-131-debate-log-3.md) (6 of 6 Accept on Round 2, 2026-12-17).
- Outcome. Reduced-panel consensus (`architect` + `critic` per `AGENTS.md` rule for factual number and citation amendments), 2 of 2 Accept in two rounds.
- Final status. Accepted. Covers lines 160, 170, and 315 to 327 for Round 3 RoutingEval, skill-rewrite candidate pass 2, and updated description ceilings.

## Factual amendment check

Round 2 passed RoutingEval (`24/24`) but dropped `Read before you answer any /ship question` from `ship`, causing two regressions in skill evaluation. Round 3 restored that phrase in `ship` (`105` chars vs `104` baseline), passed RoutingEval (`24/24` target runs, `16/16` candidate controls, `15/16` before controls), cleared `check_skill_rewrite_evidence.py` via [`2026-12-17-candidate-2/receipt.json`](../../evals/skill-rewrites/ship/2026-12-17-candidate-2/receipt.json), and set `src/copilot-cli/skills` to `7,701` description chars and `14,436` listing chars (`564` below the INFERRED `15,000` gate).

## Round 1

Both seats voted Revise:
- `architect`: cite `evals/skill-rewrites/ship/2026-12-17-candidate-2/receipt.json` with trust metrics and `served_model_verified: false` at `ADR-131:317` and `:170`; fix `156` to `154` chars for `github` in `evals/reports/push-pr-retire-routing-2026-12-17.md:93`; list `Amendment 2026-12-17` at line 160 and owner/trigger on the Copilot CLI debt at line 170.
- `critic`: carry the evaluation limits from `push-pr-retire-routing-2026-12-17.md` into `ADR-131:317` (one G4 control per shortened skill per model at `80000`, `6` reused target requests, commit-handoff and `ship:close` checks-only untested), note the Round 1 no-skill call (`10` wrong routes + `1` no-skill call, `13` to `ship`), and fix `156` to `154` chars on report line 93.

## Round 2

After applying all Round 1 revisions (`ADR-131` kept at 383 lines with zero em or en dashes), both seats re-verified lines 158 to 174 and 310 to 335 of ADR-131 and lines 88 to 115 of the RoutingEval report and voted Accept.

## Final reviewer positions

| Reviewer | Vote | Evidence or limit |
|---|---|---|
| architect | Accept | Matches `budget.json:4-18`, `push-pr-retire-routing-2026-12-17.md:92-95,113`, and `2026-12-17-candidate-2/receipt.json` (`93` runs, `0.8996`, carried-over trust blocks, `served_model_verified: false`); `check_skill_rewrite_evidence.py` execution is external to the document audit. |
| critic | Accept | Incorporates G4 single-control, sample-size, commit-handoff, and checks-only limits, Round 1 counts, and `154`-char `github` fix; `receipt.json` and gate execution were outside this seat's Round 2 two-file re-read. |
