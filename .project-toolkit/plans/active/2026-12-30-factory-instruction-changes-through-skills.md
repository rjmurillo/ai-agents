# Execution Plan: Run Factory Instruction Changes Through `skillopt` and `skill-bootstrap`

## Metadata

| Field | Value |
|-------|-------|
| **Status** | In progress |
| **Created** | 2026-12-30 |
| **Owner direction** | Richard, 2026-12-30: study what the factory does when it improves itself, fold that into the two skills, and wire the factory to them. |
| **Repository HEAD at plan time** | `f1ec35d16` (2026-12-30) |
| **Route** | Repo autoplan router (ADR-078). A full-send order has no reader for the interactive premise gate. |

## Step 1: change types in the record

Each type has at least two merged instances, read on 2026-12-30.

| Type id | What the factory changed | Instances |
|---|---|---|
| `ruling-reversal` | A ruling flipped. Text that carried the old ruling had to change everywhere. | #8519 (issue #8514), #8533 |
| `superseded-route` | A route or value stopped being current. Living docs still stated it. | #8516, #8586, #8519 |
| `escalation-path` | A label or hand-off sent work to Richard that June or the factory could close, or that nobody could close. | #8383 (issue #7840), #8630 |
| `failure-rule` | A measured failure led to a new or stricter rule. | #8486 (issues #8339, #8265), #8484 (issue #8338), #8279 (issue #8278) |
| `gate-threshold` | Measured pass rates moved an eval gate, its cases, or its limits. | Tightened: #8483, #8501. Loosened: #8475 |
| `schema-drift` | An audit found a state record or contract that no longer matched its reader. | #8624 (issue #8611), #8571, #8577 |

The reversal in #8519 repaired #8504, which merged text from before the
reversal. That is the failure the propagation sweep must catch.

## Step 2: coverage before this change

| Type | `skillopt` | `skill-bootstrap` |
|---|---|---|
| `ruling-reversal` | No path | No path |
| `superseded-route` | No path | No path |
| `escalation-path` | No path | No path |
| `failure-rule` | In part: the held-out gate, no propagation sweep | In part: friction mining, no change path |
| `gate-threshold` | In part: case authoring, no path for the threshold | No path |
| `schema-drift` | No path | In part: the drift loop checks skills, not state schemas |

## Steps

- [x] 1. Commit eval cases for the new behavior, then run them on the `origin/main` skill text.
- [x] 2. Add `change_record.py` to `skillopt`, with tests. It reads a change record, sweeps the repository for retired text, and exits 0 only when nothing is open.
- [x] 3. Add the per-type path to `skillopt` and the mining path to `skill-bootstrap`. Keep both `SKILL.md` files inside their size limits.
- [x] 4. Run the cases and the existing corpora on the new text. Put the result under `evals/reports/`.
- [x] 5. Name the two skills as the route in the factory documents. Add tests.
- [x] 6. Review, then open the PR (#8668). It merges only at the exact head SHA that passed.

## Decisions

| Decision | Kind | Reason |
|---|---|---|
| One checker script, not prose alone | Taste | #8504 shipped stale text while the prose rule to sweep already existed. A program can compute the sweep. |
| The checker records the verification command and never runs it | Mechanical | Running a command from a data file is code execution with no need. |
| `skillopt` owns the change, `skill-bootstrap` owns finding the type | Mechanical | It follows the boundary each skill already states. |
| New eval cases go in `train` | Mechanical | One author wrote the cases and the text, so the cases are exposed. |
| No change to `blueprint.yaml`, `gate.md`, `live-check.md`, `record.md`, `intake.md`, or `ship.md` | Sovereignty | Those carry live loop rules that wait on Richard. |

## Not in scope

- The live loop rules in the last row above.
- A change to `protected_paths` in the improvement loop.
