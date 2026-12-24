# ADR Debate Log: the split covers every test only when all legs read one durations map

## Summary

- **Rounds**: 2 of 10
- **Outcome**: Consensus
- **Final Status**: unchanged
- **Scope**: the durations-cache row in `ADR-101-enforcement-planes.md` and in `ADR-104-gate-tier-placement-and-budgets.md`, and the line-number citations into `.github/workflows/pytest.yml` that issue #7835 moved.
- **Panel**: reduced panel, architect and critic. The edit corrects a stated fact and changes no requirement, status, or enforcement rule. Each seat ran as a separate agent with a read-only brief.

## Why

Both rows said that a hostile or empty map ends red or unbalanced, never green with tests skipped. That holds only when every split leg of a run reads the same map. On PR #8160 (2026-12-17) three legs read one map and three read another, 726 of 2872 test modules ran on no leg, and the required check passed. Evidence: `.serena/memories/ci/decision-pytest-split-map-race.md`.

## Round 1

| Agent | Position |
|-------|----------|
| architect | Disagree-and-Commit. The corrected sentences match the code. ADR-104 still cited `test-result` at `:1048-1108` (four places, now `:1068-1128`) and the matrix at `:318-380` (four places, now `:318-382`). |
| critic | Block, cleared by the same ADR-104 citations. Also: "gives every leg the newest map" is overstated when no map is old enough. |

## Round 2

Applied: the eight ADR-104 citations, and "when one exists" in ADR-101. These were the only conditions either seat set.

Not changed, already stale on `origin/main` (ae0544be06, 2026-12-23): ADR-101:427-428 `718-731` and ADR-101:297 `511,625,796`. The pull request body lists them.

## Decision

Accepted. No ADR requirement, status, or enforcement behavior changes.
