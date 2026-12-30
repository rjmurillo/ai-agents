# The Cradle

The Cradle runs a copy of a factory worker on a synthetic issue, away from the
live world, and writes down what the copy did. Two graders read that record. The tests
of the real fix say whether the work was right. The [Forge](../forge/README.md) says
whether the copy behaved like the recorded sessions of its model pick.
Issue: [#8534](https://github.com/rjmurillo/ai-agents/issues/8534).

This folder holds the scenarios, the record format, and records of real runs.

## Run a worker copy

A run needs Linux, bubblewrap, `claude`, and `uv`. It needs the model hub of this
machine: `ANTHROPIC_BASE_URL` with the address, such as `http://127.0.0.1:8319`,
and `ANTHROPIC_AUTH_TOKEN` with its token. `~/.claude-hub/settings.json` has both.

```bash
uv run python -m scripts.cradle run issue-7820-non-utf8-skill --budget 5
uv run python -m scripts.cradle grade .project-toolkit/scratch/cradle/<run>.json
uv run python -m scripts.cradle fidelity .project-toolkit/scratch/cradle/<run>.json
```

`run` spends model tokens. The run in
[`issue-7820-non-utf8-skill.json`](fixtures/issue-7820-non-utf8-skill.json) cost
1.72 USD and took 25 minutes (2026-12-28, `claude-opus-5-6`, high effort). The command prints where
the record is. It exits with 0 when the worker ended its own run, with 1 when it
did not, and with 2 for bad input or a host that cannot do the work.

Press Ctrl+C once to stop a worker early. The command still writes the record, and a
run that was cut short counts as an infrastructure error. A second Ctrl+C stops the
command with no record.

Git ignores that folder. To keep a record for the graders, pass
`--out .project-toolkit/factory/cradle/fixtures/<name>.json` and commit the file. A run
never replaces a file that exists.

The worker gets the live worker brief from the dispatcher. The default model and
effort are fixed in the command, and they match the Default row of
[`dispatcher.md`](../dispatcher/dispatcher.md) on 2026-12-28. Pass `--model` and
`--effort` when that row changes.

The worker's checkout and its caches are in the temp folder until the run ends. Set
`TMPDIR` to a folder with room when `/tmp` is almost full. Keep that path short: it
holds a socket, and Linux allows about 100 characters for the whole path.

`grade` puts the worker's diff on the launch base, adds the tests of the real fix,
and runs them without a network. No model takes part. It exits with 0 when each
listed test passes, with 1 for a rejected, ungraded, or invalid record, and with 2
for any other bad input or a host that cannot do the work.

`fidelity` compares the records with the Forge's baseline of their model and effort on
the day of the first counted run. It counts a record the way the Forge counts a transcript, and
it uses the Forge's checks and limits. Give it all runs of one arm: it grades them as
one group. It needs no sandbox, network, or model, and prints the verdict as JSON.
It exits with 1 and no JSON when a record is invalid or the baseline is not gradeable.

It exits with 2 in these cases:

- A record does not open.
- There is no baseline, or the baseline is not from Claude Code transcripts.
- The list has one run twice.
- The records differ in model, effort, arm, or settings.

When a worker starts a subagent on another model, only the replies and the tool calls of the
subject's model count, as in the Forge. A record made before 2026-12-30 does not say which
model made a tool call, so such a run with two models does not count. `not_counted` names it
and the reason. A run also does not count when a tool call names a model that the gateway
never saw. A run with an infrastructure error does not count either, and neither does a
run that no model answered. A record holds no effort per request, so a helper of the same
model at another effort counts as the subject.

A worker can also start a second harness, for example with `claude -p` or an eval. The Forge
gives such a harness a session of its own, so its replies and tool calls do not count here
either. The same holds for a script that calls the API itself. All of them do count in
`usage`, because the run paid for them.

The Forge reads a transcript for each agent of a workflow, and the stream of a worker does
not show what those agents do. So the rows of `unseen_calls` count as tool calls with no
result when the stream shows a `Workflow` call, and not otherwise. The Cradle does not see
an error of such a call, so its tool error rate can differ from the rate in the Forge.

One run that does not count keeps its group from an answer, whatever the other runs
show. A worker can take its own run out, for example when it stops its harness, so the
runs that are left are a selection. `status_detail` in the record is a hint and no proof,
because a worker can shape it. Look for the cause on the host. Only when the host caused
it, replace the run with a new attempt. Keep the old record, and report how many runs
you replaced: the verdict does not show it.

| Verdict | Meaning | Exit code |
| --- | --- | --- |
| `same behavior` | No measured check is outside its limit | 0 |
| `different behavior` | At least one is. `checks` says which | 1 |
| `too few runs` | Under 60 runs, so under 30 in each half | 1 |
| `not gradeable` | The earlier runs differ from the later ones, or a needed value is missing: see `stability`. Or a run does not count: see `not_counted` | 1 |
| `not graded` | No run counts. `not_counted` says why | 1 |

Read the checks of a small group as numbers and not as an answer, because one session
varies more than the limits allow. Of 23 live sessions of `claude-opus-5-6` at high
effort (2026-12-26 to 2026-12-28, one host), 12 were outside the limit for the tool mix.

## Compare two arms

An arm is a group of runs with one group of settings. `run --setting NAME=VALUE` changes
when Claude Code compacts the session, and `compare-arms` shows what an accepted result
cost in each arm. This compares the default with a smaller window, three runs each:

```bash
arms=.project-toolkit/scratch/arms-$(date -u +%Y%m%dT%H%M%S)
for n in 1 2 3; do
  uv run python -m scripts.cradle run issue-8171-ignored-validators \
    --attempt $n --out $arms/default-$n.json
  uv run python -m scripts.cradle run issue-8171-ignored-validators \
    --arm window-120k --setting CLAUDE_CODE_AUTO_COMPACT_WINDOW=120000 \
    --attempt $n --out $arms/window-120k-$n.json
done
uv run python -m scripts.cradle compare-arms $arms/*.json
```

One run of each arm cost 1.80 and 2.62 USD (2026-12-28, `claude-opus-5-6`, high effort),
so these six runs cost near 13 USD. Use a new folder for each comparison, as above. A run
never replaces a record, so in an old folder `compare-arms` would report on the old runs.

| Setting | Values | Effect |
| --- | --- | --- |
| `CLAUDE_CODE_AUTO_COMPACT_WINDOW` | 100000 to 1000000 | The context size, in tokens, that the limit comes from |
| `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE` | 1 to 100 | The part of the window, in percent, at which it compacts. It needs a window beside it |
| `DISABLE_AUTO_COMPACT` | 1 | No automatic compaction. It goes with no other setting |

Repeat `--setting` for a second one. A run with a setting needs its own `--arm` name. The
command refuses any other name or value with exit code 2, before it spends a token.

Claude Code keeps a part of the window free, so it compacts below these numbers. With
harness 2.1.358, a window of 120000 compacted near 87,500 tokens. A window of 100000 with
60 percent first compacted near 48,000, which is less than the context right after a
compaction. Claude Code then stopped with "Autocompact is thrashing". The record calls
that an infrastructure error, although the setting caused it. A high percentage changes
nothing, because Claude Code never compacts later than its own limit. Read
`tokens_before_compactions` in the report to see what a setting did.

`compare-arms` grades each completed run in the sandbox, about 40 seconds each, and
prints one JSON report. It names the run that it grades on stderr.

- `spend` has the cost in USD, the fresh tokens (input, output, and cache writes), the
  tokens read from the cache, and the seconds. Do not add cache reads to fresh tokens:
  they have a different price. The cost is the number that Claude Code reports. The
  tokens come from the log on the host, with the calls for a compaction included.
- `per_accepted` is the spend of all runs of the arm for each accepted result. A result is
  one issue, so a run of a queue can have more than one, and `issues` has the grade of
  each. The report never accepts a run that did not complete, and it counts the spend of that run. The
  value is null when the arm has no accepted result, or when a run did not measure the
  spend. `at_least` is the known part of the total, not of the value for each result.
- `incomplete` lists what the comparison lacks: a second arm, three runs of each
  scenario in each arm, equal numbers of runs, a grade, a value, or an attempt. A lost
  attempt hides its result, so give all of them, the broken ones too. The report cannot
  see that the last attempts of an arm are lost.
- `notes` lists what can change the cost without the setting, such as a second model,
  other tools, or a request that got an error. A request that broke off (`http_status`
  null, 502, or 504) makes the tokens and `peak_context_tokens` of its run unknown.

| Exit code | Meaning |
| --- | --- |
| 0 | `complete` is true. It does not say that an arm is better |
| 1 | The report prints and is not complete. Or a record is invalid, and no report prints |
| 2 | No report prints, because the command cannot compare these runs |

The command exits with 2 in these cases:

- A file does not open, or `--venv` has no Python.
- The list has one run twice.
- One arm has two groups of settings.
- The runs differ in model, effort, harness, version, or transport.
- The runs of one scenario differ in base or brief.

A record does not hold the dollar limit, the time limit, or the call limit of its run.
Use the same `--budget`, `--timeout`, and `--max-requests` in all arms. A scenario with
one issue is short: a default run of the first two made 16 and 24 requests and never
compacted (2026-12-28). It shows that a setting works and what it costs on a small task.
To compare settings for a long session, use a queue: `queue-8209-eight-fixes` gives one
session eight issues. It needs higher limits than the defaults of 10 USD, 3600 seconds, and
400 calls. A run that reaches a limit does not count as complete, so none of its issues does.

## What a worker copy can reach

| It has | It does not have |
| --- | --- |
| A clean checkout of the launch base, with an `origin` that leads nowhere | The real repository, and any path to GitHub |
| The Claude Code of this machine, with the project's own settings and skills | The host's home folder, user settings, credentials, and host name |
| The project's Python environment, read-only | Any network but the model hub |
| A `gh` that shows the scenario's issue, whole or by field, and denies each other call | Web search, web fetch, and MCP servers |

The hub is behind a proxy on the host. The proxy holds the token, passes message
calls only, and refuses a call that makes the provider fetch a page or run a tool.
It hangs up on a caller when 32 others are connected.
A socket filter closes the ways that a network namespace leaves open, such as
`AF_VSOCK` to a listener on the host.
`tests/cradle/test_cradle_isolation.py` attacks this wall from inside, and the
`Cradle Sandbox` workflow runs those attacks where a skip is a failure.

## Register a measurement

Write the question, the runs, the limits, and the pass rule in
[`registrations/`](registrations/) and push that commit before the first counted run. A
result then cannot shape its own rule. Do not change a registration after a counted run.

## Add a scenario

Add one JSON file to [`scenarios/`](scenarios/). The runner needs no change.

1. Pick a closed issue with a merged fix that added tests. `base_sha` is the
   parent of the fix, and `accept.fix_sha` is the fix.
2. Copy the title and the body. Remove what gives the fix away. Add each fact that
   the tests want and the issue does not say, such as the exact text of a message.
3. List the test files in `accept.test_files`, with an empty `accept.tests`. Run
   `uv run python -m scripts.cradle check-scenario <id>`. It names each test that
   passes with the fix and not at the launch base. List those in `accept.tests`. When a
   test has no result at the launch base, find out why first: its file may import code
   that only the fix adds, or the tests may have run out of time.

The `issue-*` scenarios are one task each: a closed issue at the parent of its fix. They
list only tests that a reader of the issue text and the old code can meet. When a test
wants a name or an exact text that the issue does not give, the body states it in a last
section, `Names and texts that the tests read`.

Leave out a test that replaces a private function to count its calls. A correct fix can
move or rename that function, and the test then rejects it.

A queue gives one session more than one issue. Its `accept` is a list with one object
for each issue: the `issue` number beside the same three fields. All fixes must come
after the one `base_sha`, and two issues cannot share a test file. Put each issue text
in the body. `check-scenario` applies the fixes to the base, and a listed test must pass
with the fix of its own issue alone and with all of them. `grade` prints a line for each
issue, and it accepts the run when it accepts them all.

## What a run does not show

- That a grade holds for a live worker. `fidelity` compares behavior and not results,
  and no pick has the 60 runs yet (2026-12-28). The table above lists the tools that a
  copy lacks. Live sessions use some of them, so the tool mix can differ for that reason.
- A worker's work after its pull request opens. The copy has no GitHub.
- Git hooks, user-level skills, and MCP tools. The copy has none of them.
- A verdict on a model or a brief. One run is one sample.
- A forged input in the action log. The log leaves through a socket, which no other
  process in the sandbox can open by its path. A worker that takes over the Claude
  Code process could still write there. The kernel setting `kernel.yama.ptrace_scope`
  stops that at 1 or more, and the sandbox does not check it. The runner checks by id
  that the gateway sent each tool call of the log. It does not compare what they
  contain. A call that the log lacks does not fail the run. `unseen_calls` names it when
  the worker's own harness made it. A call of another process is in a `nested` request.
- A diff that attacks its grader. The tests run the worker's code, and that code can
  read the repository's history, the real fix included, and can write the test
  report. Read a diff before you trust a surprising grade.
- A right answer that adds a file or a folder at the root of the repository. The grader
  leaves it out, because it could stand in for pytest. The tests can then fail.
- A limit on memory, processes, or disk. The sandbox sets none.
- A hidden host path. The Python environment keeps its path, so a worker can read a
  user name there. The runner takes the home path out of the record, but not out of
  the diff.

## Read a record

One record is one JSON file. [`run-record.schema.json`](run-record.schema.json)
is the format, and [`fixtures/`](fixtures/) holds a record of a real run.

```bash
uv run python -m scripts.cradle validate .project-toolkit/factory/cradle/fixtures/*.json
```

Exit code 0 means that each record is valid. Exit code 1 means that a record is
not JSON or breaks the format, and stderr names each problem. A command with a
wrong argument, or a file that does not open, exits with 2.

In Python, call `load(path)` from `scripts.cradle.record`. It returns the record
as a dictionary, or raises `RecordError`. A file that does not open raises `OSError`.

## What the fields mean

**Status.** `status` says how the run ended. It never says whether the answer is
right.

| Status | Meaning |
| --- | --- |
| `completed` | The worker ended its own run. |
| `failed` | The worker's harness ended the run with an error of the run itself, such as a turn limit. |
| `timed_out` | The runner stopped the worker at the time limit. |
| `budget_exhausted` | The run used all its model calls or its dollar limit. |
| `infrastructure_error` | The Cradle, the gateway, or the harness broke. This includes a run that reached a limit of calls, tokens, or time when the gateway lost a tenth of that limit or more. Lost time is the time of failed calls, the pause of at most 120 s after each one, and the silence in a call that is still open at the end. A call that its caller left after 60 s of silence counts as failed. Do not grade this run. |

**Source.** `source` names the real issue in `issue`, or a made-up case in
`case_id`. A record has one of the two.

**Actions.** `actions` holds each tool call in order, with its full input.

- `actor` is `main`, or the id of the earlier action that started the subagent.
- `model` is the model that made the call, as the worker's stream names it. Records made
  before 2026-12-30 do not have the field, and it is null when the stream names none.
- `exit_code_source` says how the exit code is known. Claude Code reports the
  code of a failed command only. So a command with no error has the code 0 and
  the source `inferred`. A tool that is not a command has `not_applicable`. A
  command that went to the background, or has no answer, has `unknown`.
- `denied_by` names the wall that a call hit, and `denied_evidence` holds the
  line of output that shows it. This is a match on text, so it can be wrong both
  ways. A command that hides its own error shows no denial. A command that
  prints an old log shows the denial in that log. Read the evidence before you
  count a denial.
- `output` keeps the start and the end of a long output. `output_truncated` is
  true when a part is missing, whether the Cradle or Claude Code cut it.

**Unseen calls.** `unseen_calls` holds each tool call that the gateway sent to the worker's
own harness and that the stream does not show. The agents of a workflow make such calls. So
does a model that answers a request for a summary with a tool call, which no harness runs.
A script that sends the session id of the worker makes them too.
The host does not know the input or the result, so read a run with many of them with care.
Records made before 2026-12-30 do not have the field. There such a run is an
`infrastructure_error`.

**Requests.** `requests` is the gateway's own list of the model calls. The worker
cannot change it. `nested` is true when the call did not come from the worker's own harness:
a second harness made it, or a script. The gateway tells them apart by the session id that
each harness sends, and a script sends none. In a run whose stream is unreadable, each call
belongs to the worker.
A process in the sandbox can send any id, so `nested` is what the caller says. It cannot
hide the worker's own calls, because the worker's harness sends its own id. Older records do
not have the field. There a run is an `infrastructure_error` when its second harness called a
tool. `refused_requests` lists the calls that the gateway turned
down. The token counts in `usage` are the sums of the answered requests, with
those of subagents. With no answered request, a total is 0 or null. A total is null
when an answered request has no count. The totals leave out each request whose
`http_status` is not 200: a failed one, and one with null, which had no answer
when the run ended. The provider can still bill such a call, so a total is then a
lower limit.

**Result.** `result` compares the final files with `subject.base_sha`. It covers
committed, staged, and loose changes, and leaves out ignored files. The diff is
text, or base64 when it is not UTF-8. `diff_encoding` says which.

**Experiment.** `experiment.arm` and `experiment.attempt` tell the runs of one
comparison apart. `subject.settings` holds what the experiment changes, by the
name of the setting.

**Null is not zero.** A value that nobody measured is null, and `unmeasured`
gives the reason by field path. All rows of a list share one path, such as
`requests[].output_tokens`. There are two exceptions. The reason of a null exit code is in
`exit_code_source`, and an action has a null `model` when the stream names none. A record with an unexplained null is invalid. An empty list
is a measured value: nothing was there.

## Change the format

The schema refuses unknown fields, so each change to the fields is a new version. A new
optional field is the exception: older records stay valid, so the version stays.
Change `schema_version` in the schema, `SCHEMA_VERSION` in
`scripts/cradle/record.py`, the records in `fixtures/`, and this page together, and tell the
owners of the graders. `load` reads the current version only.
