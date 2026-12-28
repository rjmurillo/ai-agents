# The Cradle

The Cradle runs a copy of a factory worker on a synthetic issue, away from the
live world, and writes down what the copy did. Fidelity graders read that record.
Issue: [#8534](https://github.com/rjmurillo/ai-agents/issues/8534).

This folder holds the record format and an example. The runner lands in a later
change under the same issue.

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
| `infrastructure_error` | The Cradle, the gateway, or the harness broke. Do not grade this run. |

**Source.** `source` names the real issue in `issue`, or a made-up case in
`case_id`. A record has one of the two.

**Actions.** `actions` holds each tool call in order, with its full input.

- `actor` is `main`, or the id of the earlier action that started the subagent.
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

**Requests.** `requests` is the gateway's own list of the model calls. The worker
cannot change it. `refused_requests` lists the calls that the gateway turned
down. The token counts in `usage` are the sums of the answered requests, with
those of subagents. With no answered request, a total is 0 or null. A total is null
when an answered request has no count.

**Result.** `result` compares the final files with `subject.base_sha`. It covers
committed, staged, and loose changes, and leaves out ignored files. The diff is
text, or base64 when it is not UTF-8. `diff_encoding` says which.

**Experiment.** `experiment.arm` and `experiment.attempt` tell the runs of one
comparison apart. `subject.settings` holds what the experiment changes.

**Null is not zero.** A value that nobody measured is null, and `unmeasured`
gives the reason by field path. All rows of a list share one path, such as
`requests[].output_tokens`. A null exit code is the exception: its reason is in
`exit_code_source`. A record with an unexplained null is invalid. An empty list
is a measured value: nothing was there.

## Change the format

The schema refuses unknown fields, so each change to the fields is a new version.
Change `schema_version` in the schema, `SCHEMA_VERSION` in
`scripts/cradle/record.py`, the records in `fixtures/`, and this page together, and tell the
owners of the graders. `load` reads the current version only.
