# Registration: fidelity of the `claude-opus-5-6` worker copy, fifth registration

Registered on 2026-12-30, before the first counted run. Do not change this file after a
counted run. A change needs a new registration and new runs.

## Why there is a fifth registration

The [fourth registration](2026-12-30-fidelity-opus-4.md) has no run. The checks of its pull
request found `scripts/cradle/proxy.py` longer than 500 lines and six style findings. The
repair moved the reader of a reply to `scripts/cradle/reply.py` and two groups of tests to
files of their own. It changes no behavior, but it changes the code that a run uses, so this
file replaces the fourth. The tasks, their order, the brief, all limits, and the pass rule
are the same. The text below is that of the fourth registration with the new commit.

## Why there was a fourth registration

The [first group](2026-12-29-fidelity-opus.md) stopped after 6 started runs. The
[second group](2026-12-29-fidelity-opus-2.md) stopped after 20 of 64 started runs (2026-12-30).
In each, one legitimate action of a worker looked like a fault of the host, and the rule then
allows no replacement. No run of the two groups counts here. The report names them.

The [third registration](2026-12-30-fidelity-opus-3.md) has no run. Before its first run I
played 37 scripted worker actions through the real harness and the real sandbox, with a
scripted gateway and no paid call (2026-12-30). Four of them still gave an
`infrastructure_error` with no fault of the host:

- A stopped subagent whose reply was still open when the run ended.
- A workflow. The stream of the worker does not show what its agents do.
- A tool call as the answer to a request for a compaction summary.
- A script that calls the API itself and gets a tool call.

The code now handles each of them. The log keeps a tool call before the worker gets it. The
record names each call that the stream lacks in `unseen_calls`, and `fidelity` counts them
only when the stream shows a workflow. A call with no session id is `nested`. No limit, no
task, and no check of the verdict changed.

None of the four was in the 37 paid runs so far (2026-12-30). For this check I counted such
actions in the records of these runs. The third registration says what I read before. I did
not run `fidelity` on any run of the two groups.

## Question

Does a Cradle copy of `claude-opus-5-6` at high effort behave like the live workers that
the Forge baseline describes?

## Runs

- 64 runs of 41 distinct tasks. Each task is one closed issue at the parent of its fix.
  The other 23 runs repeat the first 23 tasks. So this group is less varied than 64 live
  sessions.
- The schedule is [2026-12-30-fidelity-opus-5.json](2026-12-30-fidelity-opus-5.json).
  Python's `random.Random(8209)` made the order, the same as in the earlier groups. The
  `attempt` numbers are 21 and 22, so no run shares its name with an earlier run.
  The runs start in that order.
- One arm, `baseline`, with no setting. Harness 2.1.358, from one private copy. The runner,
  the scenarios, and the brief are those of commit
  `8c8d68c2091b3ec9f961aab06dec7c649df59fd3` (2026-12-30). The scenarios and the text of the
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
- These actions of a worker can still end the group, and no rule replaces such a run: it
  kills its own harness by process number (the harness refuses a `pkill` that matches it), it
  sends more than 8 MB in one model call, or it writes more than 256 MB of output. A call that
  the API refuses for its content can end the group too. The 37 paid runs had no refused call
  and no such end (2026-12-30).
- After 6 replacements the group stops, and the report says so.
- When the provider refuses a call for a usage limit, no new run starts until the reset.

## Also reported, with no pass rule

- How many calls of each run are `nested` or in `unseen_calls`.
- The tool mix distance without the `mcp__*` calls of the live workers. It shows how much of
  the distance the missing servers can explain. It is not a second verdict.
- How many runs the tests of the real fix accept, for each run and each task.
- The grade of the live worker's first pull request commit for the tasks where a
  `claude-opus-5-6` worker made the fix, beside the grades of the copy. Those workers wrote
  the grading tests themselves, so this comparison favors them.
