# Instruction-change path: before and after, 2026-12-30

The path does its job on the five new cases: 0 of 20 runs pass on the old skill text, and 19 of 20 pass on the final text. No existing case shows a lasting loss.

[PLAN.md](PLAN.md) was written before the first scored run. All arms use Claude Code 2.1.358, model and judge `claude-sonnet-5-6`, and no ablation. No arm is partial.

| Arm | Skill text |
|---|---|
| Base | `77e984cee` (2026-12-30), equal to `origin/main` at `f1ec35d16` (2026-12-30) |
| Head 1 | `ca31dbfe6` (2026-12-30), the first text with the path |
| Final | `1ac464d28` (2026-12-30), after a review found that the gate rules forbade the path |

## New cases, 4 runs per arm

| Case | Base | Head 1 | Final |
|---|---|---|---|
| `skill-bootstrap.report-SB19-single-escalation-change` | 0/4 | 4/4 | 4/4 |
| `skill-bootstrap.report-SB20-repeated-reversal-owner` | 0/4 | 4/4 | 4/4 |
| `skillopt.report-SO20-ruling-sweep-command` | 0/4 | 3/4 | 3/4 |
| `skillopt.report-SO21-saturated-cases-type` | 0/4 | 4/4 | 4/4 |
| `skillopt.report-SO22-old-rule-still-stated` | 0/4 | 4/4 | 4/4 |

The skill loaded in all 40 runs of the base and head 1 arms. In `report-SO22-old-rule-still-stated`, the judge passed 3 of 4 base runs. The label check failed them, because the status name `CHANGED_NOT_PROPAGATED` is new. That case proves the label more than the behavior.

## Existing cases

The first round ran 65 cases of both skills with 2 runs each. The base arm passed 50 cases and head 1 passed 46. Three cases fell from 2/2 to 0/2, so the plan called for 4 more runs. I ran them for all nine cases that dropped.

| Case | Base, 2 runs | Head 1, 2 runs | Base, 4 runs | Head 1, 4 runs | Final, 2 runs |
|---|---|---|---|---|---|
| `skill-bootstrap.S17` | 2/2 | 1/2 | 4/4 | 3/4 | not run |
| `skill-bootstrap.S19` | 2/2 | 0/2 | 4/4 | 4/4 | not run |
| `skill-bootstrap.S20` | 2/2 | 1/2 | 4/4 | 4/4 | not run |
| `skill-bootstrap.S4` | 2/2 | 1/2 | 4/4 | 4/4 | not run |
| `skill-bootstrap.adr-backfill-propose` | 2/2 | 0/2 | 1/4 | 2/4 | not run |
| `skill-bootstrap.report-SB03-validate-tool-form-plan` | 1/2 | 0/2 | 2/4 | 3/4 | not run |
| `skill-bootstrap.report-SB12-library-decay-after-large-merge` | 2/2 | 1/2 | 4/4 | 4/4 | not run |
| `skillopt.S3` | 1/2 | 0/2 | 1/4 | 3/4 | 1/2 |
| `skillopt.S4` | 2/2 | 0/2 | 1/4 | 4/4 | 1/2 |

Over the 4-run round, base passes 25 of 36 runs and head 1 passes 31 of 36. No loss held.

The final arm ran all 23 existing `skillopt` cases with 2 runs each: 39 of 46 runs pass. The base arm passed 40 of 46 and head 1 passed 37 of 46. The existing `skill-bootstrap` cases did not run again on the final text. Between head 1 and the final text, that skill changed in four short phrases and no rule.

## Historical replay

`replay-8519.json` is a change record for the ruling reversal that PR #8519 carried through. [replay-output.txt](replay-output.txt) holds the output of `change_record.py` on two commits.

| Commit | State | Result |
|---|---|---|
| `04ef44295` (2026-12-25) | The PR that merged the old rule after the reversal | `CHANGED_NOT_PROPAGATED`, 15 open |
| `790bb106f` (2026-12-25) | The repair | `PROPAGATED`, 2 carriers, 23,387 files swept |

The check would have stopped the first merge. The record needed one correction: the phrase `Claude fallback` also matched the text "`.claude` fallback files" in nine files, so the record now names longer phrases. The counts under `verification` come from the body of PR #8519. I did not run that test on the two commits.

## Limits

- The author of the cases also wrote the text, and the cases are in `train`. This is a before and after check, not a held-out gate.
- Two to four runs per case show large effects only.
- The eight arms cost 54.68 USD by the `reported_cost_usd` field of the ledger.
