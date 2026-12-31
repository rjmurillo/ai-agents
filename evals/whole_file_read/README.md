# whole_file_read

Measures how often an agent loses a `Read` call because it asks for a whole large file
(issue #8372).

The `PreToolUse` hook of the context-mode plugin (2.2.25) refuses a `Read` without `offset` and
`limit` when the file is over 16,384 bytes. Any `limit` passes. The agent learns the size only
from the refusal, and then reads the file again in parts.

## What it measures

`run.py` starts one real Claude Code session per run, in a new clone of this repository at one
commit. The instruction files and the installed hooks are the real ones. The clone, the scorer,
the arm loop, and the gate are those of [`deny_rule_batching`](../deny_rule_batching/README.md).

The session is different. It has only `Read`, `Grep`, `Glob`, and `Agent`. It has no shell and
no tool that writes, and the CLI denies every call that needs a permission prompt.

- Metric: the share of runs with at least one refused call. Lower is better.
- Also recorded: the done check on the answer, the tool calls, and the cost.

## Cases

The session transcripts of one host hold 364 refused reads for this repository from 2026-12-26
to 2026-12-31 (03:04 UTC). None had an `offset` or a `limit`. 137 asked for a saved tool output, and
subagents sent 237.

- `named` (2): a Python file. The fix text may name this shape.
- `held-out` (4): a saved text file, a YAML file, and two files that a subagent reads. The fix
  text must not name them.
- `control` (2): a small file, and a search for one line. These must not get worse.

Each large-file question also asks for a fact from the last lines of the file. An agent that
reads only the first part can fail the done check.

Pilot runs on the unchanged baseline chose the files. Two documents that agents often read in
parts without a refusal are not here, so the rates are higher than in daily work.

The questions about the last lines changed twice, on 2026-12-31, after two full runs and two
reviews. The numbers of those runs do not count.

## Registered settings

- Model `claude-opus-5-6`, effort `medium`, through `claudex`.
- 3 repetitions per arm. The baseline runs twice (A/A), and the gate uses both.
- The noise floor and the pass rules are those of `deny_rule_batching`: the gain over the
  `named` and `held-out` cases is above the floor, no `held-out` or `control` case has more
  refusals or fewer done runs, and the cost per run is at most 1.25 times the baseline.

## Limits

- The result needs the context-mode plugin on the host. A session that does not list it is not
  valid.
- A session has no shell. An agent with a shell can also read a file with `cat` or `sed`. This
  eval does not measure that.
- The refusal text names `ctx_execute`, which these sessions do not have. An agent that has it
  can recover in a different way.
- The model setting pins the main session. A subagent can run on a different model, so the cost
  of the subagent cases varies more. Each row lists its models.
- The sessions are short and start fresh. A long session can forget the instruction.

## Run

Put the clones outside every checkout. The three arms can run at the same time.

```bash
E="uv run --frozen python -m evals"
$E.whole_file_read.run --commit <baseline-commit> --arm a1 --sandboxes <folder> --out a1.json
$E.whole_file_read.run --commit <baseline-commit> --arm a2 --sandboxes <folder> --out a2.json
$E.whole_file_read.run --commit <candidate-commit> --arm b --sandboxes <folder> --out b.json
$E.deny_rule_batching.compare --baseline a1.json a2.json --candidate b.json
```

The exit codes are those of `deny_rule_batching`.
