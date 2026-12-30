# Decision: find owner corrections with a judge, and class an eval case on ten runs

## Question

Issue #8207: how does a correction that the owner repeats across sessions become an eval case?

## Conventional answer

Use the cue list in skillopt `mine_sessions.py rank` to find corrections. Then screen a new case
with 3 runs in each arm (`evals/README.md`, rule 6 for a new case set), and read its class from
those runs. Rule 6 calls its result a proxy. It does not say how many runs a class needs.

## What I measured (2026-12-29)

- The cue list matched 0 of the 22 messages the owner typed from 2026-12-26 to 2026-12-29. A judge
  that read the same messages, with no hint, labeled 4 as corrections. One repeated in 2 sessions.
- The first case, `evals/corrections/subscription-missing-runs`, read 3 of 3 passes with the plugin
  and 1 of 3 without it. At a 0.75 threshold that reads as a discriminator. Rule 6 itself would
  drop the case, because one run without the plugin passed. Ten more runs in each arm, same case
  and model, made it 6 of 13 against 6 of 13. That is a both-fail.
- A fresh pass with corrected graders gave 6 of 10 against 5 of 10: both-fail again. Two more
  passes, each after the review changed the graders, gave 7 of 10 against 7 of 10, and 6 of 10
  against 7 of 10: both-fail each time.

## Decision

- `scripts/friction_judge/corrections.py` finds the typed messages and counts. A judge agent labels
  them. No cue list decides.
- `scripts/validation/check_correction_cases.py` refuses a class from fewer than 10 runs in an arm.
- Correction cases live in `evals/corrections/`, which no skill optimizer reads.

## When to revisit

One corpus of 22 messages and one case gave these numbers. A screen of 3 runs can still drop a
case early. It cannot give a case its class.
