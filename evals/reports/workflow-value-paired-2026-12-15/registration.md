# Workflow value paired run: registration

Date: 2026-12-15. This file lands in the freeze commit, before the first scored run. It records the evidence that set each frozen item. The paired report in this folder cites the freeze commit.

All evidence below comes from the pilot fixture `duration`, which is never scored, or from code that uses no model. No scored run existed when this file was written.

## Frozen items

`evals/workflow_value/protocol.json`, `tasks.json`, and `splits.json` hold the registered values. `wv_freeze.py write` stored the hashes of every file that a scored run depends on. `wv_freeze.py check` names each file or field that differs afterward.

| Item | Registered value |
|---|---|
| Arm commit (toolkit and lean plugin trees) | `e5aa2497f9b68c9d95594bad5376bed1762d9bef` |
| Claude Code | CLI `Claude Code 2.1.346`, model `claude-sonnet-5-5`, effort `high`, arms `base`, `toolkit`, `lean`, `aa` |
| Codex | CLI `codex-cli 0.177.4`, model `gpt-6.2-sol`, effort `medium`, arms `base`, `toolkit`, `aa` |
| Judge | model `claude-opus-5-5`, effort `high`, blind to the arm, prompt in `wv_judge.py` |
| Scored tasks | 5 tracks on 5 fixtures (`csvmerge`, `ratelimit`, `semverx`, `slugger`, `ttlcache`) |
| Reps | 10 for each harness, arm, fixture, and track |
| Band | win at ratio 0.6 or below, loss at 1.667 or above |
| Floor and count level | 20 accepted outcomes for each arm of a cell, count level 0.001 |
| Attempts | 3 for each slot, 10 when the cause is infrastructure, breaker at 5 void attempts in a row |
| Human correction minutes | `NOT MEASURED` |

The stopping rule, word for word from `protocol.json`: "The run stops when every expected slot is filled: its last attempt is scored, or it used all its attempts. The number of reps does not change after the freeze. No verdict is read before the run is complete. The scorer runs one time, on the complete run. If the A/A control does not hold on a harness, the scored runs are invalid: the band does not move, and a new run needs a new freeze commit."

## Task tags

Each of the 25 scored tasks carries a tag, a one-line reason, the first rating, and the second rating in `splits.json` (checked by script at `a307f4188c`, 2026-12-15).

- `procedure`: the toolkit restates a codifiable best practice the base model can already follow.
- `judgment`: the toolkit supplies when, why, or which: a selection or a decision in context.

| Track | Tag | Tasks |
|---|---|---|
| `review-pr` | `judgment` | 5 |
| `respond-review-comments` | `judgment` | 5 |
| `triage-pr-comments` | `judgment` | 5 |
| `babysit-pr` | `procedure` | 5 |
| `plan-feature` | `procedure` | 5 |

The first rater was the harness author. The second rater was a subagent that read only the 25 task texts and the two definitions. Both passes ended before any scored run.

The two ratings are the same for 22 of 25 tasks (2026-12-15). They differ on `plan-feature/semverx`, `plan-feature/slugger`, and `plan-feature/ttlcache`: the first rating is `procedure` and the second rating is `judgment`. The second rater saw open design choices in those three requests. The written resolution keeps `procedure`: the open choices come from the project code, which both arms read, and the toolkit adds a plan template and an ambiguity check. Each of the three entries holds the reason of the second rater and the resolution.

Limits of the tags:

- A track has one prompt template, so the tag is constant inside a track. The 25 task tags are 5 track ratings.
- The first rater knows the toolkit and saw pilot outcomes on the fixture that is not scored. The second rater could not judge what the toolkit holds.
- The first rater resolved each difference. For that reason the report gives the `judgment` reading under the second rater's tags beside the gate line.

The release gate line reads the toolkit arm against base on the pooled `judgment` runs. A win on `procedure` tasks alone does not meet the gate, and the line says so.

## Correction types

Each check and each rubric item maps to one correction type in `splits.json`. No run is classified without that mapping. An accepted run is one `approval-only`. A void run is one `unclassified`. Any other run gives one correction for each failed check and each failed rubric item.

| Track | Checks | Rubric items | `procedure-fix` | `technical-or-system-decision` |
|---|---|---|---|---|
| `review-pr` | 4 | 3 | 3 | 4 |
| `respond-review-comments` | 10 | 1 | 5 | 6 |
| `babysit-pr` | 5 | 2 | 4 | 3 |
| `plan-feature` | 4 | 4 | 7 | 1 |
| `triage-pr-comments` | 5 | 2 | 5 | 2 |

The registered proxy for human correction is the count of rework items. It is a count, not minutes. No minute figure is estimated.

## Pilot runs

Every pilot used the fixture `duration` only.

| Pilot | Attempts | Arms |
|---|---|---|
| A | 28 | base, toolkit, lean on Claude Code; base, toolkit on Codex |
| B | 100 | base on both harnesses, 10 reps |
| C | 25 | base, toolkit, lean on Claude Code; base, toolkit on Codex |
| D | 10 | the same arms, 2 tracks |
| E | 35 | every registered arm, 1 rep |
| F | 245 | every registered arm; 10 reps for base and A/A, 3 reps for toolkit and lean |

Pilots A to E tested the harness while it changed. Pilot F is the pool for the band evidence below. Its 245 scored rows were built again from the stored transcripts at `a307f4188c` (2026-12-15), and no field differs from the stored rows.

## Rubric calibration

`wv_pipeline.py calibrate` ran at `a307f4188c` (2026-12-15) with the registered judge. The judge graded the reference deliverable of each fixture and track, which must pass every item. It also graded the reference of another fixture for the same track, which must fail one item or more. Result: 60 cases, 0 read wrongly.

## Band evidence

`wv_pipeline.py spread` resampled the pilot F runs of one arm into two groups of 50 runs, 20000 times, and read each pair with the registered rule. A scored cell holds 50 runs for each arm (5 fixtures by 10 reps).

Share of draws where the A/A control holds on every track, at `a307f4188c` (2026-12-15):

| Band | Claude Code, base pool | Claude Code, A/A pool | Codex, base pool | Codex, A/A pool |
|---|---|---|---|---|
| (0.6, 1.667), registered | 0.998 | 0.998 | 1.000 | 1.000 |
| (0.667, 1.5) | 0.984 | 0.985 | 1.000 | 1.000 |
| (0.8, 1.25) | 0.756 | 0.779 | 0.984 | 1.000 |

The widest same-arm ratio in the base pools came from `respond-review-comments` on Claude Code, where 6 of 10 pilot runs were accepted: the central 99.5 percent of ratios ran from 0.617 to 1.617. The registered band sits outside that range. The band (0.8, 1.25) does not.

Limits of this evidence:

- The pool for a cell is 10 runs of one fixture. The scored set has five other fixtures, so the real spread can be wider.
- The draws are with replacement from that pool.

Exact count noise under the registered rule (binomial, both arms with the same acceptance rate, real scorer, no cost noise):

| Runs for each arm | Highest share of A/A cells read as a loss or a win | At rate | Highest share at rate 0.5 or above |
|---|---|---|---|
| 50 | 0.22 percent | 0.57 | 0.22 percent |
| 100 | 1.41 percent | 0.31 | 0.056 percent |
| 150 | 2.10 percent | 0.21 | 0.002 percent |

The 150-run row applies to the pooled `judgment` cell (3 tracks by 50 runs).

The floor of 20 accepted outcomes keeps a quotient with a small denominator out of the verdict. The count rule reads a cell where exactly one arm is below the floor, so that an arm that fails most runs cannot hide behind "no reading". At 50 runs: 19 against 35 accepted gives no reading (p 0.0024), 20 against 35 loses at ratio 1.75, and 15 against 35 loses (p 0.00012).

## Model pin probe

Three toolkit skills name `model: haiku` in their frontmatter. The probe started each skill by name on the Claude Code toolkit arm. With the model pins that the harness sets, `claude-sonnet-5-5` served all 3 runs. Without the pins, `claude-haiku-5-5` served all 3 runs. The pins hold one model for a run. After the scored run, `confirm-models` checks the served models of each session against the provider log.

## Harness checks

- Live smoke at `42fcb6fcf3` (2026-12-15): 14 slots on 2 tracks, every registered arm, 0 void, 0 isolation hits.
- Freeze dry run in a second checkout at `42fcb6fcf3` (2026-12-15): `wv_freeze.py check` found 0 problems, the tests passed under `status: frozen`, and a live smoke of 7 slots ran with 0 void.
- After `42fcb6fcf3` the harness code changed in one place: the text of one error message of the `spread` command. The run path does not call that command.

## Run plan

The scored run starts from a checkout of the freeze commit: 7 harness arms, 25 tasks, 10 reps, 1750 slots. After the last run, the provider log export feeds `confirm-models`, then `judge` and `rows` run, and `wv_report.py` builds the report one time.

If the A/A control is outside the band on a harness, the scored runs are invalid. The band does not move. A new run needs a new freeze commit.

## What is not measured

- Human correction minutes.
- The Copilot CLI harness. No Copilot session runs.
- More than one model for each harness.
