# ADR Debate Log: re-anchor pytest.yml citations after the move to eight split legs

## Summary

- **Rounds**: 2 of 10
- **Outcome**: Consensus
- **Final Status**: unchanged
- **Scope**: line-number citations into `.github/workflows/pytest.yml` in `ADR-101-enforcement-planes.md` and `ADR-104-gate-tier-placement-and-budgets.md`, and the leg count that ADR-104 states in two places.
- **Panel**: reduced panel, architect and critic. The edit changes no executable enforcement. Each seat ran as a separate agent with a read-only brief.

The branch raises `SPLIT_COUNT` from 6 to 8 and adds the matrix legs `split-7` and `split-8`. The matrix grows by six lines, and the later lists of leg files grow by two lines each, so later lines move down by 6 to 14. The `test` matrix now has 10 legs: eight splits, `safe-push`, and `pr-autofix`.

## Round 1

| Citation | Old | New | Evidence at the new range |
|---|---|---|---|
| ADR-101:160 | 980-999 | 994-1013 | `test-result` at 997, `if: ${{ !cancelled() }}` at 1011 |
| ADR-104, four places | 323-386 | 323-392 | `test:` at 323, the last matrix entry ends at 392 |
| ADR-104, four places | 983-1044 | 997-1058 | the whole `test-result` job |
| ADR-104:684 | 1046-1050 | 1060-1064 | `security:` at 1060, `name: Python Security Checks` at 1061 |
| ADR-104:676 and 766 | 8-leg | 10-leg | ten `- partition:` entries |

| Agent | Position |
|-------|----------|
| architect | Accepted. Each new range holds the text the old range held. No ADR fixes the split count, a runner budget, or a leg name. ADR-101 requirement 1 still holds: the `test` job has no `needs:` and no job-level `if:`. |
| critic | Rejected. The ADR citations are correct, but the branch missed other places: seven test expectations of six splits, one citation in `provenance.md`, one skill template without its render, and leg counts in `tests/AGENTS.md` and two context files. |

## Round 2

Each critic finding was correct and is fixed in the branch. Test expectations now come from `SPLIT_COUNT` where that keeps the test meaningful. The critic read the fixed tree and accepted it. The architect's position did not change, because no ADR text changed after round 1.

## Stale on main before this edit

These were wrong on `origin/main` at `6ad642204` (2026-12-29) and are not changed here:

- ADR-101:189, ADR-101:297, ADR-101:427 and ADR-101:428 cite `pytest.yml` ranges that hold other text.
- ADR-104:680 says that `test-result` needs 7 upstream jobs. It needs 8: `semantic-hooks-import` is missing from the list.

## Decision

Accepted. Apply the citation re-anchors and the leg count. No ADR requirement, status, or enforcement behavior changes.
