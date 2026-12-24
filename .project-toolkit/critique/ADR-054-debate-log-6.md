# ADR Debate Log: ADR-054 constant raw-SQL amendment, date and rollback text

## Summary

- **Rounds**: 1 of 10
- **Prior debate log**: [ADR-054 debate log 5](ADR-054-debate-log-5.md)
- **Outcome**: Consensus, two Accept votes
- **Final Status**: accepted

A review bot on PR #8442 and the date-drift check reported that the frontmatter
date was older than the evidence in the amendment. The `/review` axes reported
two more defects: the rollback step left `base_dir` unused, and the text on the
`sqlite3`-only alternative claimed more than the eval showed.

This edit fixes all three. It is prose and frontmatter only, so the reduced panel
of architect and critic reviewed it. No code changed. Log 5 left no unresolved
P0 or P1. **Claims ledger**: [ADR-054 claims ledger](ADR-054-claims-ledger.md).

## Evidence

On 2026-12-24, the old rollback step on `4c5a60dc17` failed
`check_unused_arguments.py` with ARG001 on `base_dir`. The new step passed that
check, ruff, and mypy. The two push-test cases that expect a clear then blocked.

## Round 1 Summary

### Agent Positions

| Agent | Position | Main finding |
|---|---|---|
| Architect | Accept | The step works. The word "caller" missed the unit test that also passes `base_dir`. |
| Critic | Accept | The same caller gap, and the contributor text missed the exemption for collections. |

### Key Issues Addressed

- **P2, both seats**: the rollback step now says "callers".
- **P2, architect**: the `sqlite3`-only text now says "a file without that import".
- **P2, critic**: `CONTRIBUTING.md` now names the tuple, list, and dict exemption.
- **P2, critic, not changed**: a bare `x + 1` or `x % 2` as a later argument also
  blocks, because the proof reads the operator and not the type. The Limits
  already say that bound parameters joined inline with `+` block.
