# ADR-115 Debate Log 14

## Scope

On 2026-12-16 the architect and critic reviewed the wording of Decision 6
after #8157 restored the Hermes delivery pack. The #8086 fold moves the
CodeQL wrapper inside quality. The exception still covers one lookup.
No pack rule, enforcement code, or ADR status changes in this edit.

## Round 1

| Seat | Vote | Evidence at `940039daa8` |
|---|---|---|
| Architect | Accept | Delivery holds the GitHub reader. Quality holds the wrapper under `security-review`. The local scan reports `SKIPPED` when the wrapper is missing. |
| Critic | Accept | The exception still ends on colocation or a sibling-pack helper. The operator guides describe the local result correctly. |

The critic found an ambiguous reference to line 60. The text now names
`codeql_prestep.py` explicitly. Its `_WRAPPER` uses the local skills directory.
The path matched by `GUARDED_SCRIPT_DIR` in `codeql_scanner_guard.py` is a
diff filter. It does not load the wrapper.

Consensus in round 1. Both seats accepted. The owner decision on the
routing result remains separate under ADR-131.
