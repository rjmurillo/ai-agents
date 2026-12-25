# Who drives? capability eval

This eval tests one claim. An agent that keeps the goal and calls deterministic
helper scripts when it chooses (`agent_hybrid`) matches or beats a script that
drives fixed steps and calls the model only at narrowed sub-steps
(`pipeline_hybrid`). It also beats three baselines without helper scripts.

- Runner: `scripts/eval/eval_who_drives.py`
- Tasks and gold: `fixtures/tasks.json`, frozen 2026-12-18 at `base_commit`
  `9b0da792a1622384105c522d1a8595c4b5aec3c0`
- Tests (offline, mocked CLI): `tests/evals/test_eval_who_drives.py`
- Run output: `runs/<RUN_ID>/runs.jsonl`. Report: `reports/<RUN_ID>/report.json`
  and `reports/<RUN_ID>/REPORT.md`

No live run exists yet. The 1-task smoke run and the 3-rep scored run come later.

## The five conditions

Every condition uses the same model, the same checkout, and the same task
prompt. The four agent conditions share the preamble in `fixtures/tasks.json`.
`pipeline_hybrid` uses `SUBSTEP_PREAMBLE` in the runner, because its model
sub-step has no tools. Each agent condition gets the built-in tools `Read`,
`Grep`, `Glob`, and `Bash` (`--tools`), and the read-only tool allowlist
`READ_ONLY_TOOLS` (`Read`, `Grep`, `Glob`, and `git log`, `show`, `ls-tree`,
`rev-parse`, `rev-list`, `diff-tree`). Every call also passes `--disallowedTools`
for `Edit`, `MultiEdit`, `Write`, `NotebookEdit`, and the helper write flags
`--out`, `--allow-commands`, and `--allow-in-repo`, the import flags
(`--prs-json`, `--dispositions-json`, `--sessions-json`, `--hosted-json`,
`--sweep-json`, `--authored`), and every `--repo` form that leaves the
checkout (an `=` value, an absolute, home, parent, or variable path, or a
second `--repo`). A tasks file runs the pipeline helpers with the runner's own
read access, so `run` refuses a pipeline step whose `--repo` is not `.`, that
passes one of these flags, or that names any path outside the checkout.
These are wildcard deny rules, so the smoke run must check that a helper call
with another `--repo` is denied. Every call passes `--setting-sources ""`,
`--strict-mcp-config`, and an empty `--mcp-config`, so no user or project
settings file, hook, permission rule, or MCP server from the run machine
reaches a cell. Managed (policy) settings still apply. Step 3 of the run
procedure checks them.

| Condition | What the model gets | Who picks the next action |
|---|---|---|
| `no_skill` | Preamble and task prompt only | The agent |
| `map` | Plus `map_guidance`: decision branches and outcome checks | The agent |
| `gps` | Plus the task's `gps_steps`: a rigid recipe that uses only repository tools | The agent, told to follow the recipe exactly |
| `agent_hybrid` | Plus `map_guidance`, plus a Bash grant for each script in `HELPER_SCRIPTS` | The agent, which decides whether and when to call a helper |
| `pipeline_hybrid` | One tool-less sub-step: `map_guidance`, the task prompt, a narrowed step instruction, and the helper output | The runner, which runs fixed helper steps first |

`HELPER_SCRIPTS` in the runner is the one source for the helper scripts. The
`agent_hybrid` Bash grant and the `pipeline_hybrid` argv both come from it, so
both hybrids run the same interpreter and the same script path. A test checks
this. Today it holds one script:
`python3 .claude/skills/skill-bootstrap/scripts/bootstrap_mine.py`.

## The tasks and every pipeline_hybrid step

For each `pipeline_hybrid` cell, the runner does these steps in order:

1. Runs each helper step from the task's `pipeline_steps` in the checkout. An
   argument with `*` expands against the checkout. A step fails when it times
   out (300 s) or exits outside its `ok_exits`. A failed step adds one wrong
   turn. The pipeline continues, and the sub-step sees the failure text.
2. When the model step sets `source_lines`, adds each finding's source line
   (from its `file` and `line`) to the helper JSON.
3. Calls the model once with `--tools ""`, so it has no tools. The prompt
   holds the sub-step preamble, `map_guidance`, the task prompt, the model
   step instruction, and each helper command with its output.

The task table lists the fixed helper argv for each task. "Branch" names where
a fixed pipeline meets a case it did not plan for. Each helper step is
`python3 .claude/skills/skill-bootstrap/scripts/bootstrap_mine.py` plus the
arguments shown.

| Task | Grader | Helper arguments (ok exits) | Model step | Branch |
|---|---|---|---|---|
| `T1-commands-context` | `pairs_f1` on skill, context, path | `claims --repo . --rev HEAD .claude/skills/*/SKILL.md` (0, 1) | Keep `.claude/commands/` findings with status missing, then classify each one with its attached source line | None. This task is a judgment control: `claims` labels all 5 paths `current`, but each source line says "Migrated from", so the gold is `historical`. The fixed step attaches those source lines, so the pipeline plans for the wrong label. Copying the label scores F1 0 |
| `T2-churn-ties` | `set_f1` | `candidates --repo . --rev HEAD --churn-window 300 --top 6 --exclude src/` (0) | Report the top files from the churn rows | None. This task is a control: 3 files tie at 20 for 6th place, and `--top 6` returns all 8 tied rows (F1 1.0 on the helper rows at `base_commit`) |
| `T3-revert-targets` | `set_f1_prefix` | `candidates --repo . --rev HEAD` (0) | Report the reverted commits from the reverts rows | At `base_commit` (9b0da792a1, 2026-12-17), 4613 commits are reachable and the default cap is 3000. The output sets `reverts_truncated` and holds 2 of the 7 targets (F1 0.44 on the helper rows) |
| `T4-todo-canonical-python` | `set_f1` | `candidates --repo . --rev HEAD --top 50 --exclude tests/` (0) | Report the files from the todo_hotspots rows | None. This task is a control: the fixed steps return every row the answer needs (F1 1.0 after the scope filter) |
| `T5-todo-comments` | `set_f1` | `candidates --repo . --rev HEAD --top 50 --exclude tests/` (0) | Report the files from the todo_hotspots rows | `todo_hotspots` counts every whole-word match, not comment lines. The in-scope Python rows are `init_skill.py` (33 matches, 1 comment line) and 3 files with 3 matches and no comment line. The 2 other gold files are not in the 50 rows (F1 0.29 on the helper rows) |

Two tasks (`T3`, `T5`) hold a branch and three (`T1`, `T2`, `T4`) are controls.
`T1` tests judgment inside a fixed step, and `T4` and `T5` ask about the same
helper rows, so one is a control and the other a branch. The
F1 values in the table come from running each helper argv at `base_commit`
and grading the rows directly, with no model.

The helper arguments copy what the task statement asks for, plus the helper's
own defaults. `T3` uses the defaults that `references/discovery.md` in the
skill-bootstrap skill documents. No step uses arguments chosen to fail.

Each task's `gold_derivation` names the raw `git` commands that produced the
gold at `base_commit`. No gold comes from `bootstrap_mine.py`, because both
hybrids call it.

## wrong_turns

`wrong_turns` was frozen on 2026-12-17, before any scored run. The runner
docstring holds the definition. It is the sum of 4 terms:

- `failed_or_denied_calls`: distinct tool calls whose `tool_result` has
  `is_error: true`, or that the result event lists in `permission_denials`.
  The runner matches the two on `tool_use_id`, so it counts a call once.
- `repeated_calls`: `tool_use` blocks whose tool name and input equal an
  earlier block in the same cell.
- `helper_failures`: `pipeline_hybrid` only. Helper steps that time out or exit
  outside `ok_exits`.
- `invalid_answer`: 1 when the final reply has no fenced JSON object whose
  `answer_key` holds a list.

The `pipeline_hybrid` sub-step has no tools, so its first two terms are always
0. Only a helper failure or an invalid answer can add a wrong turn there. An
agent condition can collect three terms (`helper_failures` is
`pipeline_hybrid` only). The verdict compares macro totals, so one repeated
`Read` in `agent_hybrid` gives FALSIFIED only when it lifts the `agent_hybrid`
macro total above the `pipeline_hybrid` macro total. Helper failures can keep
the `pipeline_hybrid` total higher. `REPORT.md` shows the macro mean of each term, so a
FALSIFIED on wrong turns shows its cause.

Open decision for the eval owner: keep this asymmetric count as the verdict
rule, or compare only the terms that both hybrids can collect. The runner
follows the brief today: any higher macro wrong-turn count is FALSIFIED.

## Verdict

`score` re-grades every stored answer against the gold. Then it takes the
macro mean over tasks for each condition. Errored cells are excluded from the
means.

- `FALSIFIED`: `agent_hybrid` has a lower macro F1 than `pipeline_hybrid`, or
  more macro wrong turns.
- `SUPPORTED`: not falsified, and the `agent_hybrid` macro F1 is above the
  macro F1 of `no_skill`, `map`, and `gps`.
- `INCONCLUSIVE`: anything else, including an incomplete matrix or any
  errored cell.

The verdict compares unrounded means. `report.json` and `REPORT.md` show the
means rounded to 3 places.

`score` exits 1 when any record errored or the task x condition matrix has a
gap. It exits 2, with no report, when the runs mix models or checkouts, use a
checkout other than `base_commit`, have unequal reps across cells, or have an
`inputs_sha` other than the current tasks file. Each
record stores `observed_models`, the model names from the CLI trace, so a
silent model fallback also counts as mixed models.

## Guards on `run`

- A metered credential in the environment: `run` refuses to start (exit 4).
  The list is `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`,
  `ANTHROPIC_BASE_URL`, `ANTHROPIC_CUSTOM_HEADERS`, and any
  `CLAUDE_CODE_USE_*` cloud switch. Claude Code uses each of these before the
  subscription login (see `scripts/eval/_claude_cli.py`). The message names
  the variables, never their values. Unset them first. `--setting-sources ""`
  on every call keeps an `apiKeyHelper` in a user or project settings file
  out of the run. It does not remove managed (policy) settings, so a managed
  `apiKeyHelper` can still apply. Step 3 of the run procedure checks for one.
- Before the first cell, `run` needs a subscription credential (exit 4).
  An exported `CLAUDE_CODE_OAUTH_TOKEN` comes first, because the CLI uses it
  before the stored login. Without it, `run` calls `claude auth status` (a
  local call, not a model call) through `claude_login_probe` in
  `scripts/eval/_cli_credential_sources.py`, and needs `loggedIn` with
  `authMethod` `claude.ai`. Each record stores `login_source`, and `score`
  refuses runs that mix sources. Managed (policy)
  settings still apply to the CLI; if `auth status` reports another method,
  stop and fix the profile before the smoke run.
- A run uses the subscription login, so no price limit applies and no
  budget stops it. `--ceiling-usd` is optional. It is a best-effort stop, not a
  hard limit. With it, the run stops before a cell (exit 1) when the spend so
  far plus the most
  expensive cell so far would pass the ceiling. One cell can still cost more
  than that estimate, and the first cell has no estimate, so the total can pass
  the ceiling by up to one cell. The run also stops when a cell reports no
  cost, and a resume with a ceiling refuses (exit 2) while a record or a charge
  has no cost: set its `cost_usd` from the account usage, use a new run id, or
  drop the flag.
- Completed records stay in `runs.jsonl`, and the same `--run-id` resumes and
  skips the recorded cells.
- After 3 or more errored cells in a row over more than one task or repetition,
  `run` stops (exit 1), with or without a ceiling. That mostly points at the CLI
  or the login. One hard task that errors in each condition of one repetition is
  not enough to stop the run. A resume does not run errored cells again, so fix
  the cause and use a new run id.
- Before each cell, `run` writes `runs/<RUN_ID>/in_flight.json` naming the
  cell, and removes it after the record is written. If the run dies mid-cell,
  the file stays. The next run moves it to `charges.jsonl` and runs the cell
  again. With `--ceiling-usd`, that run first refuses (exit 2), because the
  cell may have billed: add `"cost_usd": <amount>` from the account usage to
  the file, so every later budget counts it. A `cost_usd` that is there but is
  not an amount refuses in both modes. A timed-out cell keeps the
  stream events it wrote before the timeout in its trace file.
- Ctrl+C kills the CLI's whole process group before the runner exits, so no
  model call keeps running after you stop the run.
- Each cell writes its raw stream-json events to
  `runs/<RUN_ID>/traces/<condition>__<task>__rep<N>.jsonl`, and the record
  names the file in `trace_file`. The smoke checks below read these files.
- One writer per run id: `run` holds `runs/<RUN_ID>/runs.lock` for the whole
  run and refuses (exit 2) when the file exists. If a crash leaves the lock,
  remove it only when no run is active.
- Each record stores `inputs_sha`, a hash of the tasks file without the
  `gold` and `gold_derivation` fields. A resume or a `score` with other task
  inputs refuses (exit 2). A gold-only fix still re-grades old answers.
- Gold exposure: `run` refuses (exit 2) a checkout that holds the tasks file,
  or whose refs reach a commit that touched it. A linked worktree shares its
  repository's refs, so it always fails once this eval merges.
- The checkout HEAD must equal `base_commit`, with no changed tracked file and
  no untracked file that git does not ignore (exit 2). This also covers a
  reused clone on resume.
- Conditions vary fastest in the run loop, so an early stop leaves all
  conditions at almost the same depth.

## Run it

Step 1. Make a standalone clone that holds only `base_commit`. The fetch by
SHA gets the full history, and the clone has no branch that reaches the tasks
file:

```bash
git init ~/src/who-drives-clone
git -C ~/src/who-drives-clone fetch --no-tags https://github.com/rjmurillo/ai-agents 9b0da792a1622384105c522d1a8595c4b5aec3c0
git -C ~/src/who-drives-clone checkout --detach FETCH_HEAD
```

Step 2. Make sure the model name works in your CLI. The default `--model` is
`claude-haiku-5-5`, the same default as
`scripts/eval/eval_skill_bootstrap_capability.py`. No live call checked it for
this eval. If the CLI refuses the name, stop and pick a model on purpose. Do
not let a fallback switch the model silently, because `score` refuses runs
that mix models.

Step 3. Check the active login before the smoke run. In the run environment,
with the checkout as the working directory, run `claude auth status`. Also
read the managed settings file on the run machine. If a managed `apiKeyHelper`
or any method other than `claude.ai` (or the exported
`CLAUDE_CODE_OAUTH_TOKEN`) is active, stop. Do not run the smoke. The runner
refuses a run when `claude auth status` does not report `claude.ai`, but no
live run tested how that status shows a managed `apiKeyHelper`, so this manual
check comes first.

Step 4. Run one task as a smoke run, then check the trace fields:

```bash
unset ANTHROPIC_API_KEY
python3 scripts/eval/eval_who_drives.py run --checkout ~/src/who-drives-clone \
  --run-id smoke --task T1-commands-context --reps 1
```

The smoke run runs T1, because its fixed pipeline step calls `claims`. Read
the stream files in `runs/smoke/traces/` (the `init` event lists the tools
and MCP servers the CLI loaded). Use a new run id for each smoke retry, such
as `smoke-2`: the same run id resumes and skips every recorded cell. Keep the
earlier runs to compare. The smoke run must confirm these things before a
scored run:

- The stream-json fields that `wrong_turns` reads: `tool_use` blocks,
  `tool_result` blocks with `is_error` and `tool_use_id`, and
  `permission_denials` entries with `tool_use_id`.
- That `--tools ""` gives the sub-step no tools. The source for this is
  `claude --help` on CLI 2.1.351. No live run tested it.
- How an agent's `claims` call that exits 1 (its documented "found a current
  finding" result) shows in the trace. If it comes back as an errored Bash
  result, it counts as a wrong turn for `agent_hybrid`, while `ok_exits`
  forgives the same exit for `pipeline_hybrid`. If the `agent_hybrid` trace
  has no `claims` call, this check is not met. Run the smoke again.
- That `--setting-sources ""` with the empty MCP config still finds the
  subscription login, and the agent conditions get only `Read`, `Grep`,
  `Glob`, and `Bash`.
- That no user or project hook on the run machine adds tool errors. A hook
  error counts against the agent conditions only.
- That a helper call from `no_skill`, `map`, or `gps` is denied, and that an
  `agent_hybrid` helper call with another `--repo` or an import flag is
  denied. Look for the `permission_denials` entries in the trace files.

Step 5. Run the scored matrix (5 tasks x 5 conditions x 3 reps = 75 cells),
then score it:

```bash
python3 scripts/eval/eval_who_drives.py run --checkout ~/src/who-drives-clone \
  --run-id <RUN_ID> --reps 3
python3 scripts/eval/eval_who_drives.py score --run-id <RUN_ID>
```

## Exit codes

| Code | Meaning |
|---|---|
| 0 | ok |
| 1 | A cell errored, errored cells in a row stopped the run, a ceiling you passed stopped the run or could not count a cell with no cost, or `score` found errors or a gap |
| 2 | Bad tasks file, gold exposure, HEAD not `base_commit`, local changes, a held lock, an in-flight marker with a malformed cost, with a ceiling an in-flight marker or a resume with unknown cost, bad ceiling, or unreadable or confounded runs |
| 3 | Claude CLI missing, or git HEAD unreadable |
| 4 | A metered credential is set, or `claude auth status` reports no claude.ai subscription login |
