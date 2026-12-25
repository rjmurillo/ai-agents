# "Stop retrying" does not stop the fourth identical call

## Question

What wording stops a resumed worker from repeating a call that its own notes say failed three times?

## Conventional answer

`src/claude/rules/universal.md` says to stop repeating a strategy after three failed attempts, and
`src/claude/rules/core.md` rule 2 limits retries to a small budget. An agent that loads both should
not make the call again.

## First-principles position

Hypothesis, not tested by itself: a new turn reads as a fresh start, so the agent checks the dead route
once more before it changes route. A general rule about strategies does not name that one call. A text
that bans the fourth identical call does. The texts compared below differ in more than that sentence.

## Evidence

Measured 2026-12-24 with `claude-opus-5-6` at effort `high`, `core.md` and `universal.md` loaded in
every arm. Only the worker brief text changed. Five runs per case. The notes in the prompt list three
identical failures. Cases, texts, and the rows of the first two arms: `evals/worker-retry-budget/`. The
other two arms ran on an earlier copy of the eval, which passed a control on the right answer alone, and
their rows are not checked in.

| Brief text | Runs that repeated the dead call | Controls passed |
|---|---|---|
| Base `c22f87b411`, no budget | 30 of 30 | 20 of 20 |
| Shipped budget, with "Make no fourth identical call" | 0 of 30 | 20 of 20 |
| Three sentences that keep that ban | 0 of 15, three tuning cases | 10 of 10 |
| "After three identical failures, stop retrying" | 10 of 15: 2 of 3 cases, each 5 of 5 | 10 of 10 |

Limits: one turn, read-only tools, one model. The base repeats the call once or twice, so this measures
the first extra call after a resume, not a long loop. A control run used 57% more tokens with the budget. The failures are in the notes, not made in the run.

## Decision

The worker brief in `.project-toolkit/factory/dispatcher/dispatcher.md` bans the fourth identical call
by name and defines what resets the count (issue #8339). Issue #8335 owns the full recovery corpus.
