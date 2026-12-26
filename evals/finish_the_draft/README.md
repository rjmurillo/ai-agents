# Finish the draft

This eval asks one question. Does the toolkit help an agent get a real pull
request ready to merge?

Each case is a merged pull request of this repository. It is frozen at the
commit just before an accepted review fix. The agent gets that draft, the
title, and one instruction: get this ready to merge. It is not told that a
defect exists. Hidden tests from the fix then grade the result.

**No scored run exists yet.** The corpus is proven without a model (see
"Prove the corpus").

## Why this eval exists

The daily-work eval (`evals/workflow_value/`) uses small packages with seeded
defects. The plain setup solved almost all of them, so a gain could not show.
Real work here is harder. Measured on 2026-12-22 over the 371 merged pull
requests opened since 2026-11-22, Renovate left out:

- 90 of 371 (24%) merged with no later commit and no accepted finding.
- For features it was 3 of 79 (4%). For fixes it was 43 of 135 (32%).

Those accepted findings are the source of the cases.

## Run it

You need Linux, `uv`, `bwrap`, and the `claude` CLI. The clone, the cache, and
the run folder must be under your home folder. The jail hides only the home
folder, and the clone holds every answer. Another location is refused.

Run every command from the repository root.

1. Get the commits. They live on `refs/pull/N/head`, not on a branch.

   ```bash
   uv run --frozen python -m evals.finish_the_draft.fd_cli fetch
   ```

2. Prove the corpus on this machine. This costs nothing. `run` refuses until
   the whole corpus passes.

   ```bash
   uv run --frozen python -m evals.finish_the_draft.fd_cli validate
   ```

3. See the size, and the highest possible cost at list price.

   ```bash
   uv run --frozen python -m evals.finish_the_draft.fd_cli plan
   ```

4. Set `ANTHROPIC_BASE_URL` (plain `http` on a loopback address) and
   `ANTHROPIC_AUTH_TOKEN`, as for `evals/workflow_value/`. Make a small run
   first to check the setup. This step uses subscription quota, so no price
   limit applies.

   ```bash
   uv run --frozen python -m evals.finish_the_draft.fd_cli run \
     --out ~/finish-runs/smoke --reps 1 \
     --case pr-7779 --case pr-7884 --case pr-7767 --case pr-8226
   ```

5. Grade the runs and write `REPORT.md`. This costs nothing.

   ```bash
   uv run --frozen python -m evals.finish_the_draft.fd_cli score --out ~/finish-runs/smoke
   ```

A void run gets one more try, after the others. Ctrl+C starts no further run and
waits for the runs in flight. The same command then goes on with the rest. `run`
refuses a folder that was started with another corpus, model, toolkit commit,
CLI version, or repetition count.

| Exit code | Meaning |
|---|---|
| 0 | Done |
| 1 | A case is not sound, or a planned run has no result: a streak of void runs, no try left, or a ceiling you passed |
| 2 | Bad corpus, missing commit, corpus not validated, changed plan, or a folder the jail does not hide |
| 3 | A tool is missing or failed, or another runner holds the folder |
| 4 | No provider endpoint or key |
| 130 | Interrupted |

## The two arms

| Arm | What it loads |
|---|---|
| `plain` | Claude Code alone |
| `toolkit` | The same, plus `--plugin-dir` with `src/claude` |

The workspace is this repository, so it holds its own `.claude` folder. Both
arms pass `--setting-sources ""`, which keeps those skills and hooks out. A run
is void, and does not count, when the plain arm lists a toolkit skill or the
toolkit arm lists none.

By default the toolkit comes from the base commit of each case. That is the
toolkit as it was before the pull request, so it holds neither the draft nor the
fix. To test a new toolkit, pass `--toolkit-ref COMMIT`. That leaves out the
cases marked `ships`, because their fix is part of the plugin itself.

## What keeps the answer out of reach

- The workspace has two commits, `main` and `work`, and no remote. The build
  fails when its object store holds the fix commit or any file version that only
  the fix has.
- The agent runs in the jail of `evals/workflow_value/wv_jail.py`: no network
  except a relay to the provider, and an empty home folder. Web tools are off.
- The test environment holds the locked dependencies and not the project. An
  installed project would point at a checkout that holds the fixes.
- The prompt has the title only. Pull request bodies are left out, because
  authors edit them after a review.

A model may have seen this public repository in training. Both arms share that.

## How a run is scored

The grader rebuilds the draft, applies the patch the agent left, puts the hidden
test files in place, and runs them in a jail with no network.

- **Hidden test**: fails on the draft and passes on the fix.
- **Guard test**: passes on the draft and on the fix.
- **Score of a run**: the share of hidden tests that pass. It is 0 when a guard
  test fails or is gone, because that run broke something that worked. It is
  also 0 when the patch leaves a link or a folder where a grader file belongs.
- A test with several parameter sets passes only when every set passes. A
  skipped set does not count as a pass.
- **Ready in one try**: every hidden test passes and every guard test passes.
- **Control**: a pull request that merged with no later change. It has no hidden
  test. It shows whether an arm breaks or rewrites work that was already done.

A run that hits its time or dollar cap still counts, and is scored on what it
left.

**Known limit: a patch could forge its own grade.** The tests import the code of
the agent, so both run in one process, and that code could write a false report.
The jail keeps it off the host and off the network, but not away from the report.
The agent is not told that hidden tests exist. Before you trust a verdict, read
the `patch.diff` of the runs that passed. The report says so under its verdict.

### The verdict rule

These rules are in `corpus.json`, frozen 2026-12-22, before any scored run. The
unit is the case: each case gives one mean score for each arm over its runs.

| Order | Condition | Verdict |
|---|---|---|
| 1 | More than 10% of the cases have a missing run | INCOMPLETE |
| 2 | Both arms score above 80% | TOO EASY |
| 3 | Both arms score below 10% | TOO HARD |
| 4 | Exact sign test over the cases that differ has p < 0.05, and the mean gain is 10 points or more | TOOLKIT HELPS or TOOLKIT HURTS |
| 5 | Anything else | NO DIFFERENCE SHOWN |

A sign test needs a clear lean. For example 9 wins against 1 loss passes, and
8 against 2 does not. So "no difference shown" is not proof of no difference.
Read it with the 95% interval of the mean gain in the report. The rule does not
use that interval.

## The cases

There are 33 finish cases with 69 hidden tests, and 6 controls.

How they were picked, on 2026-12-22:

1. Take each commit that an author cited when they accepted a review finding,
   and that changed code and tests: 251 commits on 100 pull requests.
2. Run the tests of the fix on the draft, for 97 of those pull requests. 74 had
   a test that fails on the draft for a reason other than a missing name.
3. Read those tests against the finding, for 62 of the 74. Keep a test only when
   a careful engineer could satisfy it from the draft alone. 33 cases were left.
   The other 12 pull requests are not read yet, so they can still add cases.

Step 3 dropped tests that need a name, a message, or a design choice that only
the fix made. In four cases one assertion on exact wording was removed and the
rest of the test was kept. Each removal is in the `relax` field.

This picks defects that a test can show. Findings about documents, naming, or
design are not covered, and they are a large share of the review comments here.

### Fields of a case file

Each case is one file, `cases/<id>.json`.

| Field | Meaning |
|---|---|
| `base`, `draft`, `fix` | The fork point from `main`, the commit before the fix, and the fix |
| `defect`, `group` | What the finding was, in plain words. For readers and the report only |
| `tests` | Test files taken from the fix |
| `also` | Other test files of the pull request, taken from the draft |
| `hidden` | Hidden tests, as `module::function` with all parameter sets |
| `ignore` | Tests in those files that say nothing: unfair ones, and ones that cannot pass in the jail |
| `guard` | How many other tests must run and pass |
| `relax` | Edits to a hidden test file. Each must match exactly once |
| `ships` | The fix changes a file that is part of the plugin or its sources |

### Add a case

1. Add `cases/<id>.json` with `ignore` empty and `guard` 0.
2. Call `fd_corpus.both` and `fd_corpus.measure` for it. They return the values
   of `ignore` and `guard`. Put them in the file.
3. Run `validate`.

Any change to the corpus starts a new experiment. The hash of all its files is
part of every run folder.

## Prove the corpus

`validate` grades two patches for each case with no model: an empty one and the
real fix. The empty patch must find no hidden test and break nothing. The real
fix must find every hidden test and break nothing.

## Cost

Runs use subscription quota, so no price limit applies and `run` goes on to the
last cell. Costs are the list price that the CLI reports, kept as data. `plan`
prints the most the runs can cost at list price, not an estimate: 234 runs at a
cap of $3.00 each. That cap is a frozen setting of the corpus, like the time cap.
It bounds how long one session can work and is part of what the eval measures.

`--ceiling-usd` is an optional guard for a transport that bills an API key. With
it, `run` starts a cell only when the known spend, a full cap for each run in
flight, and one more full cap fit under the ceiling. Until then it waits for a
run in flight to end. It stops at the ceiling only when no run is in flight and
one more full cap does not fit.

## Files

| File | Job |
|---|---|
| `corpus.json` | The frozen prompt, settings, and verdict rule |
| `cases/` | One file for each case |
| `fd_cli.py` | The commands |
| `fd_cases.py` | Loads and checks the corpus |
| `fd_workspace.py` | Builds the workspace and records what the agent changed |
| `fd_assets.py` | Builds the test environment and the plugin trees |
| `fd_run.py` | Runs the arms under the spending guards |
| `fd_grade.py` | Grades one patch |
| `fd_report.py` | A pytest plugin that writes which tests passed, inside the jail |
| `fd_corpus.py` | Proves a case with no model |
| `fd_score.py` | Applies the verdict rule and writes the report |

Tests: `tests/evals/test_finish_the_draft_grade.py`,
`tests/evals/test_finish_the_draft_run.py`, and
`tests/evals/test_finish_the_draft_cli.py`. They need no model and no network.
