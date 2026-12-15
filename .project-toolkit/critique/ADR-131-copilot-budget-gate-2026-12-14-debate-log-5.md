# ADR Debate Log: re-anchor ADR-131 citations after the measure code extraction

## Summary

- **Rounds**: 1 of 10
- **Outcome**: Consensus
- **Final Status**: unchanged (accepted)
- **Scope**: two citations in lines 57 and 64, and the References list in line 355, of `.project-toolkit/architecture/ADR-131-skill-catalog-listing-budgets-and-dispositions.md`.
- **Panel**: reduced panel, architect and critic. The edit changes no decision and no rule another gate reads.
- **Prior debate log**: `.project-toolkit/critique/ADR-131-copilot-budget-gate-2026-12-14-debate-log-4.md` (closed).
- **Claims ledger**: `.project-toolkit/critique/ADR-131-copilot-budget-gate-2026-12-14-claims-ledger.md`, rows 10, 17, 18, 34, and 37.

The edit changes `scripts/skill_description_budget.py:93` to `scripts/skill_description_budget_measure.py:30` (line 57), and `scripts/skill_description_budget.py:284` to `scripts/skill_description_budget.py:155` (line 64). It adds `scripts/skill_description_budget_measure.py` and `scripts/skill_description_budget_roots.py` to the References list (line 355).

## Evidence

Two commits on this branch moved code between the budget script modules with no behavior change. The orchestrator of the work states that the owner chose the extraction of the measure code in decision D6 on 2026-12-15. That decision record is not readable from the repository.

- Commit `b2ff05bfb5` (2026-12-15) moved the measure code, with `COPILOT_ENTRY_MARKUP_CHARS` and `BudgetReport`, from `scripts/skill_description_budget.py` to `scripts/skill_description_budget_measure.py`. It moved `RootResult`, its two renderers, and `measure_roots` to `scripts/skill_description_budget_roots.py`. The checker module went from 493 to 258 lines, so the `--tighten` line moved.
- Commit `7ec6d832ca` (2026-12-15) moved `ClaudeCodeListing` and `parse_claude_code_listing` from `scripts/skill_description_budget_claude.py` to `scripts/skill_description_budget_host_config.py`.

At `7ec6d832ca` (2026-12-15):

- `scripts/skill_description_budget_measure.py:30` is `COPILOT_ENTRY_MARKUP_CHARS = 93`.
- `scripts/skill_description_budget.py:155` is `"--tighten",`.
- `BudgetReport.fit_count` is at `scripts/skill_description_budget_measure.py:120`.
- `git ls-files` prints 9 files for `scripts/skill_description_budget*.py` and 6 files for `tests/test_skill_description_budget*.py`.

## Round 1 Summary

### Key Issues Addressed

- Whether each new citation holds the code its sentence names. Both seats read line 30 and line 155: they do.
- Whether another ADR sentence names a file that no longer holds its code. The architect read the other mentions (lines 24, 62, 164, 205, 264, 342): each names the checker as a command, a gate, or a source of a number, and stays true. The amendment names `HostGate`, `host_gate`, `gate_lines`, `_require_ratchets_under_gates`, `GATE_STATES`, and `parse_host_budgets`; none of them moved in these two commits.
- Whether the changed ledger rows hold. The critic ran the command of each row: row 17 prints lines 30 and 155, row 18 finds `fit_count` in the measure module, row 34 counts 9 scripts and 6 tests, row 37 prints 7 paths, and row 10 finds the Claude Code listing parser below `parse_host_budgets`.
- Whether the gate rows of the ledger still hold. The ledger has 38 claim rows, and rows 20, 21, and 38 are the only rows not labeled VERIFIED. The edit adds no row.
- Whether the edit changes any decision. It does not. Frontmatter `status` stays `accepted`.

### Agent Positions

| Agent | Position |
|-------|----------|
| architect | Accept. No findings. |
| critic | Accept. No findings. |

## Final Disposition

Consensus: accept the re-anchor. ADR status stays accepted. A later edit above line 30 of the measure module or line 155 of the checker module makes the two citations stale again.
