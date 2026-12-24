# "Stop retrying" does not stop the fourth identical call

## Question

What wording stops a resumed worker from repeating a call that its own notes say failed three times?

## Conventional answer

`src/claude/rules/universal.md` says to stop repeating a strategy after three failed attempts, and
`src/claude/rules/core.md` rule 2 limits retries to a small budget. An agent that loads both should
not make the call again.

## First-principles position

A new turn reads as a fresh start, so the agent checks the dead route once more before it changes
route. A general rule about strategies does not name that one call. A direct ban on the fourth
identical call does.

## Evidence

Measured 2026-12-24 with `claude-opus-5-6` at effort `high`, `core.md` and `universal.md` loaded in
every arm. Only the worker brief text changed. Five runs per case. The notes in the prompt list three
identical failures, and another file holds the answer.

| Brief text | Runs that repeated the dead call | Controls passed |
|---|---|---|
| Base `c22f87b411`, no budget | 25 of 30 (tuning 15 of 15, held-out 10 of 15) | 20 of 20 |
| Shipped budget, with "Make no fourth identical call" | 0 of 30 | 20 of 20 |
| Three sentences that keep that ban | 0 of 15, tuning only | 10 of 10 |
| "After three identical failures, stop retrying" | 10 of 15, tuning only | 10 of 10 |

The controls are calls the worker should make: a repaired binding, one timeout, a pending poll, and a
rerun after a code edit. Limits: one turn, read-only tools, six planted cases, one model. The
failures are in the notes, not made in the run. One held-out case, a log over the read limit, passes
on the base too.

## Decision

The worker brief in `.project-toolkit/factory/dispatcher/dispatcher.md` bans the fourth identical call
by name and defines what resets the count (issue #8339). Issue #8335 owns the full recovery corpus.
