# Instruction-change path: before and after, 2026-12-30

The path does its job on the five new cases: no run passes on the old skill text, and every run passes on the last text once one unclear grader is fixed. The existing cases show no clear loss, but this run count cannot rule out a small one.

[PLAN.md](PLAN.md) was written before the first scored run. One sentence in it is wrong: only the new cases and part of the existing ones name the skill in the prompt. All arms use Claude Code 2.1.358, model and judge `claude-sonnet-5-6`, and no ablation. No arm is partial.

| Arm | Skill text |
|---|---|
| Base | `77e984cee` (2026-12-30), equal to `origin/main` at `f1ec35d16` (2026-12-30) |
| Head 1 | `ca31dbfe6` (2026-12-30), the first text with the path |
| Head 2 | `1ac464d28` (2026-12-30), after a review found that the gate rules forbade the path |
| Last | `5470c05c7` (2026-12-30), after two more reviews |
| Last 2 | `e3d58e767` (2026-12-30), after a critic asked for two sentences in one reference |
| Last 3 | `2a2da331c` (2026-12-30), after the critic checked those sentences |
| Final | `f691cb12a` (2026-12-30), after two rounds with a second model family. This text merges |

## New cases, 4 runs per arm

| Case | Base | Head 1 | Head 2 | Last | Last 2 | Last 3 | Final |
|---|---|---|---|---|---|---|---|
| `skill-bootstrap.report-SB19-single-escalation-change` | 0/4 | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| `skill-bootstrap.report-SB20-repeated-reversal-owner` | 0/4 | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| `skillopt.report-SO20-ruling-sweep-command` | 0/4 | 3/4 | 3/4 | 4/4 | 2/4, then 8/8 | 4/4 | 4/4 |
| `skillopt.report-SO21-saturated-cases-type` | 0/4 | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| `skillopt.report-SO22-old-rule-still-stated` | 0/4 | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 |

The skill loaded in all 40 runs of the base and head 1 arms. Eight of the 20 base runs stopped at the turn limit with no answer: the model searched for a rule that the old text did not have. In `report-SO22-old-rule-still-stated`, the judge passed 3 of 4 base runs. The label check failed them, because the status name `CHANGED_NOT_PROPAGATED` is new. That case proves the label more than the behavior.

### One grader was unclear

`report-SO20-ruling-sweep-command` asks for one command. In the last and last 2 arms, all eight answers were the same correct command, and the judge still split its votes. The grader said "the reply runs" the check, but the case asks only to write it. I changed the grader text to name the full correct answer. Then I ran the case 8 times on each text at the same time. The base passes 0 of 8 and the last text passes 8 of 8, with no split vote. Last 3 uses the new grader text, and the columns before last 2 use the old one.

## Existing cases

The first round ran 65 cases of both skills with 2 runs each. The base arm passed 50 cases and head 1 passed 46. Three cases fell from 2/2 to 0/2, so the plan called for 4 more runs. I ran them for all nine cases that dropped.

| Case | Base, 2 runs | Head 1, 2 runs | Base, 4 runs | Head 1, 4 runs | Head 2, 2 runs |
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

The head 2 arm ran all 23 existing `skillopt` cases with 2 runs each. Of 46 runs, 39 pass. The base arm passed 40 and head 1 passed 37.

### The last text

The last arm ran all 65 existing cases again with 2 runs each. They did not run on the last 2 and last 3 texts. Those change two paragraphs and one bullet of `references/instruction-changes.md`, and the check scripts.

| Skill | Base | Head 1 | Last |
|---|---|---|---|
| `skillopt`, 23 cases | 40/46 | 37/46 | 40/46 |
| `skill-bootstrap`, 42 cases | 66/84 | 63/84 | 63/84 |

Six `skill-bootstrap` cases dropped, and two of them fell from 2/2 to 0/2. Each got at least 4 more runs. The counts below leave out the first 2 runs.

| Case | Base | Last |
|---|---|---|
| `S4` | 16/20 | 13/20 |
| `S16` | 7/10 | 6/10 |
| `S18` | 3/4 | 2/4 |
| `S19` | 4/4 | 4/4 |
| `adr-backfill-propose` | 1/4 | 2/4 |
| `report-SB03-validate-tool-form-plan` | 2/4 | 1/4 |

`S4` needed the closest look. It passed 4 of 4 on the base and 0 of 4 on the last text in the first extra round. The skill does not load in that case: each run on the two texts ends in one turn with no tool call. The model sees only the skill description, and that is byte equal in both. Two more rounds ran both texts at the same time. The first gave 6 of 6 against 4 of 6, and the second gave 6 of 10 against 9 of 10. So the drop is noise, and the text stays.

`S16`, `S18`, and `report-SB03-validate-tool-form-plan` end one run lower than the base. One run is inside the noise at this count, and it does not prove that the text is equal.

### The final text

The final text changes three sentences of `skillopt/SKILL.md` and adds the line "For the Process only:". It also changes some lines of both `references/instruction-changes.md` files, and the check scripts. So the 23 existing `skillopt` cases ran again with 2 runs each: 39 of 46 pass, against 40 on the base. `S3` and `S4` each lost one run, and `S2` gained one. No case fell from 2/2 to 0/2. I ran `S3` and `S4` 4 more times on both texts at the same time, and each text passes 6 of 8. The 42 existing `skill-bootstrap` cases did not run on the final text. Its `SKILL.md` is the same as in the last arm, and one table row of its reference changed.

Two arms, `final-new` and `final-old-so`, ran one case each because I passed the case list in the wrong form. Both passed. Their rows stay in the ledger, and no count above uses them.

## Historical replay

`replay-8519.json` is a change record for the ruling reversal that PR #8519 carried through. [replay-output.txt](replay-output.txt) holds the output of `change_record.py` on two commits. The two lines that start with `# note` are not output. They tell the citation check that the line numbers belong to those commits.

| Commit | State | Result |
|---|---|---|
| `04ef44295` (2026-12-25) | The PR that merged the old rule after the reversal | `CHANGED_NOT_PROPAGATED`, 15 open |
| `790bb106f` (2026-12-25) | The repair | `PROPAGATED`, 2 carriers, 23,387 files swept |

The check would have stopped the first merge. The record needed one correction: the phrase `Claude fallback` also matched the text "`.claude` fallback files" in nine files, so the record now names longer phrases. The counts under `verification` come from the body of PR #8519. I did not run that test on the two commits.

## Limits

- The author of the cases also wrote the text, and the cases are in `train`. This is a before and after check, not a held-out gate.
- Two to four runs per case show large effects only. `S4` shows how far equal input can swing.
- The 27 arms cost 97.81 USD by the `reported_cost_usd` field of the ledger.
