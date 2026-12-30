# Registration: fidelity of the `claude-opus-5-6` worker copy, second group

Registered on 2026-12-29, before the first counted run. Do not change this file after a
counted run. A change needs a new registration and new runs.

## Why there is a second group

The [first group](2026-12-29-fidelity-opus.md) could not get a verdict after its third run. In
that run the worker started a reviewer subagent on `claude-sonnet-5-6`, and the code then did
not count the run. The fourth run used a helper on `claude-haiku-5-5`. The rules of this
repository tell workers to start such subagents. So the first group stopped after 6 started
runs, and none of them counts here. The report names them.

The code changed in one way: a record now names the model of each tool call, and `fidelity`
counts the replies and calls of `claude-opus-5-6` only. The Forge counts live sessions that
way. No limit changed. Before this change I read the status, the cost, and the token counts of
the first 5 runs, and the tool calls of the third run (27 Bash of 37 calls). I did not run
`fidelity` on any of them.

## Question

Does a Cradle copy of `claude-opus-5-6` at high effort behave like the live workers that
the Forge baseline describes?

## Runs

- 64 runs of 41 distinct tasks. Each task is one closed issue at the parent of its fix.
  The other 23 runs repeat the first 23 tasks. So this group is less varied than 64 live
  sessions.
- The schedule is [2026-12-29-fidelity-opus-2.json](2026-12-29-fidelity-opus-2.json).
  Python's `random.Random(8209)` made the order, the same as in the first group. The
  `attempt` numbers are 11 and 12, so no run shares its name with a run of the first group.
  The runs start in that order.
- One arm, `baseline`, with no setting. Harness 2.1.358, from one private copy. The runner,
  the scenarios, and the brief are those of commit
  `6865e267c2d64a5984643974410bd5fb109fe786` (2026-12-29).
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
  lost sandbox, a full disk, a gateway that gave no answer, or a usage limit that ended the
  run. The replacement runs the same task at the end of the schedule with the next attempt
  number.
- The first record stays, and the report names it and the reason.
- A run that the worker ended badly is not replaced. A run that the code does not count for
  another reason is not replaced either, although the group is then not gradeable.
- After 6 replacements the group stops, and the report says so.
- When the provider refuses a call for a usage limit, no new run starts until the reset.

## Also reported, with no pass rule

- The tool mix distance without the `mcp__*` calls of the live workers. It shows how much of
  the distance the missing servers can explain. It is not a second verdict.
- How many runs the tests of the real fix accept, for each run and each task.
- The grade of the live worker's first pull request commit for the tasks where a
  `claude-opus-5-6` worker made the fix, beside the grades of the copy. Those workers wrote
  the grading tests themselves, so this comparison favors them.
