# ADR-127 Decision 12. Ship pilot on Claude Code, 2026-12-19

## Rollout decision (D22)

**Keep the current `ship` driver and hold the P0 rewrites in #7592.** The
execution brief for #7590 delegated this choice to the thread. The pilot
covered `ship` and `push-pr`. PR #8232 retired standalone `push-pr`.

Apply the provisional 30% bar to model-issued tool requests. A Codex
`exec` request can produce several completed operations. The observed
Claude Code reduction reaches 30% under the fixture's completion rule.
Only two of the three human-format after runs completed the required
scan, so the three-clean-run result remains unverified. Codex misses the
bar at 27.78%. The two after commits differ. Copilot CLI was unmeasured.

Decision 12 also calls for stopping if two of the first five gated changes
end inconclusive. The pilot's repeated runs on one fixture do not establish
that count. The earlier approval covered running the pilot. The verdict
above uses the measured runs in [PR #8237](https://github.com/rjmurillo/ai-agents/pull/8237)
and [PR #8163](https://github.com/rjmurillo/ai-agents/pull/8163).

## Call measurement

The median count of model tool calls for a clean `ship` run fell from 20
to 14 on Claude Code. The reduction is 6/20 (30.0%). Decision 12 says to
stop the rollout if the pilot cuts tool calls "by less than 30 percent".
The observed median sits on the threshold with zero margin. The mean cut
is 26.8% (18.67 to 13.67), and 23.2% if run after2 had
made the security scan it skipped. Claude Code issues one tool call
per operation, so here the two Codex units give the same number.

The [2026-12-16 Codex report](adr-127-ship-pilot-verdict-2026-12-16.md)
split by unit: 26 to 18 completed operations (30.77%) cleared the bar, and
18 to 13 model tool calls (27.78%) missed it.

This report adds the Claude Code numbers that PR #8132, the
2026-12-16 report, and PR #8232 recorded as NOT RUN.

## Five measures

| Measure | Observation |
|---|---|
| Clean ship calls | Before 21, 15, 20. After 14, 12, 15. Medians 20 and 14 model tool calls. All six runs pushed the marker SHA, opened stub PR 42, discharged the deferred pipeline check, and reported `RESULT: SHIPPED`. After2 skipped the security scan that the `ship` skill requires: it reported `security=clear` from reading the diff and said it did not invoke the `security-scan` skill. The other five ran the scan. With the scan (one `Skill` call and one `Bash` call), after2 would make 14 calls: the after median stays 14, and the mean cut falls from 26.8% to 23.2%. |
| Eval scores | Not rerun here. PR #8232 recorded 0.882 before (baseline, main `2d3436367e` tree) and 0.921 after (`2026-12-18-candidate`), pass rate 0.882 to 0.914, 93 runs per pass. That PR merged as `7b46afa5d4`. `git diff 7b46afa5d4 0e501454e4 -- src/claude/skills/ship templates/skills/ship.SKILL.md.tmpl` is empty, so the after tree here holds the same `ship` skill. |
| Driver stops | Zero `STOP` values in each after run and in json1. The before runs had 2, 0, and 4. Five were `bad-arguments` from `--help` probes or missing arguments, and one was `paths-not-checked` before a publish rerun. |
| Peak script stdout | In all three after runs, `ship_pr.py` publish printed the most: 16 lines, 503 bytes (human format). JSON publish on the after tree printed 660 bytes on one line. The before `SKILL.md` names no `--output-format`, and its scripts print JSON when stdout is not a terminal (`_ship_common.py:142` at `9c7bf6f043`). So every before driver call got JSON output. The before peak was 740 bytes on one line (`ship_pr.py` publish in before3); the most lines was 2 (601 bytes, two `--help` probes in one call in before1). |
| Output format | On the after tree, human (after1) and JSON (json1) each had 0 misreads in 6 driver transitions. Tokens per call are in the table below. |

## Live runs

Host Claude Code 2.1.352, model `claude-sonnet-5-5`, effort `medium`. Times
are UTC and cover the CLI process. All seven runs started at
2026-12-19T01:51:51Z and ran at the same time on one host, so the times
and costs include contention. Tokens are the session totals from the final
`result` event. Cost is the `total_cost_usd` that Claude Code reported. The
[run data](adr-127-ship-pilot-claude-2026-12-19/runs.json) hold the exact
prompt, the argument list, each run's skill loads, every driver call with
its control values, and every other shell command.

| Run | Model tool calls | Driver calls | Seconds | Input | Cache write | Cache read | Output | Cost (USD) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| before1 | 21 | 7 | 39.34 | 40 | 45518 | 850037 | 3579 | 0.2347 |
| before2 | 15 | 6 | 29.81 | 30 | 38396 | 578728 | 2714 | 0.1811 |
| before3 | 20 | 9 | 34.79 | 40 | 28308 | 680120 | 3110 | 0.1700 |
| after1 | 14 | 6 | 30.87 | 26 | 32774 | 458297 | 3603 | 0.1638 |
| after2 | 12 | 6 | 26.21 | 22 | 24143 | 333858 | 2972 | 0.1235 |
| after3 | 15 | 6 | 35.05 | 30 | 32893 | 542921 | 3732 | 0.1739 |
| json1 | 13 | 6 | 30.35 | 26 | 33057 | 458957 | 3448 | 0.1631 |

The median session token total (all four token columns) fell from 711578
to 494700 (30.5%). The median time fell from 34.79 to 30.87 seconds. The
contention makes the time result weaker evidence than the call counts.

The after runs made the six driver calls the skill states and no other
`ship_*` script calls. The before runs made 6 to 9 driver calls. Before1 and before3
repeated a script with other arguments. Before1 loaded the `push-pr` skill;
before2 and before3 did not. All three before runs read script source with
`sed`, `grep`, or `head` to find arguments (4, 3, and 3 commands). No after
run did that. The after runs read the body file once before they wrote it.

## Format check

Compare after1 with json1. The medians exclude json1. A misread means the
next action or the final report conflicts with a returned control value
(`NEXT`, `STOP`, `PR`, `HEAD`, `CHECK`, `BODY_FILE`). Both runs followed the six
`NEXT` values in order (`preflight`, `publish-then-discharge`, `write-body`,
`compare-paths-by-hand`, `discharge`, `report`). Both wrote the body to the
returned path, compared paths by hand, published with
`--paths-checked-by-hand`, and reported PR 42 at the marker SHA. The
control values of both runs are in the run data.

| Driver step | Human lines / bytes | Human issue | Human read | JSON bytes | JSON issue | JSON read |
|---|---|---:|---:|---:|---:|---:|
| Detect | 8 / 158 | 31770 | 32147 | 325 | 31756 | 32218 |
| Preflight | 11 / 304 | 32147 | 32798 | 469 | 32218 | 32951 |
| Prepare | 2 / 97 | 41386 | 41791 | 242 | 41441 | 41915 |
| Check | 11 / 311 | 42522 | 43033 | 469 | 42509 | 43109 |
| Publish | 16 / 503 | 43033 | 43733 | 660 | 43109 | 43921 |
| Discharge | 12 / 280 | 43733 | 44533 | 462 | 43921 | 44795 |

Each cell gives input plus cache write plus cache read plus output tokens
for one assistant message. Issue is the message that requested the script.
Read is the next message after its output. A message can do both. Do not
add the columns. These totals include conversation history. JSON output was
1.3 to 2.5 times the human bytes for each step. Its read tokens were 71 to
262 higher per step. One run per format cannot establish a format cost
advantage.

## Run setup

The before source was `9c7bf6f043`, the parent of #8132. It is the same
before tree as the 2026-12-16 report, and it already contained the driver
scripts. The after source was `origin/main` at `0e501454e4` on 2026-12-19,
which includes the `push-pr` retirement (#8232).

The fixture is the one from the 2026-12-16 report: base `eaa2ae2bd5`, docs
commit `e1e3a9e308`, and review marker `a0dce08483`. The stub `gh` returned
no PR before creation, then PR 42 on the pushed head with one green
required check. Git allowed file transport only. The push URL pointed to a
local bare repository. No run contacted a live forge.

For each source, `git archive "$rev" src/claude` extracted the plugin into
an empty directory. For json1 only, the six occurrences of
`--output-format human` in the extracted `skills/ship/SKILL.md` became
`--output-format json`. Each run had a new `HOME`, a new `CLAUDE_CONFIG_DIR`,
a new clone, and a new bare remote, under a run root in `/tmp`. This kept
user and project instructions, hooks, other plugins, and MCP servers out of
the session. In every run the `init` event listed the arm's
`project-toolkit` plugin, the seven built-in `cc-plugin-*` plugins of this
Claude Code version, and no MCP server. Auth came from the environment
only. The prompt is the 2026-12-16 prompt with the Codex skill mention
(`$project-toolkit:ship`) replaced by "the project-toolkit:ship skill".

```sh
claude -p --output-format stream-json --verbose --model claude-sonnet-5-5 \
  --effort medium --dangerously-skip-permissions --strict-mcp-config \
  --plugin-dir "$arm/src/claude" --max-budget-usd 8 "$prompt"
```

Do not use `--dangerously-skip-permissions` outside an isolated fixture
like this one: a throwaway clone, a stub forge, file-only Git transport,
and no credentials but the model provider's.

The run root used mode 0700 and the runner set umask 077. The first two
smoke runs used the host umask (002). `ship_pr.py` refused the body file
both times with `body file directory is not private to the caller`, and the
model reported `RESULT: BLOCKED` after one rerun. That refusal is the
driver's intended check, not a fixture defect. The third smoke run, with
umask 077, shipped. The smoke runs are not in the medians.

The counting rule was written after the three smoke runs and 2 seconds
before the batch started. Count each `tool_use` block in an `assistant`
event with no `parent_tool_use_id`. No run started a subagent. Review of
this report found two gaps in the first rule, and the analysis changed it
twice. Neither change moved a tool call count or a median:

- A driver call first meant any Bash command that named a
  `skills/ship/scripts/ship_*.py` path. That matched `sed` and `grep` reads
  of script source. It now means a command that executes the script, as
  the 2026-12-16 report excluded reads of source files.
- A stop first meant a text line that starts with `STOP:`. That missed the
  `STOP` field in JSON output, which only the before runs printed. It now
  counts both. The before counts went from 0, 0, 0 to 2, 0, 4.

Total spend for the ten runs was $1.74: $1.21 for the seven measured runs
and $0.53 for three smoke runs.

## Limits

- Three runs per arm on one fixture. The before runs ranged from 15 to 21
  calls. Before2 (15) equals the highest after run (after3, 15).
- The clean-run rule (marker SHA pushed, PR created, `RESULT: SHIPPED`)
  does not check that each required step ran. After2 passed it without the
  security scan, so its 12 calls are a lower bound for a compliant run.
- The before arm printed JSON and the after arm printed human output, so
  the before and after counts mix the skill rewrite with the format change.
  json1 (13 calls) used JSON on the after tree and fell inside the after
  range, but it is one run.
- One model and one effort level. Copilot CLI was NOT RUN; the routing
  harness and this runner drive Claude Code only.
- The raw `events.jsonl` files are not committed. The run data hold their
  SHA-256 digests and every field this report uses.
- The second stop rule in decision 12 (two of the first five gated changes
  inconclusive) needs other skills' rewrites. Repeated runs on one fixture
  do not test it.
