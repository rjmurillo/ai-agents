# ADR Debate Log: ADR-054 constant raw-SQL amendment

## Summary

- **Rounds**: 1 of 10
- **Prior debate log**: [ADR-054 debate log](ADR-054-debate-log.md)
- **Outcome**: Consensus, six Disagree-and-Commit votes
- **Final Status**: accepted

The amendment serves [issue #7876](https://github.com/rjmurillo/ai-agents/issues/7876).
**Claims ledger**: [ADR-054 claims ledger](ADR-054-claims-ledger.md).

## Round 1 Summary

The panel reviewed the draft amendment and commit `17241d27ce` (2026-12-23).

### Agent Positions

| Agent | Position | Main finding |
|---|---|---|
| Architect | Disagree-and-Commit | The dynamic-access claim was wider than the code. No rollback text. |
| Critic | Disagree-and-Commit | `.format()` clears, but the text said every call blocks. |
| Independent thinker | Disagree-and-Commit | 26 runtime probes. False clears only through reflection, mocks, or name mangling. |
| Security | Disagree-and-Commit | `locals().update(config)` at module scope cleared. |
| Analyst | Disagree-and-Commit | The ledger had no rows for this amendment. "Any call" was too wide. |
| High-level advisor | Disagree-and-Commit | Scope is right. State that the second reported push still blocks. |

### Key Issues Addressed

- **False clears (P1).** The binder list now covers `locals`, frame globals,
  `__globals__`, `__setattr__`, and aliased imports of any listed binder. A name
  that contains a double underscore stays unproved. A lone carriage return and a
  `MemoryError` keep the finding blocking. Each has a test.
- **Text wider than the code (P1).** The amendment names `.format()`, calls the
  binders a list, and moves mocks and string access to Limits.
- **Missing evidence and rollback (P1).** The amendment holds the eval scores,
  the case-selection limit, and a one-clause rollback.
- **Second reported push (P1).** The amendment states that it still blocks.

### After the vote

A separate code review of `f42bc9019b` (2026-12-23) led to `f3b03ad23e`
(2026-12-23). The gate prints a `NOTE` for each cleared finding, refuses source
encodings other than UTF-8, and tests every listed binder. Closure cells moved
to Limits. That does not widen the exception. A second review led to
`f03ef73de9` (2026-12-23), which prints notes only for a scan report that
passes. A third led to `29fa435741` (2026-12-23), which also proves loops over a
constant tuple, `.join()`, `*`, and conditional expressions. This widens the
shapes the proof knows, not the rule: every value that reaches the SQL must
still be a constant in the file. The panel did not vote again. The security and
decision-rigor review axes read this text on the final branch.

### Deferred

- Class attributes and constants imported from another file stay blocked. The
  proof reads one file.
- `.agents/governance/GOTCHAS.md` allows listed `nosemgrep` lines while this ADR
  rejects inline suppressions. That difference predates this amendment.
