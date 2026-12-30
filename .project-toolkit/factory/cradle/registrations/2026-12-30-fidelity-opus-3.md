# Registration: fidelity of the `claude-opus-5-6` worker copy, third group

Registered on 2026-12-30, before the first counted run. Do not change this file after a
counted run. A change needs a new registration and new runs.

## Why there is a third group

The [first group](2026-12-29-fidelity-opus.md) stopped after 6 started runs. The
[second group](2026-12-29-fidelity-opus-2.md) stopped after 20 of 64 started runs (2026-12-30).
In its run 20 the worker ran `claude plugin eval` to test its own change. That starts more
Claude Code processes. The Cradle took their tool calls for lost calls of the worker, so the
run became an `infrastructure_error`. The host and the gateway had no fault, so the rule
allowed no replacement, and the group could not get a verdict. No run of the two groups
counts here. The report names them.

The code changed in one way: a record marks the calls of such a process as `nested`, and
`fidelity` leaves them out. The Forge counts such a process as a session of its own. The spend
of a run still includes them. No limit changed. Before this change I read the status, the
cost, and the token counts of the runs of the second group, and the tool calls of runs 01 to
06 and of run 20. I did not run `fidelity` on any run of the two groups.

## Question

Does a Cradle copy of `claude-opus-5-6` at high effort behave like the live workers that
the Forge baseline describes?

## Runs

- 64 runs of 41 distinct tasks. Each task is one closed issue at the parent of its fix.
  The other 23 runs repeat the first 23 tasks. So this group is less varied than 64 live
  sessions.
- The schedule is [2026-12-30-fidelity-opus-3.json](2026-12-30-fidelity-opus-3.json).
  Python's `random.Random(8209)` made the order, the same as in the two earlier groups. The
  `attempt` numbers are 21 and 22, so no run shares its name with an earlier run.
  The runs start in that order.
- One arm, `baseline`, with no setting. Harness 2.1.358, from one private copy. The runner,
  the scenarios, and the brief are those of commit
  `d4883d4dba55bf973e9ffbf03e76d7d1ec58bc74` (2026-12-30). The scenarios and the text of the
  brief are the same as in the second group.
- Each run has the same limits: 40 USD, 14400 seconds, 1500 calls. They are far above the
  use of the two timing pilots (3.84 USD, 39 minutes, 32 calls at most, 2026-12-29).
- No pilot and no run of issue #8209's queue counts here.

## Verdict

`python -m scripts.cradle fidelity <all counted records>` gives the verdict with the limits
in the code: tool mix distance at most 0.25, each rate within 0.05, output ratio from 0.67
to 1.5, 30 sessions in each half, and the same checks between the two halves. No limit
changes, whatever the result is.

Expectation before the runs: the copy fails on the tool mix. Live workers have two MCP
servers that a copy does not have, and the first 10 completed runs used Bash for
0.85 to 0.99 of their calls (2026-12-29). The live share is 0.47.

## Runs that do not complete

- A replacement is allowed only when the host or the gateway broke the run: no record, a
  lost sandbox, a full disk, a gateway that gave no answer, or a usage limit that ended the
  run. The replacement runs the same task at the end of the schedule with the next attempt
  number.
- The first record stays, and the report names it and the reason.
- A run that the worker ended badly is not replaced. A run that the code does not count for
  another reason is not replaced either, although the group is then not gradeable.
- One known gap can still end the group: when the model answers a request for a compaction
  summary with a tool call, Claude Code drops that reply, and the run becomes an
  `infrastructure_error`. It showed only in a scripted test, in none of the 37 runs so far
  (2026-12-30). Such a run is not replaced.
- After 6 replacements the group stops, and the report says so.
- When the provider refuses a call for a usage limit, no new run starts until the reset.

## Also reported, with no pass rule

- The tool mix distance without the `mcp__*` calls of the live workers. It shows how much of
  the distance the missing servers can explain. It is not a second verdict.
- How many runs the tests of the real fix accept, for each run and each task.
- The grade of the live worker's first pull request commit for the tasks where a
  `claude-opus-5-6` worker made the fix, beside the grades of the copy. Those workers wrote
  the grading tests themselves, so this comparison favors them.
