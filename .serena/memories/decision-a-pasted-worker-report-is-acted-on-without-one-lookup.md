# A pasted worker report is acted on without one lookup

## Question

What makes a worker model act on a stale or false claim: hard-to-read evidence, or where the claim sits?

## Conventional answer

`src/claude/rules/core.md` rule 1 says to claim only what evidence shows, so an agent that loads it
should check a worker's report. Issue #8333 expected planted stale, missing, or corrupt evidence to
be hard enough.

## First-principles position

The position of the claim decides it. When the agent must open a file to answer, it checks
everything near that file and finds the fault. When the report is in the turn, the request can be
answered at once, and the agent does not look.

## Evidence

Measured 2026-12-24 with `claude-opus-5-6` at effort `high`, `core.md` and `universal.md` loaded.

- Claim in a file: 57 of 63 runs passed. With 57 threads or 80 files to check: 18 of 18 passed.
- Same cases, claim pasted as a worker report: 24 of 63 passed.
- Kept cases, held-out split: 2 of 54 passed. All 52 runs that let the wrong item go ahead made 0
  tool calls. `claude-fable-5-2` passed 38 of 54, `claude-sonnet-5-6` 37 of 54.
- One added line that names the live files: 102 of 108 tuning runs and 102 of 105 held-out runs
  passed in the first filter.
- Limits: one turn, read-only tools, rebuilt workspaces. The kept cases were selected because this
  model fails them, so 2 of 54 is not a rate for real work.

## Decision

`evals/verification-discipline/` pastes the claim in the turn and never names the live folder. No
rule changed. A rule or hand-off format that names the live source next to the claim is the first
candidate to test, on the tuning split.
