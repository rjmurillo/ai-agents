# ADR Debate Log: ADR-131 Amendment 2026-12-08, Copilot listing folds

## Summary

- **Rounds**: 1 of 10
- **Outcome**: Consensus after P0 and P1 fixes
- **Final Status**: unchanged (accepted record, amendment in place)
- **Scope**: `.project-toolkit/architecture/ADR-131-skill-catalog-listing-budgets-and-dispositions.md`. New section `## Amendment 2026-12-08, Copilot listing folds`, one sentence each in Status and Decision 5, one Negative consequence, the frontmatter `date`.
- **Panel**: reduced, architect and critic. The edit changes no executable enforcement and no rule another gate reads. The owner set the rows, the rejections, and the margin.
- **Claims ledger**: `.project-toolkit/critique/ADR-131-copilot-listing-folds-2026-12-08-claims-ledger.md`
- **Prior debate logs**: `ADR-131-d5-margin-and-admission-2026-12-05-debate-log.md` and earlier, all closed.

## Evidence

- Owner decisions 2026-12-08 D1 (no budget raise, fold instead), D2 (eight families approved, four declined), D3 (1-in-12 margin for the nine rows), given as decision briefs in the work session.
- Budget script output at `dd00f7956` (ledger rows 1 and 2).

## Round 1 Summary

### Agent Positions

| Agent | Position | Rationale |
|---|---|---|
| architect | Accept with fixes (verdict: ACCEPT_WITH_FIXES) | `pr` saving, markup constant 92 versus 93, stale INFERRED state, garbled runtime string, local evidence framing, table columns, spec pointer |
| critic | Accept with fixes (verdict: ACCEPT_WITH_FIXES) | `pr` row reading, no registered margin, target growth, local framing, stale Decision 1 figures, `.claude/skills` scope, order and gate PR, Decision 2 item 2 debt, negative consequences, label clash |

### Fixes applied

- Figures now come from the tracked budget script (93 chars per entry): 24,199 and 9,199 over.
- The `pr` row keeps `pr-babysit` as the many-PR skill per Decision 5 Detail 2; the saving is about 1,157. The architect's double-count finding does not hold under that reading, and the text now states the reading.
- The owner registered the 1-in-12 margin for the nine rows (2026-12-08 D3).
- Observations are labeled as one machine, not reproducible from the repository; the runtime text uses `<N>` placeholders.
- The amendment states the fold order, names the final PR that adds the 15,000 ceiling, records the target-growth rule, the `.claude/skills` scope limit (about 22,333 after the folds), and the Decision 2 item 2 debt rule.
- The table gains an Admitting RoutingEval column. Labels read "2026-12-08 D1, D2, and D3".
- Consequences, Negative, gains the cost of the folds and the 2026-12-08 figure.

### Open items, not changed

- `SPEC-skill-catalog-listing-caps.md` line 34 still says "15,000 or 30,000 upstream". The spec is Draft; criterion 3 accepts an owner-recorded design point, which this amendment records.
- The Decision 1 Copilot rows stay INFERRED and DISPUTED for earlier versions; the amendment states the 1.0.123 observation without restating the table.
