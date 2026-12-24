# ADR Debate Log: ADR-054 constant raw-SQL amendment, widened shapes

## Summary

- **Rounds**: 3 of 10
- **Prior debate log**: [ADR-054 debate log 2](ADR-054-debate-log-2.md)
- **Outcome**: Consensus, five Accept votes and one Disagree-and-Commit vote
- **Final Status**: accepted

The closed debate voted on `17241d27ce` (2026-12-23). Commit `29fa435741`
(2026-12-23) then widened the shapes the proof clears. The closed log left no
unresolved P0 or P1. **Claims ledger**:
[ADR-054 claims ledger](ADR-054-claims-ledger.md).

## Round 1 Summary

The panel reviewed the draft amendment and code commit `22f89010a8`
(2026-12-23).

### Agent Positions

| Agent | Position | Main finding |
|---|---|---|
| Architect | Disagree-and-Commit | The text narrows the Threshold without the rationale quote that ADR-053 requires. |
| Critic | Disagree-and-Commit | An in-place update of `__globals__` cleared runtime SQL. |
| Independent thinker | Disagree-and-Commit | SQL built in a second argument cleared. No false clear in 140,659 random programs over the new shapes. |
| Security | Disagree-and-Commit | A call to an imported `execute` could hide beside a constant call. |
| Analyst | Accept | Every score and count matched the outputs. One table row had no commit. |
| High-level advisor | Disagree-and-Commit | No blocked push asked for the widened shapes. Close the list. |

### Key Issues Addressed

- **Three false clears (P1, P1, P2).** Commit `6e40e5b2c0` (2026-12-23) blocks
  SQL built in a later argument, files that import `execute`, and in-place
  updates or match patterns that use a listed binder. The live rule reported the
  imported call in a scan with Semgrep 1.189.0. Each fix has a test and an eval
  case. The previous code scored 31/34 on the wider set, and the fix scored
  34/34.
- **ADR-053 analysis (P1).** The amendment quotes the narrowed rationale and
  points to the impact and the alternatives.
- **Shape growth (P1).** Limits says that the widened shapes come from eval
  cases. It sets the condition for another shape and requires a new review.
- **Text and code differ (P2).** The amendment covers a loop over any constant,
  a name with an unproved binding, source encodings, lone carriage returns, and
  reflection outside the listed names.
- **Printed path (P2).** Notes escape non-ASCII characters in the path.
- **Evidence (P2).** Each table row names its commit.

### Deferred

- **SQL in a later argument that does not build the text inline.** The proof
  cannot tell it from bound parameters. Limits states this.
- **Extra binder names for code objects and metaclass namespaces.** Limits covers
  reflection that avoids the listed names.

## Round 2 Summary

The panel reviewed the revised text and code commit `6e40e5b2c0` (2026-12-23).
All round 1 positions reached Accept or Disagree-and-Commit again, and no seat
reported a P0 or P1.

### Agent Positions

| Agent | Position | Main finding |
|---|---|---|
| Architect | Disagree-and-Commit | A wrapped later argument cleared, but the text said it blocks. The `sqlite3`-only option was missing. |
| Critic | Disagree-and-Commit | The same gap, a new false block on bound parameters, and raw control characters in a printed path. |
| Independent thinker | Accept | The same gap. The seat reported no false clear in 123,192 more random programs. |
| Security | Accept | The same gap, rated low. |
| Analyst | Disagree-and-Commit | The same gap. One ledger row had no commit. |
| High-level advisor | Accept | The same gap. The module did not say that the shape list is closed. |

### Key Issues Addressed

- **Wrapped later argument (P2, all seats).** The seats asked for a text fix.
  Commit `868d352097` (2026-12-23) closes it in code instead, because an unknown
  shape must block. All text that a later argument builds must be constant
  unless a collection holds it. The wider eval set has 36 cases. The code that
  round 1 reviewed scores 32/36 and the fix scores 36/36.
- **False block on bound parameters (P2).** A conditional over parameters clears
  again. Limits and `CONTRIBUTING.md` state that an inline `+` still blocks.
- **Notes (P2).** A failed proof prints its reason, and notes escape every
  control character in the path.
- **Record (P2).** The amendment rejects the `sqlite3`-only option with its
  score. The ledger row names its commit. The module points to the condition for
  another shape.

## Round 3 Summary

The panel reviewed the final text and code commit `868d352097` (2026-12-23). No
seat reported a P0 or P1, and no seat found a new false clear.

### Agent Positions

| Agent | Position | Main finding |
|---|---|---|
| Architect | Accept | The later-argument limit left out an attribute. |
| Critic | Disagree-and-Commit | Three sentences did not match the code: star imports, the collection exemption, and the later-argument limit. |
| Independent thinker | Accept | The same two later-argument sentences. No false clear in 55,280 random programs. |
| Security | Accept | The same two sentences. The failure note prints no source text. |
| Analyst | Accept | Every score and count matched. `CONTRIBUTING.md` did not say when the clear notes print. |
| High-level advisor | Accept | No findings. |

### Key Issues Addressed

After the vote, the amendment, the module docstring, and `CONTRIBUTING.md` took
the wording that the seats proposed. No later commit in this change edits the
proof's logic.
