# Workflow value modules

Every Python file and `AUTHORING.md` of `evals/workflow_value/`, grouped by job. The data files and the `fixtures/` folder have rows too. `tests/evals/test_workflow_value_modules.py` fails when a Python file has no row here. The README links here.

## Data

| File | Role |
|---|---|
| `protocol.json` | The registered settings |
| `tasks.json` | Tracks, prompts, checks, rubrics, fixture lists |
| `splits.json` | The registered task tags and the mapping from each item to a correction type |
| `AUTHORING.md` | The rules for authoring a fixture |
| `__init__.py` | Marks `evals/workflow_value` as a package |
| `fixtures/<name>/` | One packed fixture each: `fixture.json` and the part files `files-1.json`, `files-2.json`, and so on |

## Fixtures

| File | Role |
|---|---|
| `wv_fixture.py` | Loads a fixture, merges its parts, and materializes it as a sandbox |
| `wv_fixture_parts.py` | Splits the file trees into part files of 300 lines or fewer, and merges them back |
| `wv_fixture_tree.py` | Builds the file tree of each variant, writes a tree, and builds the public state |
| `wv_fixture_run.py` | Runs the check command (through `forge/check_runner.py`, which the forge shares) and the hidden tests, in an isolated pytest run |
| `wv_fixture_pack.py` | Packs an authoring folder into a fixture and validates a fixture. It holds the `validate`, `pack`, and `unpack` commands |
| `wv_sourcediff.py` | Tells if a run changed source files in the work clone |

## Stand-in forge

| File | Role |
|---|---|
| `forge/gh_stub.py` | The entry point of the stand-in `gh`, run on the host by the forge server. The `forge/` package is copied into each sandbox |
| `forge/gh_client.py` | The in-jail `gh`: sends the argv and the files of a call to the forge server and prints the reply |
| `forge/gh_stub_remote.py` | The served mode of the stub: file texts come from the request, and `gh pr checkout` goes back to the client |
| `forge/check_runner.py` | The one runner of a fixture check command, with an optional jail wrapper. The harness and the forge share it |
| `forge/gh_stub_args.py` | Argument parser and the `--jq` subset |
| `forge/gh_stub_io.py` | Output, request fields, sandbox paths, and the host `jq` call |
| `forge/gh_stub_store.py` | Files, logs (`read_log_report` counts the lines it drops), the lock file, git calls on the remote (through `remote_git`), and CI evaluation |
| `forge/remote_git.py` | The one place that starts host git on `remote.git`: pins `GIT_COMMON_DIR`, turns off hooks, and names a planted `commondir`, `gitdir`, or `alternates` file |
| `forge/gh_stub_state.py` | The facts of a call and the store that records each write |
| `forge/gh_stub_checks.py` | Check runs, jobs, and logs, derived from the CI result |
| `forge/gh_stub_threads.py` | Review threads and comments |
| `forge/gh_stub_data.py` | The pull request payloads and the edit of a pull request |
| `forge/gh_stub_pr.py` | The `gh pr`, `run`, `repo`, `issue`, `label`, and `auth` commands |
| `forge/gh_stub_api.py` | Matches a `gh api` REST route and dispatches it |
| `forge/gh_stub_routes.py` | The REST route table and its handlers |
| `forge/gh_stub_graphql.py` | The `gh api graphql` queries and dispatch |
| `forge/gh_stub_mutations.py` | The GraphQL mutations and their input parsing |
| `forge/__init__.py` | Marks `forge` as a package, so a sandbox copy of it imports on its own |
| `forge/atomic.py` | The one atomic file write (temp file, then rename), used by the harness and the forge |
| `forge/archive.py` | Tar extraction with a path check on every member |
| `forge/runner.py` | The one `Popen` call site of the forge package and the command runner the tests import directly: `run_command` and `run_attached`. Two in-jail modules call `subprocess` directly, because they cannot import it: `wv_isolation_probe_script.py`, `wv_relay_launcher.py` |
| `forge/proc.py` | Starts each command of the harness and the forge under coreutils `timeout`, through `forge/runner.py` |
| `forge/supervise.py` | Runs one served call as a child subreaper: when the call ends or gets `SIGTERM`, it kills and reaps every process of the call, also one that left the process group |

## Arms and jail

| File | Role |
|---|---|
| `wv_types.py` | Type names for decoded JSON, and the harness error |
| `wv_arms.py` | Builds the launch command and the environment for each arm. It re-exports the jail, the assets, and the rollout lister |
| `wv_assets.py` | Exports the plugin trees at the arm commit, builds the lean tree, and builds the check interpreter |
| `wv_jail.py` | The bubblewrap arguments (own network namespace, no resolver), the narrowest read-only binds, the read-only records (`bin`, `state`, and the remote `config`, `hooks`, `info`, and `objects/info`), and the home check |
| `wv_run_launch.py` | Builds the jailed launch of one run, with the egress relay. A paired run and a probe share it |
| `wv_forge_server.py` | The forge server of one run: a Unix socket, one host process per call under `forge/supervise.py`, a start check. At stop it waits a bound for the calls in flight, ends the rest, and prints a count of refused, failed, and killed calls |
| `wv_forge_entry.py` | One served `gh` call on the host, and the jail wrapper of the check of a pushed commit |
| `wv_relay.py` | The egress relay of a run jail: the endpoint check, the run-private socket folder, and the host server |
| `wv_relay_launcher.py` | The in-jail launcher and the byte bridge that the relay shares. Standard library only |
| `wv_rollouts.py` | Lists the Codex rollout files that are safe to read, and counts the others. A linked `codex-home` or `sessions` counts as unsafe before the walk |

## Run

| File | Role |
|---|---|
| `wv_run.py` | The `run` command: runs the slots, one record per attempt |
| `wv_run_plan.py` | The slot record, the run config, and the plan builder |
| `wv_run_start.py` | The plan checks, the start checks, and the build of the arm assets |
| `wv_run_exec.py` | Starts the model process, checks the arm, and flags an isolation hit |
| `wv_isolation_probe.py` | The isolation probe of a run start (ADR-132 rule 4, properties 1 to 3): one jailed run per harness, no model, and the record `isolation-probe.json` |
| `wv_probe_breaker.py` | Stops the probes of a harness after a run of failed probes |
| `wv_isolation_probe_script.py` | The program that the probe runs in the jail in place of the CLI. Standard library only |
| `wv_run_ident.py` | The sandbox folder name and the identity fields of an attempt |
| `wv_attempts.py` | The void rule, the breaker, and the start checks |
| `wv_budget.py` | The attempt budget of a slot, which the runner and the scorer share |
| `wv_observe.py` | Reads the sandbox after a run, inside the jail, with no network, and follows no planted link |
| `wv_pushed.py` | Runs the check command and the hidden tests on the head that a run pushed |
| `wv_freeze.py` | The freeze manifest and the binding of a run folder to one protocol |
| `wv_records.py` | Reads and writes `record.json` and `judge.json` |

## Capture, checks, and judge

| File | Role |
|---|---|
| `wv_capture.py` | Parses the Claude Code event stream. It copies parsing that `scripts/eval/_claude_stream.py` also does, on purpose. `scripts/eval/_claude_stream.py` (and `_codex_rollout.py`, `_codex_frames.py` for Codex) is the canonical owner, and this copy follows it: an import would put scored code outside the freeze manifest (`wv_freeze.FROZEN_GLOBS` does not cover `scripts/eval/`) |
| `wv_capture_facts.py` | The facts of one run and the readers that every stream shares |
| `wv_capture_codex.py` | Parses the Codex stream and the rollout files of its threads. It copies parsing of `scripts/eval/_codex_rollout.py` and `scripts/eval/_codex_frames.py` for the same reason as `wv_capture.py` |
| `wv_shellread.py` | Finds the files that a shell command reads as content |
| `wv_checks.py` | Deterministic checks |
| `wv_judge.py` | The blind judge prompt and reply parser |

## Pipeline and calibration

| File | Role |
|---|---|
| `wv_pipeline.py` | The `confirm-models`, `judge`, `rows`, `calibrate`, and `spread` commands |
| `wv_pipeline_models.py` | Joins attempts to the provider log and voids the foreign ones |
| `wv_served.py` | Builds `served.json` for `confirm-models` from a hub log export, and lists the session ids of a run folder |
| `wv_pipeline_rows.py` | Builds the compact scored rows and writes `runs.jsonl` |
| `wv_pipeline_spread.py` | The `spread` command |
| `wv_calibrate.py` | The calibration of the rubric: reference and swapped deliverables through the judge |
| `wv_resample.py` | Resamples one arm against itself to set the band |

## Scoring and splits

| File | Role |
|---|---|
| `wv_score.py` | The verdict rules and the terms. It re-exports the scorer modules |
| `wv_score_types.py` | The band, the totals of one cell, and one reading |
| `wv_score_gate.py` | Gated and judged acceptance of one run, and the cost tokens of one run |
| `wv_score_pairs.py` | Reads the pairs of arms that `protocol.json` registers. `wv_report_cells.pair_evidence` calls it for the report |
| `wv_score_runs.py` | Picks the scored run of each slot, lists the slots a run owes, and totals the cells |
| `wv_score_read.py` | The count rule, the ratio rule on exact fractions, the A/A control, and `withhold_verdicts` |
| `wv_splits.py` | The tags, the correction types, and the corrections by type |
| `wv_splits_check.py` | Checks `splits.json` against `tasks.json` |
| `wv_splits_gate.py` | The release gate line |

## Report and probes

| File | Role |
|---|---|
| `wv_report_gate.py` | Computes run health, the A/A control, and the release gate line (frozen) |
| `wv_report_state.py` | Selects the scored attempts and checks slots, judge results, and required provider evidence for completeness (frozen) |
| `wv_report_cells.py` | Computes the gated cost cells, the readings with the A/A withholding, the advisory judged readings, the cost-only tracks, the dollar readings, the registered pair readings (`pair_evidence`), and the discards, and hands every value over in `evidence` (frozen) |
| `wv_report.py` | The report command. It writes one run as part files in a folder (not frozen) |
| `wv_report_publish.py` | Stages report files, replaces their parts, and publishes the index (not frozen) |
| `wv_report_sections.py` | The sections of a report: verdicts, registered pairs, splits, one harness, validity (not frozen) |
| `wv_report_cost.py` | The cost, verdict, registered pair, and A/A tables (not frozen) |
| `wv_report_tables.py` | The task, routing, validity, and token tables and the per-task CSV (not frozen) |
| `wv_report_notes.py` | The header, coverage, health, and discard text (not frozen) |
| `wv_report_inputs.py` | Checks the inputs of a report: the task and split files and the protocol fields against the hashes of the freeze, the model of each row against the registered model, and the slots (not frozen) |
| `wv_slot_check.py` | Names the rows outside the slots that a frozen protocol owes, so a report refuses them (frozen) |
| `wv_replicate.py` | The command that compares two runs of the experiment in one file. It never pools rows (not frozen) |
| `wv_replicate_tables.py` | The tables of that file: verdict changes with the advisory judged verdict, A/A control, gated and judged accepted outcomes with the cost-only sentence, spend (not frozen) |
| `wv_probes.py` | Prompt overhead per request, and the lean `Skill()` chain probe (not frozen) |
