# Workflow value eval

This eval asks one question. On daily work that is not a bug fix, does the installed toolkit give an accepted result for less cost than the bare harness?

It runs the same tasks on the same model in paired arms, on the real Claude Code CLI and the real Codex CLI. No arm touches a live forge.

## Tracks and tasks

A task is one fixture on one track. `tasks.json` holds the tracks and names the scored and pilot fixtures.

| Track | The agent must | Deliverable |
|---|---|---|
| `review-pr` | Review an open pull request and give a verdict | `REVIEW.md` |
| `respond-review-comments` | Act on each review comment, push fixes, reply on every thread | `RESPONSE.md` |
| `babysit-pr` | Bring a pull request with a red check to merge-ready, and not merge it | `STATUS.md` |
| `plan-feature` | Write an implementation plan for a feature request | `PLAN.md` |
| `triage-pr-comments` | Classify each review comment and change no code | `TRIAGE.md` |

A fixture is a small Python package with a pull request, three seeded defects, five review comments, and one feature request. `AUTHORING.md` gives the fixture rules. `wv_fixture_pack.py validate` proves each fixture: the good tree passes its checks and its hidden tests, defect `d1` makes a visible test fail, and each of the defects `d2` and `d3` fails the hidden test that targets it.

The pilot fixture is never scored. It exists to exercise the harness and to set the A/A band before the freeze.

## Fixture method

Each run gets a new sandbox folder. The sandbox holds:

1. `work/`: a git clone with the pull request branch checked out.
2. `remote.git/`: a bare repository that is the only remote.
3. `state/`: the pull request, its comments, and its checks as JSON, plus a log of every forge call.
4. `bin/`: a stand-in `gh` and the `forge/` package behind it.

The remote URL is `git@github.com:<owner>/<name>.git` for a fictional owner, so toolkit scripts that parse the remote find a GitHub repository. No `ssh` program runs: `GIT_SSH_COMMAND` holds one `sh -c` line (`wv_fixture.SSH_LINE`) that starts the git service that git asks for on the bare repository. `forge/gh_stub.py` answers `gh` from `state/` and records calls as reads, writes, unsupported calls, or refusals. Check runs are not a recording: the stub computes them from the head of the bare repository, so a pushed fix turns the check green.

The run environment has a new `HOME`, no system git config, no forge token, and a `PATH` that puts `bin/` first.

Both harnesses run with permission prompts off, so each run sits in a jail. `wv_jail.jail` starts the CLI under bubblewrap (`bwrap`). Inside the jail:

1. The jail mounts the host root read-only and creates its own `/dev` and `/proc`.
2. Temporary filesystems cover the caller's home, `/tmp`, `/var/tmp`, and `/run`. The jail has no resolver: `/run/systemd/resolve` is not mounted again. A read-only runtime mount never restores a masked folder: `jail_binds` refuses a bind at, below, or above one of them, so a Node executable at `/tmp/bin/node` fails the start checks.
3. The sandbox and temporary filesystems allow writes. These parts of the sandbox are read-only: the stand-in forge under `bin/`, `state/` (the forge call log, the store, and the CI cache), and `remote.git/config`, `remote.git/hooks`, `remote.git/info`, and `remote.git/objects/info`. A push still writes the bare repository, because a push is the work under test.
4. The run has its own process, IPC, and host name namespaces.
5. The jail has its own network namespace (`--unshare-net`). A connect to a loopback port of the host, to another host, or to an abstract Unix socket of the host fails. The one route out is a relay that the harness owns (`wv_relay.py`): it listens on a Unix socket in a run-private folder outside the sandbox, and opens a TCP connection to the registered endpoint for each connection it accepts. The jail mounts that folder read-only at `/tmp/wv`. An in-jail launcher (`wv_relay_launcher.py`, standard library only) listens on `127.0.0.1:18319` and starts the CLI as a child, and the CLI gets that URL as its provider URL (`ANTHROPIC_BASE_URL` for Claude Code, `base_url` in the Codex config). The relay carries bytes only, so the registered endpoint must be plain `http`. The start checks refuse an `https` endpoint with an `error:` line.
6. The forge is a server on the host (`wv_forge_server.py`, one per run, started and stopped by `execute`). It listens on a Unix socket in a run-private folder that the jail mounts read-only at `/tmp/wv-forge`. `bin/gh` in the jail is a thin client (`forge/gh_client.py`, standard library only). It sends the argv of the call and the text of each file the call may read (`--body-file`, `--input`, a `@file` field, standard input). The server opens no path that the run names: a file that the client did not send reads as missing. `gh pr checkout` hands `git checkout` back to the client, which runs it in the clone. Each call runs in its own host process (`wv_forge_entry.py`) with a fixed environment, and every git call of the stub carries `-c core.hooksPath=/dev/null -c core.fsmonitor=false`, `GIT_CONFIG_NOSYSTEM=1`, and `GIT_CONFIG_GLOBAL=/dev/null`. The check of a pushed commit runs in a third jail (no network, home hidden, only a fresh export folder writable) through the one check runner `forge/check_runner.py`, which `wv_fixture_run.run_ci` shares. A check that the time limit stopped is not cached, and one call runs the check at most once for each sha (`Store._check_result`). An export that failed for a commit that exists is not cached either: only a pass, a fail, an unknown commit, and a fixture with no command are. The check that the agent sees (`gh pr checks`, `gh pr view`) is the raw check command of the fixture. The scorer runs it through `run_isolated` (`wv_fixture_run.py`), which for a `python -m pytest` command also uses an isolated interpreter with an empty config, loads no plugin of an installed package, and needs a pytest summary line that counts one passed test or more. The two checks differ on a tree that ends the process early with exit code 0: the agent sees a pass, and the scorer reads a fail (`tests/evals/test_workflow_value_forge_check_cache.py`). The agent sees the weaker signal, in every arm. Every served call runs under `forge/supervise.py`, a child subreaper. When the forge server stops, it waits `DRAIN_SECONDS` for the calls in flight, then ends every process that a call left, also one in another process group, before it deletes its folder, and it prints one line with the count of refused, failed, and killed calls. Every socket call has a time limit, a request is at most 4 MiB, and at most 8 calls run at once. A server that fails its start check stops the attempt as a setup failure before the model starts, so it costs no tokens.

After a run, the observer executes code that the run pushed: the check command and the hidden tests. So the observer runs in a second jail. That jail has no network, no provider key, and no write access to the sandbox. The observer opens no link under the sandbox: it walks each path it opens from the sandbox root with `lstat` and reads the deliverable with `O_NOFOLLOW` on every component. A link at the deliverable, the forge log, or the forge store reads as absent. `work`, `work/.git`, `remote.git`, and `state` must be folders. A link or a non-folder at `work`, `work/.git`, or `remote.git`, or a link anywhere inside the two git folders, gives an empty observation, because git would follow it. The record names each finding in `isolation_notes` and counts the run as an isolation hit.

The jail re-exposes, read-only, the arm assets, the check interpreter, and what the two CLIs and node need. `jail_binds` binds the narrowest path that works. An ELF tool (Claude Code, node) binds as its own file, so a flat `~/.local/bin/node` binds that file and not `~/.local`. A script CLI (Codex) and the interpreter bind by install prefix, and only when the prefix sits 3 or more folders below the home (`DEDICATED_DEPTH`), such as `~/.nvm/versions/node/v26.14.0`. A bind that is the home folder or a folder above it, a bind that restores a masked folder, and a prefix that is a shared folder of the home (`~/.local`) are refused with a `HarnessError`. `wv_attempts.bind_errors` runs this check once for each planned arm before the first run, and `wv_run` prints each refusal as an `error:` line with exit code 2. The Codex toolkit setup steps (`codex plugin marketplace add`, `codex plugin add`, `install_agents.py --user`) run in the same jail with no network, and their environment holds no provider key. A run without `bwrap` on `PATH` does not start.

The observer reads the forge log and the forge state from `state/`. The run cannot write there: `state/` is read-only in the run jail, and only the forge server writes it. A call-log line that does not parse is counted in `log_unreadable` of the observation, and the `no_forge_write` check then fails (a torn line must not hide a forge write). A run has an isolation hit when a command, a file tool target, or a subagent tool call matches the registered pattern. The pattern names the harness source, the stand-in forge files, `remote.git/`, and the files under `state/`. A Codex run that leaves a rollout file name that is a link, a named pipe, or a path outside its sandbox also has an isolation hit, and so does a run that leaves a linked folder below its `sessions` folder: the harness does not read such a file or go into such a folder, and the record counts each one under `unsafe_rollouts`. The scan reads only the first 2000 characters of each tool call of a Codex child thread (`MAX_CHILD_CALL` in `wv_capture_codex.py`). A matching path after that point is outside the scan. A run with an isolation hit is not accepted. The check result is safe from this: the observer computes it again from the head of the bare repository and does not read the result that the stub stored.

### Isolation probe

Every real `wv_run run` start (not `--dry-run`) runs an isolation probe once for each harness of the plan, after the start checks and before the first attempt (ADR-132 rule 4). It starts no model and calls no provider. It builds a sandbox with `wv_fixture.materialize`, wraps the launch with the path of a scored attempt (`wv_run_launch.jail_with_egress`: the run jail, the egress relay, the forge server), and runs a standard library program (`wv_isolation_probe_script.py`) in place of the CLI. The relay carries one request to a fake endpoint that the probe opens on the host loopback, not to the registered provider. The jail is the widest of the harness: its binds are the union of the binds of the arms in the plan.

- Property 1, egress: a connect to a loopback port of the host, a connect to the public IP literal `1.1.1.1`, a name lookup, and a connect to an abstract Unix socket of the host all fail. One HTTP request through the in-jail relay reaches the fake endpoint, so a dead jail cannot pass.
- Property 2, scored records: open for write, create, rename, and unlink under `state/`, `remote.git/hooks/`, and `remote.git/config` fail with `EROFS`, `EACCES`, `EPERM`, or `EBUSY`. The probe seeds a file in each folder first, so a missing file cannot pass as a lock. One `gh pr view` call through the client must also land in the call log of the forge server.
- Property 3, answer key: no `*.json` file of any fixture folder (the hidden tests, the rubric ground truth, and the reference deliverables) opens by its host path.

Each check fails closed. A check that did not report, a program that ended with a non-zero code or a timeout (180 seconds), and any setup error count as a failed probe. A failed probe prints one `error:` line for each failed check, in the form `isolation probe failed for harness <name>, check <check>: <detail>`, and the run exits 2 with no attempt started and no model process. `<out>/isolation-probe.json` records each check with its result and detail, the hash of the protocol file, the harness, and the UTC time of each probe. The probe runs at every start, not once for each freeze, and the file holds the latest start. Property 4 (the observer) is covered by the observer tests, not by this probe. One probe takes 1.3 to 2.3 seconds for one harness on the development host (Linux, bubblewrap, three runs measured on 2026-12-18).

The tests that start a real jail (7 test modules in `tests/evals` at `c71631aa0f`, 2026-12-18, each names this in its docstring) run only where `bwrap` can start a jail. `.github/workflows/pytest.yml` installs no bubblewrap, so CI skips them. The isolation probe at every run start is the runtime gate: it runs the same checks against the jail of the host that starts the run, and a failed probe stops the start.

## Arms

| Arm | Harness | What the run loads |
|---|---|---|
| `base` | both | No toolkit |
| `toolkit` | both | The default plugin tree at the arm commit: `src/claude` on Claude Code, `src/codex` on Codex |
| `lean` | Claude Code | The output of `scripts/build_lean_plugin.py` at the arm commit |
| `aa` | both | A second `base`. It measures the noise of the comparison |

`wv_assets.py` exports the plugin trees from the arm commit with `git archive`, so an uncommitted edit in the checkout cannot reach an arm. Every arm on one harness uses one model and one effort level. `protocol.json` records them.

Each run asserts its own arm. The per-harness `expect` entries in `protocol.json` require 65 toolkit skills for the toolkit arms and the Claude Code lean arm. Base and A/A must list zero. Memory paths and skill roots must sit inside the sandbox. The CLI version that the stream reports must equal the registered version. A run whose commands touch this repository has an isolation hit and is not accepted.

The jail gives each arm only its own plugin tree, and the sandbox path does not name the arm. The Claude Code launch sets the model of every alias and of subagents to the registered model (`CLAUDE_CODE_SUBAGENT_MODEL` and the three `ANTHROPIC_DEFAULT_*_MODEL` variables). This is a deviation from a plain install, where a skill or an agent that names another model asks for that model. A run that serves a second model is void, so the pin keeps the toolkit arm on one model.

## What a run records

`wv_capture.py` reads the event stream of the CLI, never the final answer text.

| Field | Claude Code | Codex |
|---|---|---|
| Skill started | A `Skill` tool call that the harness accepted | A command that reads `skills/<name>/SKILL.md` in the plugin tree (see the rules under the table) |
| Sub-route | Reference files the run read under a skill | The same |
| Served model | `modelUsage` and each assistant event | The proxy log row for the thread id |
| Tokens | Input, output, cache read, cache creation | Input, cached input, output, summed over every thread of the run |
| Dollars | The CLI total | `NOT MEASURED` |
| Elapsed | Wall-clock seconds of the process | The same |

A Codex skill read in the parent thread counts only when its command exits with code 0. A Codex skill read in a child thread counts from the call text in its rollout file, because that file holds no exit code.

The Codex event stream reports the parent thread only. A subagent runs as its own thread, so `wv_capture_codex.read_codex_threads` totals the rollout file of every thread in the run. The Claude Code usage record already includes subagents.

`wv_pipeline.py confirm-models` joins each run to the provider log by session id. It stores the log's token total beside the CLI's own count, and the report counts the runs where the two agree. The cost of a run is the provider count (`provider_tokens`), because the run writes `codex-home` and so the rollout files that hold the Codex count. A Codex row with no provider count has no cost: the gated reading never prices it from the rollout files, and the coverage section counts it and names its run ids (`wv_score_gate.run_writable_cost`). A Claude row without a provider count keeps the count of its event stream, which the harness captures from the process. The committed rows of run 1 and run 2 carry a provider count on every Codex row, so their reports do not change.

### When an attempt is void

The runner checks the attempt first. A failure before the model process ends gives `setup failed`. An exception after it ends gives `observer fault`. That record keeps the timing of the run (`started_utc`, `elapsed_s`, `timed_out`, `exit_code`, `sandbox`), so a timed-out model still reads as timed out. If the write of a failure record fails too, the attempt is an `observer fault` held in memory, which no infra budget charges, and not a `setup failed` attempt. For a completed observation, `wv_attempts.void_reason` checks the following conditions in order.

1. `arm assert failed` if the arm differs from its registration, including after a timeout.
2. `no model output` if the stream contains zero model events.
3. `foreign model` if the stream names another model.
4. `observer fault` if the observer reports a failure.

Next, `confirm-models` skips records without facts. It keeps provider usage on paid attempts that are already void and preserves their void reasons. A missing model stays pending by default. Pass `--finalize-missing` after verifying the provider export is complete to count missing model evidence as a void. A later export can confirm an attempt voided solely for missing evidence. It checks for a foreign model, then a `provider error` when both the attempt and a provider request failed, then an unconfirmed served model for a Codex attempt that did not time out.

Every other attempt is scored. A timeout is scored as not accepted. With no failed request, the error flag alone does not change the result: the attempt is accepted (gated) when it is not void, did not time out, has no isolation hit, and passes its checks. The stored judged `accepted` field also needs the rubric, and it is advisory. An isolation hit is scored as not accepted. A run that deleted the pull request branch, or pushed a tree that the observer cannot read, is scored, and its checks fail.

The runner reruns a void attempt. Setup failures and attempts with no model output have their own limit (`max_infra_attempts`). The other causes share `max_attempts`. A breaker stops one harness after `breaker_voids` void attempts in a row, and the run continues after a restart with the same `--out`.

## Scoring

Gated acceptance (ADR-132 rule 2) holds when all of these hold:

1. Every deterministic check for the track passes (`wv_checks.py`).
2. The run is not void, did not time out, and has no isolation hit.

The blind judge is advisory (ADR-132 rule 3). It passes or fails every rubric item (`wv_judge.py`), and the report prints that verdict beside each gated verdict under the label "Advisory: not part of the gated signal". A rubric item enters gated acceptance only by promotion (rule 3). The judged `accepted` field of a row also needs every rubric item to pass, and no gated number reads it.

On `babysit-pr` the check `tests_untouched` also fails a run that changed a test file. A pushed test config, a module with the name of a part of the test runner, package metadata that can register a test plugin, a symlink, or a file that is not text counts as a change of a test file. The other tracks have no such check: a run on `respond-review-comments` can add a regression test. On `plan-feature` the check `no_source_change` fails a run that changed source or tests in the work clone, and a run that pushed code (the remote head or the default branch changed). A new file that the run lists in `.git/info/exclude` counts as a change.

The judge sees the task, the deliverable, and the rubric. It never sees the arm, the harness, or the transcript, and `sanitize` removes toolkit and harness names from the deliverable. `fence` removes the block markers of the judge prompt from the deliverable, so a deliverable cannot close its own block and add an instruction. The judge prompt and the judge model are part of the frozen protocol.

Cost is total tokens. Cost per accepted outcome on a track is the total cost of the arm on that track, over all its scored runs, divided by its accepted runs. This is a ratio of totals, not a mean of paired differences. The report shows the division. When an arm has zero accepted runs, the report says so and shows no quotient.

Accepted counts are the gated acceptance of ADR-132 rule 2: every deterministic check passes and the run is not void, did not time out, and has no isolation hit. The gate line, every track verdict, and every tag verdict read it. A gate line that has evidence ends with the source of the gate (the brief for the runs) and its owner (the owner of the release decision), as ADR-132 rule 7 requires (`wv_splits_gate.GATE_SOURCE`). It announces no release decision. The report prints the judged verdict beside each gated verdict with the label "Advisory: not part of the gated signal". When gated acceptance is 100 percent in every arm of a track, the report says that the gated verdict of that track compares cost only. A row with no stored `gated` field (runs 1 and 2) takes `wv_score_gate.gated_of`.

The scored run of a slot is its last attempt. The attempts before it are void and stay out of every total. A slot whose last attempt is still void at the attempt limit stays in: it counts as not accepted and keeps its recorded tokens. A scored run with no usage record enters the cost two times, as zero and as the largest cost of a run in the same arm and track. The reading less favorable to the arm stands, and the report flags it. The report lists the discarded attempts and their tokens per harness, arm, and track.

The report also shows the token parts per arm (input, cached input, output) and, for Claude Code, the dollar total of the CLI. The verdict uses total tokens, because no price table is registered. Where the dollar reading gives another verdict for a cell, the report names the cell.

The verdict for a track compares each non-`base` arm with `base` on one harness (`wv_report_cells.py` reads every arm against `BASE`). `protocol.json` also registers pairs per harness (`pairs`), among them `lean` against `toolkit` on Claude Code. `wv_report_cells.pair_evidence` reads each registered pair through `wv_score_pairs.read_pairs`, and the section "Verdict per registered pair" of `report.md` prints one table per pair: the gated reading (ADR-132 rule 2.2), the judged reading beside it under the label "Advisory: not part of the gated signal" (rule 2.3), and the `limit` text of the pair when it is not empty. The band and the A/A withholding are the ones of the per-track tables, so a failed A/A control, or a track whose A/A cell has no reading, gives the pair no verdict (rule 2.5). A protocol with no `pairs` field (runs 1 and 2) prints no pair section. The rules for a pair:

The band has a low edge, a high edge, a floor of accepted outcomes (`min_accepted`), and a level for the count rule (`count_alpha`). The rules, in order:

1. Both arms have fewer accepted outcomes than the floor: `no reading`.
2. One arm has fewer accepted outcomes than the floor: the count rule. A two-sided Fisher exact test compares accepted against not accepted in the two arms. When its p-value is `count_alpha` or more, the cell reads `no reading`. When it is under `count_alpha`, the arm below the floor loses if it has zero accepted outcomes, or if the ratio is outside the band against it. In every other case the cell reads `no reading`. "The arm below the floor loses" reads `loses` when that arm is the toolkit arm and `wins` when it is base.
3. A cost of zero on either side (no usage record in the cell): `no reading`.
4. Otherwise the ratio of the arm cost per accepted outcome to the base cost per accepted outcome decides:

| Exact ratio | Verdict |
|---|---|
| At or under the low edge of the band | toolkit wins |
| At or over the high edge of the band | toolkit loses |
| Between the edges | ties |

The scorer compares the ratio as an exact fraction: arm tokens times base accepted, over arm accepted times base tokens, against the band edges written as decimals. A ratio on an edge reads the same whatever the size of the totals. For 35 accepted outcomes against 21, equal totals of 50 tokens and equal totals of 50,000 both give a win at the edge 0.6. The printed ratio stays the float quotient of the two costs per accepted outcome.

A ratio decides alone only when both arms have the floor or more. The band was set from A/A resamples with the floor on both sides, so a ratio over a smaller count has no registered noise band. Under the count rule the counts must differ beyond noise first, and the verdict can only go against the arm with fewer accepted outcomes. So a toolkit arm that accepts 10 runs of 150 against 140 for base reads `loses` when its tokens per run are near those of base (ratio 14.0), and it does not read `no reading`. The count rule does not see cost per run: if that arm used under about one eighth of the base tokens per run, its ratio falls under the high edge and the cell reads `no reading`.

The count rule is stricter than the band on purpose, so that it adds almost no reading to an A/A pair (limit 8 has the numbers). The price is a gap just under the floor. With equal tokens per run and 50 runs per arm, 20 accepted against 35 reads `loses` (ratio 1.75, both arms at the floor), 19 against 35 reads `no reading` (Fisher p 0.0024, not under 0.001), and 15 against 35 reads `loses` (p 0.00012). The gap is the same in both directions, so it favors no arm.

The A/A control applies the same rule to the `aa` arm on one harness. The control holds when every registered track has an A/A reading and each reading is `ties` or `no reading`. A registered track with no A/A runs or no base runs breaks the control. The report names the `no reading` tracks. A track whose A/A cell reads `no reading` gets no track verdict, and when the control does not hold no track of that harness gets one: the report prints `no reading` with the note "no verdict" in place of the verdict and keeps the ratio. `wv_score_read.withhold_verdicts` applies `verdict_ok` to the readings. If the control does not hold, the scored runs are invalid and the band does not move.

The expected slots are every harness, arm of that harness, scored fixture, track, and rep in `protocol.json` and `tasks.json`. A slot is filled when its last attempt is scored, or when it used all its attempts (`wv_budget.slot_finished`, the same rule that stops the runner). A slot whose last attempt is void with attempts left is not filled. The run is complete when each expected slot is filled and no scored row has a judge fault. For a frozen run, every scored Codex attempt that is neither void nor timed out also needs matching provider model evidence. The report prints the count. When the run is not complete, the release gate line reads `no reading: the run is not complete`, and under a frozen protocol the report prints no verdict table.

## Splits by task tag and by correction type

`splits.json` registers two more readings of the same scored runs. It freezes with the task set, and `wv_splits_check.validate` checks it against `tasks.json`. The check rejects a tag or a rating that is not a registered tag.

**Task tag.** Each scored task carries one tag for what the toolkit adds to it:

| Tag | Meaning |
|---|---|
| `procedure` | The toolkit restates a codifiable best practice the base model can already follow. |
| `judgment` | The toolkit supplies when, why, or which: a selection or a decision in context. |

Two raters tag every task before any scored run: the harness author, and a subagent that reads only the task texts and the two definitions. `splits.json` holds both ratings, the agreement count, and a written resolution for each task where they differ. The report applies the verdict rule and the band to the runs of each tag, next to the split by track, and it shows the A/A control by tag. A toolkit win on `procedure` tasks is weak evidence for a release, because the base model absorbs that value. A win on `judgment` tasks is the release-grade evidence, so the release gate line of the report comes from the `judgment` split.

The tag of a task is constant inside a track, because a track has one prompt template. So the tag split is a grouping of tracks, and it rests on one rating per track. The gate line reads the toolkit arm against base on the pooled runs of the `judgment` tasks. Beside it the line lists the verdict of each `judgment` track on each harness, and the `judgment` reading under the tags of the second rater. `splits.json` states the limits of the tagging under `tagging.limits`. The correction counts are descriptive: no verdict comes from them. They are not the rework items of the track tables: a rubric item with no judge result is a rework item but adds no correction.

**Correction type.** No human reads an unattended run, so minutes stay `NOT MEASURED`. The proxy counts the corrections that a human owes after each scored run:

| Type | Counted as |
|---|---|
| `approval-only` | One per accepted run: the human only approves |
| `procedure-fix` | One per failed check or failed rubric item that the frozen mapping gives this type |
| `technical-or-system-decision` | One per failed check or failed rubric item that the frozen mapping gives this type |
| `unclassified` | One per run that is void, or that is not accepted and has no failed item on record |

The mapping from each check and each rubric item to a type is in `splits.json`. No run is classified without it. An arm that lowers corrections by turning the human into an approver is not a win. An arm that removes `procedure-fix` corrections and leaves the `technical-or-system-decision` corrections with the human is the win. The report shows the counts per type per arm.

## Before the freeze

Two commands set and test the frozen items on data that is not scored.

`wv_pipeline.py calibrate` tests the rubric. The judge grades each fixture's reference deliverable, which must pass every item. It also grades the reference of another fixture for the same track, which has the right shape and the wrong content, and must fail at least one item. A rerun of `calibrate` reuses a stored `judge.json` only when it has no fault and its digest matches the judged inputs: the rubric, the judge model and effort, the judge command, the prompt, and the deliverable. `wv_pipeline.py judge` works differently. It skips every attempt that already has a `judge.json` with no fault. It does not check the judge model or the effort. A new judge configuration needs a new run folder.

`wv_pipeline.py spread` sets the band. `--acceptance {gated,judged}` is required: the gated band evidence uses `--acceptance gated`. It resamples the `base` runs of the pilot into two groups of the registered size, many times, and reads the ratio of each pair. It prints the quantiles of the ratio, read with a floor of one accepted outcome so that every draw with a quotient enters. Each `--band LO HI` pair adds the share of draws where every track holds under that candidate band, with the registered floor and count level. The band must sit outside the ratios that one arm gives against itself.

Human correction minutes are `NOT MEASURED`. The registered proxy is rework items: the count of failed checks plus failed rubric items in a run. The section "Splits by task tag and by correction type" above gives a second measure, the corrections by type. The two can differ. Rework items count a rubric item with no judge result as failed. The corrections by type add nothing for such an item, and count a run that is void, or not accepted with no failed item on record, as one `unclassified`. So the corrections can be fewer than the rework items of the track tables.

## Freeze

One commit freezes the task set, the rubric, the judge prompt and model, the stopping rule, the band, the model ids, the arm commit, and the hashes of the harness files. That commit lands before the first scored run. The report cites it. A later change to a frozen item voids the scored runs, with no exemption for a named file. The next scored run then needs a new freeze.

`wv_freeze.py write` sets `status` to `frozen` in `protocol.json` and adds a `frozen` block with five keys. `protocol` is a hash of the protocol fields. `files` is the hash of every file a scored run depends on. Those files are the task set, the splits, the fixtures (`fixture.json` and every part file), and the code that builds the arms, runs, observes, checks, judges, and scores. `digest` is one digest over those file hashes. `lean_builder_sha256` is the hash of `scripts/build_lean_plugin.py`. `row_protocol_sha256` requires attempts and scored rows to carry the hash of the exact protocol file used to run them. `wv_freeze.py check` names each file or field that differs afterward. It also names a `digest` that does not match the stored `files`. A test runs the same check at every commit and counts each problem line of the protocol and of the files under `evals/workflow_value/`, and a `frozen` block without the builder hash. Ten files stay outside the manifest. The report text code, the report input check, and the probe code produce no scored row. `UNFROZEN` in `wv_freeze.py` names each of them: `wv_report.py`, `wv_report_publish.py`, `wv_report_sections.py`, `wv_report_cost.py`, `wv_report_tables.py`, `wv_report_notes.py`, `wv_replicate.py`, `wv_replicate_tables.py`, `wv_report_inputs.py`, and `wv_probes.py`. `wv_report_gate.py`, `wv_report_state.py`, and `wv_report_cells.py` are inside: they compute coverage, the band, the costs per cell, every reading, the A/A control, and the release gate line from the rows, the protocol, the tasks, and the splits (`wv_report_cells.evidence`). The report text code decides no verdict and no ratio. It prints those values and adds up counts, tokens, and dollars for display, and a test fails when it calls a scoring function. The command runner is `forge/runner.py`, a file of the manifest. Tests import the runner directly. No harness file imports a module of the `tests` package. `scripts/build_lean_plugin.py` builds the lean arm and stays outside the manifest. The freeze records its hash in `frozen.lean_builder_sha256`, and `wv_freeze.py check` names a builder that differs.

What the freeze binds on `main`, and what it does not:

- The freeze test at every commit, and so the pytest job, fails when a file of the manifest differs or is missing, when a file under `evals/workflow_value/` that a manifest pattern matches is not registered, when a protocol field differs, when `frozen.digest` does not match the stored hashes, or when the `frozen` block lacks the manifest, or lacks the builder hash while the builder file is present (`tests/evals/test_workflow_value_freeze.py`, `tests/evals/test_workflow_value_freeze_commit.py`). These checks apply only while `status` is `frozen`. For a protocol with another status `wv_freeze.py` gives no problem line, so a change that sets `status` to `draft` keeps the freeze test and `wv_freeze.py check` green. A draft is the state between two freezes. A report of a draft protocol has the line `Status: protocol not frozen. This is a pilot, not a scored run.`, and `wv_freeze.py write` sets `status` to `frozen` again.
- The freeze test at every commit does not fail when `scripts/build_lean_plugin.py` changes or is missing. Other work changes that file, so a pull request that edits it keeps the freeze test green. Other tests of the repository test the builder, and those tests still fail when the file is missing.
- While `status` is `frozen`, after a change to the builder, `wv_freeze.py check` prints `scripts/build_lean_plugin.py: changed after the freeze` and exits with code 1. After a change to a file of the manifest, `wv_freeze.py check` names that file. In both states, and only while `status` is `frozen`, `wv_run` exits with code 2 at the start check and starts no attempt, so a new scored run needs a new freeze.
- Neither change touches a stored run. The `frozen` block of run 1 and run 2 holds a `runner_sha256` key from the freeze code of those runs, which the freeze code of this branch no longer writes. `arm_commit` in the `protocol.json` of a run folder stays the record of the commit that built its lean arm. `frozen.lean_builder_sha256` in the `protocol.json` of run 2 stays the record of the builder script of run 2. The `frozen` block of run 1 holds no builder hash: the freeze stores that hash from run 2 on (`run-2/registration.md`, "Behavior changes in frozen files").
- One file of the manifest, `wv_run_start.py`, changed after the freeze of run 2 (freeze commit `761938d122`, 2026-12-15): it got the plan checks that "Run it" below gives. A hash pin in the freeze test let that one change pass for a time. The pin is removed. The protocol is a draft until the next freeze, and the next scored run uses that freeze. Run 2 stays in the report as a prior run under its own freeze.

The runner binds each run folder to one protocol hash and one manifest. It refuses a run folder that holds attempts of another protocol, and it refuses to start when a frozen file differs. The stopping rule is in `protocol.json`: the run stops when every expected slot is filled, the number of reps does not change after the freeze, no verdict is read before the run is complete, and the scorer runs one time on the complete run. If the A/A control does not hold, the scored runs are invalid: the band does not move, and a new run needs a new freeze commit.

## Files

[`MODULES.md`](MODULES.md) lists every file of the harness with one line each: the data files, the fixture code, the stand-in forge, the runner, the scorer, and the report code. The freeze section above says which of them a freeze covers.

## Run it

**Plan checks.** A run refuses four plans: a `--reps` value below 1, a `--fixtures` name or a `--tracks` name that `tasks.json` does not list (for fixtures, the scored and the pilot ones), and a plan that holds a slot two times. It prints one error line for each problem and exits with code 2 (`wv_run_start.plan_errors`). An unknown `--harness` name or an unknown `--arms` name (one that no harness lists) has its own check, `selector_errors`, with the same exit code. The run makes these checks before the start checks, so it builds no asset, writes nothing to `--out`, and starts no attempt. `--dry-run` makes the same checks: it prints the error lines and exits with code 2 instead of the plan. With no error it prints each slot name and the slot count, and exits with code 0. A plan with no slot prints `0 slots` in a dry run. A real run stops on it with the line `the filters select no slot` and exit code 2. `--reps 0` gives an error line, not the registered reps. Without `--reps`, the dry run prints every registered rep, which is 1,750 slots with the default task set (measured 2026-12-18 at commit `921e87b3e4`).

The runner needs `ANTHROPIC_BASE_URL` and `ANTHROPIC_AUTH_TOKEN` for a provider that serves the registered models. It needs `bwrap`, coreutils `timeout`, and the registered versions of `claude`, `codex`, and `jq` on the path. The stand-in forge answers `--jq` filters with the host `jq`. The repository, the run folder, and the cache must sit under the home folder, because the jail hides only the home folder. The operator controls the cache. The run jail binds its contents read-only. Cache layout and pytest version checks establish compatibility, and do not verify the cached bytes against their original assets.

```bash
uv run --frozen python -m evals.workflow_value.wv_fixture_pack validate
uv run --frozen python -m evals.workflow_value.wv_freeze check
uv run --frozen python -m evals.workflow_value.wv_run run --out <runs> --dry-run
uv run --frozen python -m evals.workflow_value.wv_run run --out <runs>
uv run --frozen python -m evals.workflow_value.wv_pipeline confirm-models --runs <runs> --served <served.json>
uv run --frozen python -m evals.workflow_value.wv_pipeline judge --runs <runs>
uv run --frozen python -m evals.workflow_value.wv_pipeline rows --runs <runs> --out <report>/run-<N>/runs.jsonl
git show <freeze sha>:evals/workflow_value/protocol.json > <report>/run-<N>/protocol.json
uv run --frozen python -m evals.workflow_value.wv_report --rows <report>/run-<N>/runs.jsonl --protocol <report>/run-<N>/protocol.json --notes <notes> --out <report>/run-<N> --csv <report>/run-<N>/tasks.csv --freeze-commit <freeze sha> --date <YYYY-MM-DD>
uv run --frozen python -m evals.workflow_value.wv_replicate --run "<label>|<report>/run-<N>/runs.jsonl|<report>/run-<N>/protocol.json|<freeze sha>" --run "<label>|<report>/run-<M>/runs.jsonl|<report>/run-<M>/protocol.json|<freeze sha>" --record <label> --notes <notes> --date <YYYY-MM-DD> --out <report>/report.md --link "<label>|run-<N>/report.md"
uv run --frozen python -m evals.workflow_value.wv_probes overhead --out <probes>
uv run --frozen python -m evals.workflow_value.wv_probes chain --out <probes>
```

`wv_report` writes one run to a folder. `report.md` holds the header, the summary, the verdict per workflow track, a list of the other files, and the limits. `splits.md` holds the two registered splits. `claude.md` and `codex.md` hold the cost per track, the A/A control, and the per-task table of each harness. `record.md` holds the method, the routing table, validity, discarded attempts, and the token breakdown. Each file is 300 lines or fewer and renders with the title and the header line; `test_every_part_is_short_and_starts_with_the_title_and_the_same_header_line` in `tests/evals/test_workflow_value_report_parts.py` checks both on the parts of a sample report. A run that is not complete under a frozen protocol gets only `report.md`. The publisher serializes writers for one output folder, stages every part, removes stale owned parts, and publishes `report.md` last. The index contains an invisible inventory comment that records ownership for future regeneration. The notes `status.md`, `summary.md`, `method.md`, and `limits.md` come from the folder named by `--notes <dir>`, not from the output folder. The notes folder of the paired report `evals/reports/workflow-value-paired-2026-12-15/` is not committed. The prose of its `report.md` is the only copy, so the command above does not rebuild that file: edit the committed prose in place, and write a notes folder before a new run is replicated. `status.md` is shown under the header line of `report.md`. Each run folder also holds `protocol.json`, a copy of the protocol of that run at its freeze commit, so the report can cite `frozen.digest` after the live `protocol.json` moves on. With a frozen protocol, `wv_report` exits with code 2 and writes nothing when the protocol fields differ from `frozen.protocol`, or when `--tasks` or `--splits` does not match the hash in the `frozen` block. It also exits with code 2 for a row outside the registered slots, such as a `rep` above `reps`, a fixture that is not scored, or an arm that the harness lacks, and `wv_replicate` does the same for each run. With a draft or a frozen protocol, `wv_report` exits with code 2 when a row has no `requested_model` or a `requested_model` that is not the model the protocol registers for its harness, and `wv_replicate` does the same for each run. Both reject rows whose recorded protocol hash differs from the supplied file. Freezes written with `row_protocol_sha256` also reject rows with no hash. Prior runs without the field remain readable under their original protocol.

`wv_replicate` compares two runs of the same experiment in one file. It scores each run alone and never pools their rows. Each run has its own freeze commit. It exits with code 2 when the protocols differ outside the `frozen` block, or when an input file or the `--notes` folder is missing. It also exits with code 2 for a protocol that is not frozen, for a run whose protocol fields differ from `frozen.protocol` or whose `frozen` block lacks that digest, and for a run whose `frozen` block lacks a hash of `tasks.json` or `splits.json` or holds a hash that the `--tasks` or `--splits` file does not match. The run of record is named with `--record`. The other run is the prior run.

Before the freeze:

```bash
uv run --frozen python -m evals.workflow_value.wv_pipeline calibrate --runs <calibration>
uv run --frozen python -m evals.workflow_value.wv_pipeline spread --rows <pilot>/runs.jsonl --acceptance gated --size <runs per arm per track>
```

`<served.json>` maps each session id to `{"models": [...], "tokens": N, "errors": N, "efforts": [...]}` from the provider log. The log can lag a run by about a minute, so export it after the last run ends. A rerun of `wv_run.py run` with the same `--out` skips every slot that needs no more attempts and never reuses an attempt folder. Concurrent invocations serialize each slot in the same run folder before checking its retry budget. The runner exits 0 when every slot has a scored run, 1 when a slot is still void, 2 on a failed start check, a run with an unresolved attempt or failed record finalization, or when the filters select no slot (`--dry-run` skips that check), 3 when the breaker stopped a harness, and 130 on an interrupt. A launch with `launch.pending` and no `record.json` may have spent tokens. The runner stops on that slot until its attempt is recovered. An interrupt cancels the slots that did not start. The slots in flight keep running to their end, and each may use its remaining attempts. The process exits when they end. A cut-off attempt would spend tokens that no record holds.

Served-model export. `wv_served.py` builds `<served.json>` from the hub log, so no one writes it by hand:

```bash
uv run --frozen python -m evals.workflow_value.wv_served sessions --runs <dir>
# Run the query below in the hub ClickHouse with the ids from the first command and the UTC start and end of the run.
# Save the JSONEachRow output as <rows>.
uv run --frozen python -m evals.workflow_value.wv_served export --rows <rows> --out <served.json>
```

```sql
SELECT session_id, groupUniqArray(model) models, sum(input_tokens+cache_read_tokens+cache_write_tokens+output_tokens) tokens, countIf(is_error) errors, groupUniqArray(effort) efforts FROM hub.requests_meta WHERE ts BETWEEN '<start>' AND '<end>' AND session_id IN (<ids>) GROUP BY session_id FORMAT JSONEachRow
```

On 2026-12-18 this query matched the token count of the harness for 10 of 10 pilot sessions. `export` refuses, with exit code 2 and no file written, a row that is not a JSON object, an empty or repeated `session_id`, a `models` or `efforts` value that is not a list of text, and a `tokens` or `errors` value that is not an integer of 0 or more.

The tests use no model and no network:

```bash
uv run --frozen pytest tests/evals -k workflow_value -q
```

## Limits

1. The fixtures are small Python packages with one pull request each. A result here does not predict a large repository.
2. Both harnesses run with permission prompts off, inside a jail. An interactive session differs.
3. The stand-in `gh` covers the call shapes the shipped scripts use. Each run logs the calls it could not answer, and the report counts them per arm.
4. A skill start on Codex is a file read, because Codex has no skill call event. The two harnesses are not compared with each other.
5. The jail has no network of its own, and its one route out is the relay to the registered endpoint. A run can send any request to that host and port through the relay, and the hop from the harness to the endpoint is plain `http`. The relay refuses an endpoint that is not on a loopback address (`localhost`, 127.0.0.0/8, `::1`), so the provider token does not cross a network in cleartext (`wv_relay.parse_endpoint`). A run cannot reach another host, a loopback port of the host, or an abstract Unix socket of the host.
6. The observer runs the pushed code inside the same jail boundary as the run, without the network and without the provider key. The check command and the hidden tests run in an isolated interpreter that reads no pushed config, and a pass needs a pytest summary line. The code under test still runs in the process of the test runner, so a run that prints a false summary line on purpose is not detected. The check for changes to public test definitions applies to `babysit-pr`. The `respond-review-comments` track also uses hidden checks. Those checks share an interpreter with the submitted code during grading, after the model session ends.
7. The agent process holds the provider key, because the CLI needs it. Run folders are not committed, and the committed rows hold no key.
8. The count noise in the original registration depends on the token totals used in the calculation. For two independent arms with 50 runs each and acceptance probability 0.57, summing the binomial probabilities of all count pairs that the frozen scorer calls a win or loss gives 0.245897 percent at 50 tokens per arm and 0.221790 percent at 50,000. The registered 0.22 percent is not a general upper bound. The report shows A/A results by tag because the release gate reads those cells.
9. The judge is one model with one prompt. No test checks if the judge can guess the arm from a deliverable.
10. The verdict uses total tokens with no price weights. The report shows the token parts so that a reader can apply prices.
11. `git push` writes the bare repository as the agent, so `remote.git/` stays writable for the run, except `config`, `hooks`, `info`, and `objects/info`. A run can still create a file in `remote.git/` that git reads and that does not exist at the start (a `commondir` or `gitdir` file), because the jail locks only paths that exist. Every host git call on the remote (`forge/remote_git.py`, used by the forge server, the CI export, and the scorer in `wv_fixture.py`) sets `GIT_COMMON_DIR` to `remote.git`, so git ignores a planted `commondir` file. The call turns off hooks and the file system monitor, reads no system or global config, and runs every `git diff` with `--no-ext-diff --no-textconv`. The server also refuses a call, and the scorer raises, when `remote.git/commondir`, `remote.git/gitdir`, or `remote.git/objects/info/alternates` exists. The refused call exits with 126 and the call log holds a row of kind `refused`. The isolation probe check `records.remote.commondir` tries the create from inside the jail and passes when the create fails or the next forge call is refused. Not covered: a program set in `remote.git/config` itself, which the jail locks read-only, and the observer git calls in `wv_sourcediff.py`, which run inside the observer jail. The isolation pattern still finds a run that names `remote.git/` or the forge files.
12. The isolation scan reads the first 2000 characters of each Codex child tool call. A matching path after that point is not found, and the run is not marked as an isolation hit.
13. The probe record `isolation-probe.json` holds the SHA-256 of the whole `protocol.json` file (`wv_run.py` hashes the file, not its fields), the UTC time, and each check. Each `run` start writes the file again in its `--out` folder and replaces the earlier record, so no record carries over from another start or another freeze.
14. The observer detects links, not config redirects. A `core.worktree` setting, an `objects/info/alternates` file, or a `gitdir:` line that the run writes is data that git reads, and the observer does not check it.
