# ADR Debate Log: re-anchor pytest.yml citations after the assertion quality ratchet step

## Summary

- **Rounds**: 2 of 10
- **Outcome**: Consensus
- **Final Status**: unchanged
- **Scope**: line-number citations into `.github/workflows/pytest.yml` in `ADR-101-enforcement-planes.md` and `ADR-104-gate-tier-placement-and-budgets.md`, plus one in `tests/validation/test_check_push_lock_before_commit.py`.
- **Panel**: reduced panel, architect and critic. The edit changes no executable enforcement. Each seat ran as a separate agent with a read-only brief.

The branch adds one five-line step, `Run assertion quality ratchet (whole tree)`, to the `count-ratchet-guard` job: a blank line, two comment lines, `name`, and `run` at `pytest.yml:261-265`. Every later line moves down by five. The edit adds five to each citation that was correct on `origin/main` and points below line 260. It changes no decision, status, requirement, or enforcement rule.

## Round 1

Four citations, the ones `citation_freshness.py` reported:

| Citation | Old | New | Evidence at the new range |
|---|---|---|---|
| ADR-101:160 | 1043-1062 | 1048-1067 | `test-result` job, `name: Run Python Tests` at 1054, `if: ${{ !cancelled() }}` at 1067 |
| ADR-104:47 | 318-324 | 323-329 | `test:` at 323, the requirement-1 comment, `runs-on` at 329 |
| ADR-104:698 | 1109-1113 | 1114-1118 | `security:` at 1114, `name: Python Security Checks` at 1115 |
| test_check_push_lock_before_commit.py:38 | 1209-1249 | 1214-1254 | `test-windows-pwsh:` at 1214, `run_pytest_windows.py -v` at 1254 |

| Agent | Position |
|-------|----------|
| architect | Accepted. Each range holds the text its sentence cites, and the diff changes only these numbers. |
| critic | Rejected. The four are correct, but ADR-101:33 (`318-323`) and ADR-104:556 (`984-1040`) also point below the insertion and were not moved. ADR-101:189, ADR-101:297 (after 237), and ADR-101:427-428 also do not match. |

## Round 2

Each critic finding was checked against `origin/main` (`git show origin/main:.github/workflows/pytest.yml`):

- ADR-101:33 `318-323`: correct on main (`test:` at 318). Moved to `323-328` (`test:` at 323).
- ADR-104:556 `984-1040`: correct on main (`testmon-seed:` at 984, `retention-days: 7` at 1040). Moved to `989-1045` (`testmon-seed:` at 989, `retention-days: 7` at 1045).
- ADR-101:189 `262-266`: already stale on main (262 and 266 are comment lines of the ARG ratchet step, not the `test` job). Not changed: this edit does not repair older drift.
- ADR-101:297 `322,511,625,796`: already stale on main (130 is `contents: read`, not a `./.github/actions/` use). Not changed, same reason.
- ADR-101:427-428 `718-731`: already stale on main (718 is `env:`). Not changed, same reason.

Both seats accept the round 2 tree: every citation that was correct on `origin/main` is still correct, and the stale ones are no worse.

## Note on citation form

Line-number citations into a workflow move on every insertion above them, and three of the citations in ADR-101 had already drifted on `origin/main`. A symbol anchor (job or step name) would not drift. This edit keeps the line-number form that both ADRs use and does not change the citation convention; the three stale citations are listed in the pull request body for a separate fix.

## Decision

Accepted. Apply the six citation re-anchors. No ADR requirement, status, or enforcement behavior changes.
