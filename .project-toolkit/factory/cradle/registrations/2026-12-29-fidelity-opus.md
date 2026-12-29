# Registration: fidelity of the `claude-opus-5-6` worker copy

Registered on 2026-12-29, before the first counted run. Do not change this file after a
counted run. A change needs a new registration and new runs.

## Question

Does a Cradle copy of `claude-opus-5-6` at high effort behave like the live workers that
the Forge baseline describes?

## Runs

- 64 runs of 41 distinct tasks. Each task is one closed issue at the parent of its fix.
  The other 23 runs repeat the first 23 tasks. So this group is less varied than 64 live
  sessions.
- The schedule is [2026-12-29-fidelity-opus.json](2026-12-29-fidelity-opus.json). Python's
  `random.Random(8209)` made the order. The runs start in that order.
- One arm, `baseline`, with no setting. Harness 2.1.358, from one private copy. The runner, the scenarios, and the
  brief are those of commit `c7350e287436c8a4811d4087ee3d7c25b1002a62` (2026-12-29).
- Each run has the same limits: 40 USD, 14400 seconds, 1500 calls. They are far above the
  use of the two timing pilots (3.84 USD, 39 minutes, 32 calls at most, 2026-12-29).
- No pilot and no run of issue #8209's queue counts here.

## Verdict

`python -m scripts.cradle fidelity <all counted records>` gives the verdict with the limits
in the code: tool mix distance at most 0.25, each rate within 0.05, output ratio from 0.67
to 1.5, 30 sessions in each half, and the same checks between the two halves. No limit
changes, whatever the result is.

Expectation before the runs: the copy fails on the tool mix. Live workers have two MCP
servers that a copy does not have, and the 10 completed runs before this file used Bash for
0.85 to 0.99 of their calls (2026-12-29). The live share is 0.47.

## Runs that do not complete

- A replacement is allowed only when the host or the gateway broke the run: no record, a
  lost sandbox, a full disk, a gateway that gave no answer, or a usage limit that ended the run. The replacement runs the same
  task at the end of the schedule with the next attempt number.
- The first record stays, and the report names it and the reason.
- A run that the worker ended badly is not replaced. A run in which a second model answered
  is not replaced either, although the group is then not gradeable.
- After 6 replacements the group stops, and the report says so.
- When the provider refuses a call for a usage limit, no new run starts until the reset.

## Also reported, with no pass rule

- The tool mix distance without the `mcp__*` calls of the live workers. It shows how much of
  the distance the missing servers can explain. It is not a second verdict.
- How many runs the tests of the real fix accept, for each run and each task.
- The grade of the live worker's first pull request commit for the tasks where a
  `claude-opus-5-6` worker made the fix, beside the grades of the copy. Those workers wrote
  the grading tests themselves, so this comparison favors them.
