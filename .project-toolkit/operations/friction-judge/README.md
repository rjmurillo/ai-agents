# Friction judge

The friction judge scans the factory's run records for friction and files each
finding as a GitHub issue with the `friction` label. It runs one cycle at a time
on a schedule. Code: `scripts/friction_judge/`. Configuration: `config.json`
in this directory. Scorer rubrics: `scorers/`.

## What it reads

| Source | Friction it finds | Class |
|---|---|---|
| Model hub request log (ClickHouse) | Error clusters (quota, auth, upstream status), failovers, token-spend outliers | `model-provider` |
| GitHub Actions on `main` | Workflows that fail on 25 percent or more of default-branch runs | `agent-tool` |
| Agent session transcripts | Tool failures that recur across 3 or more sessions; permission denials | `agent-tool`, `agent-requirements` |
| Scorer verdicts on sampled sessions | Rework, iteration cycles, stage overhead, human steering, re-reads, failed tool calls, flailing | `agent-prior-run`, `agent-tool`, `agent-requirements`, `model-provider` |

Two rules keep designed results and cached context out of the counts:

- The transcript collector and the scorer sample skip eval sessions: a git
  branch that starts with one of `exclude_branch_prefixes`, or a working
  directory that matches one of `exclude_cwd_patterns`. An eval replay that
  stops fail-closed is the designed result, not friction.
- Token counts are fresh tokens: input, output, and cache write. Cache reads do
  not count, because a long session re-reads its cached context on every
  request. The spend floor and the scan cost use the same measure.

The deterministic collectors run first. The scorer rubric then judges a small
sample of sessions, spend outliers first, the way a Warp scorer judges a
completed run: labels map to 0 to 1 scores, `passing_score` sets the
threshold, `sampling_rate` and `max_sessions` bound the cost, `model` names the
judge model, and `self_improvement` stays `false` (the judge proposes no rubric
edits). A verdict below the passing score becomes a finding that carries the
score and the reason.

## State

The judge keeps no state on the host that runs it.

- Configuration and rubrics: this directory.
- Findings: open issues labeled `friction`. Each body carries a
  `<!-- friction-key: ... -->` marker; the judge never files a second issue
  for an open key. The filer creates a missing label. Every title, body, and
  comment loses user home directories (`/home/<user>`, `-home-<user>-`) before
  it reaches GitHub.
- Cycle records: comments on the open issue titled `Friction judge ledger`
  (label `friction-judge`). Each record holds the window, source states, new and
  duplicate issues, the scan cost in tokens, the token-measured friction, and
  the cadence decision. Nobody needs to read it; the judge reads it. The judge
  reads only comments by the ledger issue's author, so a forged comment cannot
  stop the loop or change its cadence. A duplicate the runner names for an issue
  without a key marker stays in the ledger, and later cycles skip that finding
  while the issue stays open.

The sources need these environment variables on the host: `HUB_CLICKHOUSE_URL`
and `HUB_CLICKHOUSE_READER_PASSWORD` (or `HUB_CLICKHOUSE_READER_PASSWORD_FILE`)
for the hub, `CLAUDE_CONFIG_DIR` for transcripts, and an authenticated GitHub
CLI for Actions and issues. A missing variable marks that source unavailable;
it does not fail the cycle.

## Loop rules

- **Cadence.** `cadence.initial_minutes` is the starting interval. Two
  consecutive cycles that file no new issue multiply the interval by
  `backoff_factor`, up to `max_minutes`. A cycle that files a new issue
  restores the initial interval. The judge never files a finding to keep the
  loop busy.
- **Abort.** A cycle aborts when the transcripts and the hub are both
  unavailable (no route to thread records), when Actions and the hub are both
  unavailable (no route to run records), or when the scan cost more tokens
  than the token-measured friction of the prior cycle. When the prior cycle
  measured no friction in tokens, the comparison has no baseline and the
  record says `not_comparable`. On abort the judge files one issue with the
  evidence, the runner disables the schedule, and `scan` refuses to run while
  the last record on the open ledger is an abort.
- **Recovery after an abort.** Fix the cause, close the abort issue, close the
  ledger issue, and enable the schedule again. The judge reads only an open
  ledger, so the next cycle opens a new one and starts a new history: its
  window is `window.first_cycle_hours` and its cadence is the initial value.
  The abort issue and the `scan` refusal both name the ledger issue to close.
- **Scan cost on a host without transcripts.** `record` measures the scan cost
  from this run's own transcript. With no transcript on the host, the record
  stores `scan_tokens: null` and `token_check: scan_cost_unmeasured`, and the
  token rule cannot abort that cycle. Pass `--scan-transcript PATH` when the
  transcript lives elsewhere.

## One cycle

The scheduled runner works in a checkout of `origin/main` and runs:

```bash
RUN=$(mktemp -d)
STARTED=$(date -u +%Y-%m-%dT%H:%M:%SZ)
uv run --frozen python -m scripts.friction_judge scan --run-dir "$RUN"
```

For each row in `$RUN/samples.json`, the runner starts one judge agent on the
row's `model`, gives it only the rubric file and the condensed session file,
and collects the verdict objects into `$RUN/verdicts.json` (a JSON list). Then:

```bash
uv run --frozen python -m scripts.friction_judge ingest --run-dir "$RUN" --verdicts "$RUN/verdicts.json"
uv run --frozen python -m scripts.friction_judge file --run-dir "$RUN" --dry-run
```

The dry run lists `possible_duplicates`: findings whose search terms hit open
issues that carry no `friction-key` marker. The runner reads each hit and
passes `--duplicate KEY=ISSUE` for a true duplicate or `--file-anyway KEY` for
a different problem. A held finding is not filed. Then:

```bash
uv run --frozen python -m scripts.friction_judge file --run-dir "$RUN" [--duplicate KEY=N ...] [--file-anyway KEY ...]
uv run --frozen python -m scripts.friction_judge record --run-dir "$RUN" --scan-started "$STARTED"
```

`record` prints the decision. On `lower_cadence` or `reset_cadence`, the runner
updates the schedule interval to `decision.cadence_minutes`. On `abort`, it
disables the schedule.

## Runtime

Phase 1 runs as a T3 Code scheduled task on the development workstation. The
durable host is an open decision (a container next to the hub, a local AI
workstation, or a small cloud VM). The judge needs only the environment
variables above and network access to the hub and GitHub, so a move changes
where the schedule lives, not the judge. One limit: session transcripts are
files on the machine where the agents run. A host without them reports
`transcripts` unavailable and loses the transcript collector and the scorer
sample, but the hub and Actions still give it a route to thread and run
records, so the cycle does not abort. Its scan cost is unmeasured, as the loop
rules above describe.
