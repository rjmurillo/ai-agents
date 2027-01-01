# Model watch

`registry.json` here drives `scripts/eval/model_watch.py` and the daily
`Model Release Benchmarks` workflow (issue #8325). When a pinned provider
ships a new model, the workflow plans every enrolled corpus against it and
files one issue per new model. The issue also carries the command for the
difficulty audit (`evals/difficulty-audit/README.md`). CI never spends. A T3
scheduled task starts the live re-run and posts the diff on the issue (see
"Scheduled live re-run"). By hand, the command is `check --model <id> --live`. It
runs each corpus and diffs the headline metrics against the saved baseline. Set `EVAL_PROVIDER=claude-cli` on every
live run, also where this file names only the short form (see "Spend").

## Registry fields

| Field | Meaning |
|---|---|
| `catalog_url` | Public model catalog to read (https only). Third-party data: ids must match `model_pattern` and a plain-id pattern before they reach an argv. |
| `providers[]` | Pinned providers. `catalog_key` is the catalog's key; `model_pattern` is the id family to watch. The pattern skips dated snapshot ids. |
| `known_models` | Ids already seen. The seed is every id in the family that the catalog listed with a release date before 2026-12-21, read 2026-12-23. |
| `fidelity[]` | Optional. For a new model that `model_pattern` matches, the report grades its recorded behavior against `model` at `effort`. The baseline comes from [the Forge](../../.project-toolkit/factory/forge/README.md) at the date `at`, or at the date of the pass when `at` is absent or later. The line informs only and never fails a row. |
| `corpora[]` | Enrolled corpora. `runner` is a script under `scripts/eval/` that takes `--model`, `--dry-run`, and `--output`. `baseline` is the saved result. `metrics` maps a name to a dotted JSON path. Every path must resolve to a number in the baseline, or the corpus row is FAILED. After a live re-run every path must also resolve in the new result. If one does not, the row is FAILED with `metric <path> missing in the new result`. The diff is still shown. |
| `corpora[].prepare_fetch` | Pull request heads the corpus reads that a full-history clone lacks. The workflow fetches them before the dry run. |
| `corpora[].auto_run` | `false` opts the corpus out of automatic re-runs. |
| `corpora[].error_paths` | Optional. Dotted JSON paths to error counts in the runner's result. After a live re-run the values that resolve are summed. A sum above 0 makes the row FAILED with `<n> errored calls in the new result`, and the diff is kept. If none of the paths resolve, the row is FAILED too. The code-review and ADR runners exit 0 unless every call errored. They drop errored calls from the rates, so a partial failure would otherwise read as a result. Code review lists `aggregate.errors`. ADR lists `table.unassisted.<role>.errors` and `table.assisted.<role>.errors` for each of the six roles, which are the cells its headline metrics are built from. A `--smoke` run covers one role in the assisted arm. The other cells do not resolve and count as 0. The third-party runner exits 3 on any failed call, so it has none. Same path syntax as `metrics`. |
| `corpora[].smoke_args` | A one-entry subset for `--live --smoke`. A smoke row proves the run and diff path, not the score. |

A model with a watch issue (label `model-release-benchmark`, open or closed)
also counts as seen, so the workflow never has to commit to this file.

## Commands

```bash
python3 scripts/eval/model_watch.py auto-runs                      # list corpora and their state
python3 scripts/eval/model_watch.py check --out-dir .project-toolkit/scratch/model-watch        # detect and plan, no model call
EVAL_PROVIDER=claude-cli python3 scripts/eval/model_watch.py check --model claude-opus-5-6 --live --out-dir .project-toolkit/scratch/model-watch
```

To opt a corpus out of later checks, and to opt it back in:

```bash
python3 scripts/eval/model_watch.py auto-runs off adr-review-catch-rate
python3 scripts/eval/model_watch.py auto-runs on adr-review-catch-rate
```

`check --model` re-runs a named id even when it is known or already has an
issue, such as a model first seen while live re-runs were off. It does not
file a second issue and does not edit the existing one: the result goes to
stdout, the job summary, and the report artifact.

## Issues and the live cap

A live run files its watch issue as a claim before it spends. Right before a
model's first live corpus run, the issue list is read again. If a watch issue
appeared, the row is DEFERRED with the reason "another run filed this model"
and no live call is made. GitHub has no create-if-absent call, so the claim
narrows the overlap window to about one `gh` round trip. It does not close it.
Two runs that list within the same round trip can both claim.

Otherwise the run files the issue and keeps the URL that `gh issue create`
prints. The issue has the same title and label as the final one, so every run
sees it as handled. Its body says the live re-run started at a UTC time and is
in progress. The body also names the `check --model <id> --live` re-run
command, so a killed job leaves an actionable issue.

When the model's corpora finish, `gh issue edit <url> --body-file` replaces the
body with the final report. If the claim cannot be created, the run raises and
nothing was spent. If an exception stops the run after a claim, the run edits
each open claim to a stop notice before it re-raises. The notice holds the
redacted error and the re-run command. A failed notice edit is added to the
report error and never replaces it.

If the final edit fails after live work, the run does not stop. The model stays
handled because the claim exists. Its entry gets `issue: "claimed"` and an
`issue_error`, shown in report.md. The claim gets a notice that the run
finished and must not be re-run, because the result is in the job summary and
the artifact. The artifact keeps the rendered report in `issue-<model>.md` and
the notice in `issue-<model>-notice.md`. The job exits 3 at the end. If the
notice edit fails too, the claim still reads "in progress" although the live
run finished. The entry's `issue_error` then says `notice failed`. Read report.md
before you re-run that model, or you pay twice.

A claim whose run died stays "in progress". Closing or editing it does not let
a later run retry the model, because handled state counts open and closed
watch issues. To retry, run `check --model <id> --live`. That run works while
the claim issue exists. It does not edit the old issue, so the old "in
progress" or stop notice can stay. Its result goes to the forced run's stdout,
job summary, and artifact. To tell a stale notice from a live run, open the
`Workflow run:` link in the issue and check whether that run has ended.

A non-live run files its issue after the rows, with no claim, because it
spends nothing. A `--smoke` run files nothing. The report's `issue` field per
model is `filed` (claim then edit, or a non-live filing), `claimed` (claim
created, final edit failed), `existing` (another run or a prior issue), or
`none`.

One automatic live attempt per model. A model with a claim keeps its issue
even when a row FAILED, so the next daily run does not pay for it again. The
job still exits 1. The issue body opens with "One or more corpora FAILED. Fix
the cause, then re-run with `EVAL_PROVIDER=claude-cli python3
scripts/eval/model_watch.py check --model <id> --live`." A FAILED row before any live work (fetch, dry run, baseline)
files nothing, so the next run retries it for free. A model with a DEFERRED row
from the cap, the race, the time check, or the missing credential is not
filed.

Detected models are evaluated oldest release first (unknown dates last). With
live re-runs on, a model takes the single live slot only when it reaches a live
corpus run. That means its free steps passed and its claim is filed. A model
whose free steps fail reports FAILED and is not filed. It retries next run and
leaves the slot to the next target.

Once the slot is used, the remaining detected models report DEFERRED with
"live cap of 1 model per run; the next run picks it up". This does not turn the
exit code red. The plan cap is a plain count of models evaluated, live or not,
because it bounds dry-run time. At most 5 are evaluated per run. The rest are
DEFERRED with "plan cap of 5 models per run; the next run picks it up". Five
models that keep failing their free steps would hold the whole plan cap on
every run, and the job is red while they do. `check --model` ids are not
capped.

Time budget, two phases. Planning takes at most 180 min. The run evaluates at
most 5 models, each planned with a dry run per corpus. That is 5 x 3 x 10 min
plus 2 x 15 min of fetch, because fetches run once per corpus. Live: one live
model costs at most 330 min. That is 3 x (90 + 10) min of live and dry runs
(`LIVE_TIMEOUT_S`, `DRY_RUN_TIMEOUT_S`) plus 2 x 15 min of fetch
(`FETCH_TIMEOUT_S`, two corpora have `prepare_fetch`). The job timeout is
360 min (`JOB_BUDGET_S`).

The two phases share the job, because the live slot goes to the first model
that reaches a live run, after earlier models have spent their dry runs. So
the run keeps a monotonic clock that starts when `model_watch.py check`
starts. The live budget does not count runner start, checkout, setup-python,
the claim create, the final or stop-notice `gh issue edit`, or the artifact
upload. The gate therefore keeps a reserve of 15 min (`JOB_RESERVE_S`).

Before a non-forced, non-smoke model takes the slot and claims, the gate checks
the clock. It defers the model (DEFERRED, "not enough job time left for a live
run") when the elapsed time plus the live budget exceeds the job budget minus
the reserve. A deferred model is not filed and retries on the next run. The
gate keeps the worst-case sum of timeouts plus the reserve under the job
timeout. The live budget counts the first corpus's fetch and dry run again
although they are already on the clock. That is deliberate extra slack.

`tests/eval/test_model_watch_budget.py` fails if the workflow timeout stops
covering either sum, or if `JOB_BUDGET_S` or `JOB_RESERVE_S` drift from the
prose. `tests/eval/test_model_watch_clock.py` pins the threshold. The deferral
reasons quoted above must match the code.

The credential preflight is described under "Spend". It defers a model before
the claim, so a live run that is not forced, with no transport and no key set,
files no issue and makes no call.

Each finished corpus row prints one progress line to stderr (model, corpus,
status, detail, seconds). A live row keeps `elapsed_s` in `report.json`. In
the workflow, `report.json`, the report, and the watch issue link the run URL.

Child output is passed through `scripts/redact_secrets.py` before it reaches a
report, with the values of environment variables named like `*TOKEN*`,
`*KEY*`, `*SECRET*`, or `*PASSWORD*` redacted exactly. The catalog `name` field
is kept in `report.json` only; no rendered report shows it, and a catalog
`release_date` that is not `YYYY-MM-DD` reads as `unknown`.

## Spend

CI never spends. The workflow has no model credential and passes no `--live`,
so each corpus reports NOT RUN with its plan. It ships detection, the dry-run
plan, the report, and the watch issue. The scheduled task or a person starts a live
run, and it needs no API key:

```bash
EVAL_PROVIDER=claude-cli python3 scripts/eval/model_watch.py check --model <id> --live
```

`claude-cli` uses the signed-in `claude` CLI. On a machine that reaches Claude
through a local hub, start the command from inside a hub session (`claudex` on
the owner's machine). The session exports `ANTHROPIC_BASE_URL` and
`ANTHROPIC_AUTH_TOKEN`. `CLAUDE_CONFIG_DIR` alone is not enough: with the pair
unset, the one call tested failed (2026-12-28). See "Running an eval through a
local hub" in `scripts/eval/README.md`.

CI makes no live runs. That is the decision, not a gap. Live runs are
subscription runs: by hand (`claude-cli` from a `claudex` session) or in a T3
thread. #8388, which asked for a CI credential, was closed as not planned on
2026-12-29. The workflow reads no secret other than `GITHUB_TOKEN`. No live run
waits for an API key or for an owner decision. The standing rule is "Eval runs
are subscription runs" in `evals/README.md`.

The runners pick their transport from `EVAL_PROVIDER`, so set it on every live
run. With it unset, they use the metered API transport (stdlib `urllib` in
`_anthropic_api.py`), which reads `ANTHROPIC_API_KEY`. This repository sets no
such key for evals. The `*-cli` providers need a signed-in CLI
(`_providers.py`).

The Python keeps a credential preflight for the by-hand path. A non-forced,
non-smoke live run on the default transport with an empty `ANTHROPIC_API_KEY`
defers the model (DEFERRED, "live run needs EVAL_PROVIDER=claude-cli") and files nothing.
The command prints one `::warning title=model-watch::` annotation, and each
DEFERRED row names the cause. Set `EVAL_PROVIDER=claude-cli` and run it again.
The preflight reads `ANTHROPIC_API_KEY` only from the environment, not from a
repo-root `.env`. A
forced `--model` run, a `--smoke` run, or another transport has no such check.
A missing credential there makes the runner fail, and the corpus reports
FAILED.

A live result is comparable to its baseline only on the same transport. The
code-review baseline records `claude-cli`. The adr-review baseline records no
transport, and the third-party baseline records "not recorded". A run on
another transport is a different measurement (see `scripts/eval/README.md`,
section "Providers: the harness x billing matrix").

Each live row in `report.json` records `baseline_transport` and `transport`
(`EVAL_PROVIDER`, empty meaning the default Anthropic API). `report.md` shows
both. When they differ, or the baseline records none, the row detail ends with
"transport differs from baseline: delta is not a model-only change" or
"baseline transport not recorded". Each model section with a live row ends with
"Each live row is one run with no noise floor."

## Scan evidence

`report.json` has `providers`: per pinned provider, `catalog_ids` (ids in the
catalog) and `matched` (ids matching its `model_pattern`). `report.md` shows
`Catalog: <url> (<provider>: <matched> of <total> ids in a pinned family)`. A
provider with known models that matches 0 catalog ids fails the run with exit
3, because a renamed scheme would otherwise read as "no new model". If
detection fails before the model loop (catalog, scan, or issue list), the
report files still get written, with an `error` field and a "Run stopped:" line.

Text that came from a child process (reasons, details) is rendered in a code
span. Backticks become `'` and `|` is escaped. The text then cannot break a
table or mention a user.

`auto-runs on|off` writes the registry through a temp file and `os.replace`, so
a failed write leaves the registry as it was.

## Design decisions

- **Detection source: models.dev.** Rejected: each provider's own `/v1/models`
  endpoint. It needs a key per provider and covers one provider. models.dev
  needs no key and covers every pinned provider. If models.dev goes away,
  detection exits 3 and the job stays red.
- **Watch issues are the handled-state.** A model with a watch issue is handled,
  so the workflow never commits to the repository.
- **One live model and five planned models per run.** Bounds spend and job time.
- **One automatic live attempt per model.** A live FAILED still files the issue,
  and no later pass retries it. An agent or a person fixes the cause and runs
  the live command under "Spend" again. No approval is needed.
- **No `concurrency` group.** `.github/AGENTS.md` says "A workflow adding a
  concurrency group ... sets `cancel-in-progress: true` unless an ADR says
  otherwise". That would cancel a run mid-way. A group with `cancel-in-progress: false`
  is not used either. The rule needs an ADR for it. A new ADR for one leaf
  workflow is heavier than the residual it removes: two overlapping runs
  claiming the same model within one `gh` round trip.
- **No live run in CI.** Live runs are subscription runs, and they start outside
  CI (see "Spend"). The workflow reads no secret other than `GITHUB_TOKEN`, and
  a test pins that. #8388, which asked for live CI, was closed as not planned on
  2026-12-29.
- **Issues only on the default branch.** The workflow passes `--file-issues-ref`
  with `refs/heads/<default branch>`, and a `schedule` event counts as that ref
  because GitHub runs schedules on the default branch. A run on any other ref is
  report only: it files nothing, and its report says that issues were not filed
  and names both refs. A plan-only issue from a feature branch would mark the
  model handled, so the default branch would skip it and never report its
  plan. A branch dispatch also runs that branch's code with `issues: write`.
- **Each watch issue gets a milestone.** The repository rule is that an open
  issue has one. The first create reads the open milestones once and picks the
  latest semantic version title, as `.github/scripts/set_item_milestone.py`
  does. If none resolves or the lookup fails, the issue is still created
  without one. The report notes it.
- **CI plans only.** The runner has no model credential, packages, or CLIs, so
  it runs each corpus with `--dry-run` only.
- **Every new model already has an issue from the plan-only pass,** so the
  daily pass skips it. The scheduled task runs the live command for it (see
  "Scheduled live re-run").

## Scheduled live re-run

[`scheduled-live-run.md`](scheduled-live-run.md) is the job body. A T3 scheduled
task reads it from `origin/main` and follows it, so a merge changes the job and no
second copy exists. Each run does this:

| State | What the run does |
|---|---|
| No open watch issue | One queue read and a refresh of its own worktree. No model call. |
| Open issue, no attempt yet | A `--live --smoke` check, then a claim comment, then the full run. The oldest model goes first. |
| The smoke check fails | A comment with the cause. No claim, so a later run tries again, after the models without such a comment. |
| The full run cannot start after the claim | That run, or the next one, withdraws the claim. A later run tries again. |
| The full run fails | The claim comment says FAILED or stopped. No scheduled run tries that model again. |
| Open issue with an attempt | Nothing. |
| A claim from a run that ended early | It waits for that job or posts its result. It never starts the job again. |

The comment marker `model-watch-live-rerun` is the record of the attempt. To allow one more,
delete each comment with that marker on the issue. Wait first while one says `is in
progress`: its job can still run, and the next run would start a second one. The repository
is public and the session holds logins, so the session never reads an issue or a comment.
`scripts/eval/model_watch_queue.py` reads them, counts a marker only from an owner, member,
or collaborator, and prints numbers, ids, states, and times without text. The account that `gh`
uses must be one of those. A corpus with `auto_run: false` on `origin/main` makes no call,
and its row reads OPTED OUT. The job does not close the watch issue.

To create the task on a host:

1. Make sure that `gh` is signed in, `uv` is installed, and the T3 thread runs Claude
   through the login the evals use (on a hub host, a hub session).
2. Make sure that no other host has the task. The claim comment does not stop two
   hosts that start in the same moment.
3. Call the T3 tool `schedule_task` with the values below. Replace `<worktree>` with a
   path that only this task uses, and `<heavy>` with the host's queue prefix for heavy
   commands, or with `none`.

| Field | Value |
|---|---|
| `title` | `Model watch live re-run` |
| `schedule` | `{"type": "fixed_time", "timeOfDay": "<HH:MM>"}`, daily, after the workflow's 07:23 UTC run |
| `bindToCurrentThread` | `false` |
| `freshSession` | `true`: all runs share one thread of their own |
| `prompt` | the text below |

```text
Run the model watch job for rjmurillo/ai-agents (issue #8325).
Work in the detached worktree <worktree> (an absolute path). If it is absent, create it from the main clone
with `git worktree add --detach <worktree> origin/main` after `git fetch origin main`.
Never change the main clone or the worktree of another thread.
Run `git fetch origin main`, then read the job body with
`git show origin/main:evals/model-watch/scheduled-live-run.md` and follow it exactly.
HEAVY is: <heavy>.
If a step fails in a way the job body does not name, report the error and end the run.
Start no model call outside the job body.
```

To pause the task, call `schedule_task` with its `scheduledTaskId` and
`enabled: false`. `list_scheduled_tasks` shows the id.

## Recorded live runs

Two new models ran on every enrolled corpus on 2026-12-26 and 2026-12-27
(issues #8496 and #8497). Transport: `claude-cli` through a local hub. Every
final row is error free. The baseline model is `claude-sonnet-5`.

| Corpus | Metric | Baseline | `claude-opus-5-6` | `claude-sonnet-5-6` |
|---|---|---|---|---|
| `code-review-catch-rate` | `caught_top5` | 3/32 | 15/32 | 19/32 |
| `code-review-catch-rate` | `file_only_top5` | 10/32 | 26/32 | 28/32 |
| `third-party-review-gap-heldout` | `caught` | 18/162 | 44/162 | 53/162 |
| `third-party-review-gap-heldout` | `same_file` | 46/162 | 80/162 | 91/162 |
| `adr-review-catch-rate` | `assisted_mentioned` | 5/5 | 4/5 | 4/5 |
| `adr-review-catch-rate` | `assisted_flagged` | 2/5 | 3/5 | 3/5 |
| `adr-review-catch-rate` | `assisted_blocked` | 1/5 | 3/5 | 3/5 |

Both models beat the baseline on the two review corpora. On code review,
paired by entry, Opus 5.6 gained 12 catches and Sonnet 5.6 gained 16, and
neither lost one. On third-party `caught`, paired by defect-trial, Opus 5.6
gained 33 and lost 7, and Sonnet 5.6 gained 40 and lost 5. These runs do not rank the two new models against each
other: each is one run with no noise floor.

No delta here is a model-only change:

- **Transport and payer.** The code-review baseline ran on a direct subscription
  login. The third-party baseline ran through an OpenAI-compatible proxy with
  thinking on. These runs went through the hub with the `claude` CLI, and the
  thinking settings were not matched. `scripts/eval/README.md` says not to compare a gateway score
  with a direct one, so read the deltas as direction.
- **ADR prompts.** The ADR runner reads its role prompts from the working tree.
  Those prompts changed heavily after the 2026-10-13 baseline, and the assisted
  arm has 5 entries. Treat that row as a new reading, not a model effect. The
  code-review prompt changed only in wording and paths, and the third-party
  prompt is pinned by `--prompt-ref`.
- **No control.** `claude-sonnet-5` answered "Credit balance is too low" on the
  hub on 2026-12-28, so the baseline model was not re-run on this route.

The first Opus 5.6 attempt on 2026-12-26 failed 253 of 284 calls. The 31 good
rows were kept through each runner's `--checkpoint`, and only the failed calls
ran again. In the code review and third-party results, `meta.calls` and
`meta.output_tokens` count the final run only, and `meta.resumed_rows` counts the
kept rows. The registry baselines are unchanged.

Files are named by date and model under `results/` in
`evals/code-review-catch-rate/`, `evals/adr-review-catch-rate/` and
`evals/third-party-review-gap/`. Full responses are under `runs/` for
code review and third-party gap. The ADR results keep a SHA-256 per response.

## Enrolled corpora

Census, 2026-12-23 at `f3b07e2ca`: every corpus under `evals/` whose runner
takes `--model` and `--dry-run` and that has a saved result.

| Corpus | Planned calls per model | Headline metrics |
|---|---|---|
| `code-review-catch-rate` | 32 | `caught_top5`, `file_only_top5` |
| `adr-review-catch-rate` | 150 | assisted union `mentioned`, `flagged`, `blocked` |
| `third-party-review-gap-heldout` | 102 | `caught`, `same_file` |

The third-party gap corpus runs with `--trials 2 --prompt-ref c98e82b21`, as
its saved baseline did: 51 revisions times 2 trials is 102 calls. The ADR
corpus counts errors in both arms (`table.unassisted.*` and
`table.assisted.*`).

- **A live diff on the default transport carries a transport note.** All three saved
  baselines differ from that transport: code-review recorded `claude-cli`, the
  other two recorded none. Two ways give a like-for-like delta: a control run of
  the baseline model on `claude-cli`, or a new baseline on it. Both are
  subscription runs and need no approval. A code-review row on `claude-cli` gets no note, because
  the names match. The report does not record the payer, so a hub run is still
  not comparable with that direct-login baseline.
- **Residual scheme-drift gap.** The 0-match guard fails the run when a pinned
  family matches no catalog id. It does not catch a new naming scheme while old
  ids still match, so a model under the new scheme goes unseen.
