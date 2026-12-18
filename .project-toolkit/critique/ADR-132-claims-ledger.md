# ADR-132 Claims Ledger

Each row is a factual claim in ADR-132, the command or source that checks it,
and the result. Each check ran in the authoring session on 2026-12-18 in the
working tree at `909ba15c44`. `REPORT` stands for
`evals/reports/workflow-value-paired-2026-12-15`, and `WV` for
`evals/workflow_value`.

| # | Claim | Kind | Check | Result |
|---|---|---|---|---|
| 1 | ADR-058 "Scope" says freeform output needs "a different methodology not covered by this ADR" | quote | `sed -n '104,106p' .project-toolkit/architecture/ADR-058-agent-eval-discipline.md` | VERIFIED |
| 2 | ADR-058 "Scoring Discipline" rejects an LLM judge as the gated signal and allows an advisory sidecar | quote | same file, lines 154 to 158 | VERIFIED |
| 3 | ADR-057 compares one prompt at two commits; ADR-058 compares an agent prompt with a naive baseline | quote | ADR-058 lines 42 to 49, table "Distinction from ADR-057" | VERIFIED |
| 4 | ADR-075 compares an agent with a skill | quote | title line 12 of `ADR-075-form-factor-eval-methodology.md` | VERIFIED |
| 5 | No ADR other than this one names the workflow-value harness | absence | `grep -rl -i "workflow.value\|workflow_value" .project-toolkit/architecture/` returns ADR-132 only | VERIFIED (scope: `.project-toolkit/architecture/`) |
| 6 | The five tracks and the Markdown deliverable of each | path | `WV/README.md` lines 11 to 17 | VERIFIED |
| 7 | 1750 of 1750 scored runs pass every deterministic check, in run 1 and in run 2 | count | scratch script over `REPORT/run-1/runs.jsonl` and `REPORT/run-2/runs.jsonl`: last attempt of each slot, all values of `checks` true, not void, no timeout, no isolation hit | VERIFIED (session measurement: 1750 and 1750) |
| 8 | Runs not accepted failed a judge item only: 127 in run 1, 116 in run 2 | count | same script: 1750 minus accepted rows (1623 and 1634) | VERIFIED (session measurement) |
| 9 | Removal of the judge term changes 0 of 15 verdict cells and 0 of 10 A/A control cells in each stored run | count | the verdict of each cell, read two times with `wv_score_runs.track_costs` and `wv_score_read.read_pair` on the rows of both runs: one time with the stored `accepted`, one time with the checks, void, timeout, and isolation terms only (2026-12-18); two review seats repeated the count | VERIFIED |
| 10 | One run of the protocol is 1750 slots, and each scored slot gets one judge call | count | `wv_score_runs.expected_slots` gives 1750; `WV/wv_pipeline.py` `run_judge` makes one judge pass for each attempt that is not void; `REPORT/report.md` line 124 gives 1750 judge requests for each run from a provider log that is not in the repository | VERIFIED for the slot count and the code path; the request count rests on the report |
| 11 | A review of pull request #8146 on 2026-12-18 found no ADR for the harness | behavior | `/review` round 1, architect axis, at `04e012005b` (scratch record of the session, not in the repository) | UNVERIFIED for a reader of the repository |
| 12 | Acceptance needs every check, every rubric item of the judge, and no void, timeout, or isolation hit | behavior | `WV/README.md` lines 101 to 105; `WV/wv_score_runs.py` lines 19 to 29 (checks and rubric); `WV/wv_pipeline_rows.py` lines 44 to 46 and 88 (void, timeout, isolation) | VERIFIED |
| 13 | The judge sees the task, the deliverable, the rubric, and the diff for a track with `judge_context` `diff`; never the arm, the harness, or the transcript; names are removed | behavior | `WV/README.md` line 109; `WV/wv_judge.py` lines 160 to 172 | VERIFIED |
| 14 | The judge model and effort are protocol fields: `claude-opus-5-5`, `high` | path | `WV/protocol.json`, key `judge` | VERIFIED |
| 15 | Calibration: 60 cases, 0 read wrongly, at `00007bd5cb` (2026-12-15) | quote | `REPORT/run-2/registration.md` line 94 | VERIFIED |
| 16 | Each harness has an `aa` arm; an A/A reading outside the band makes the scored runs invalid | quote | `WV/protocol.json`, keys `harnesses` and `stopping_rule` | VERIFIED |
| 17 | No report table gives the verdict without the judge term | absence | `grep -rn -i -E "checks only\|without the judge\|judge term" WV/*.py WV/README.md` returns 0 lines | VERIFIED (scope: `WV/*.py` and `WV/README.md`) |
| 18 | A run without `bwrap` on PATH does not start | behavior | `WV/wv_jail.py` lines 119 to 124 | VERIFIED |
| 19 | The run jail keeps the host network, and a run can write the forge state under `state/` | quote | `WV/README.md` lines 42 and 48, limits 5 and 11 | VERIFIED |
| 20 | The observer jail has no network and no provider key | quote | `WV/README.md` line 44 | VERIFIED (README text) |
| 21 | The stand-in `gh` answers from local state, computes check runs from the pushed head, and records unsupported calls | quote | `WV/README.md` line 32, limit 3 | VERIFIED (README text) |
| 22 | The freeze holds the task set, rubric, judge prompt and model, stopping rule, band, model ids, arm commit, and file hashes; 81 files in the manifest | count | `WV/README.md` line 180; `len(protocol["frozen"]["files"])` gives 81 | VERIFIED |
| 23 | A test fails at each commit where a frozen file differs from the manifest | behavior | `tests/evals/test_workflow_value_freeze.py`; a change to `wv_score.py` failed 1 of 36 freeze tests in the session | VERIFIED (session probe) |
| 24 | `forge/proc.py`, `wv_fixture.py`, and `wv_observe.py` import `tests.bash_runner` at module level; `wv_sourcediff.py` imports a type from it | path | `grep -rn "from tests\|import tests" WV --include=*.py` | VERIFIED |
| 25 | `wv_run_start.py` changed after freeze commit `761938d122` | behavior | `uv run --frozen python -m evals.workflow_value.wv_freeze check` prints that file, "1 problems" | VERIFIED |
| 26 | Two run reports and the paired report say "v0.7.0 stays a draft" | quote | `grep -n "stays a draft" REPORT/report.md REPORT/run-*/report.md` | VERIFIED |
| 27 | Human correction minutes are `NOT MEASURED` in both stored runs | quote | `REPORT/report.md` Limits | VERIFIED |
| 28 | No test checks if the judge can guess the arm | quote | `WV/README.md` limit 9 | VERIFIED (README text) |
| 29 | The judge records hold no served model; for run 1 the model is not confirmed | quote | `REPORT/run-1/report.md` line 82 | VERIFIED |
| 30 | `tests/AGENTS.md` describes `evals/` as "ADR-058 agent-vs-baseline" | quote | `tests/AGENTS.md` line 54 | VERIFIED |
| 31 | Epic #5456 uses the words "deterministic acceptance" | quote | `get_issue_context.py --issue 5456`, body | VERIFIED |
| 32 | Run 1 is a prior run because a code review changed frozen files after it | quote | `REPORT/report.md` line 13 | VERIFIED |
| 33 | Alternative rows on Docker, a live forge, and human grading state design reasoning, with no measured cost | behavior | none | NOT RUN (reasoning, no measurement) |
| 34 | After a failed A/A control the gate line says the scored runs are invalid | quote | `WV/wv_splits_gate.py` lines 105 to 109 | VERIFIED |
| 35 | After a failed A/A control the report still prints each track verdict | behavior | `WV/wv_report.py` lines 166 to 168 withhold the verdicts only when `wv_report_gate.withhold_verdict` is true; `WV/wv_report_gate.py` lines 137 to 143 return true only for a frozen protocol with an incomplete run | VERIFIED |
| 36 | `wv_freeze.py write` reads no calibration record | behavior | `WV/wv_freeze.py` lines 229 to 246 | VERIFIED |
| 37 | `wv_freeze.problems` returns no line unless the status is `frozen` | behavior | `WV/wv_freeze.py` lines 131 to 132 | VERIFIED |
| 38 | The jail locks only `bin/`; `state/` holds the call log, the store, and `state/ci/<sha>.json` | behavior | `WV/wv_jail.py` lines 155 to 156; `WV/forge/gh_stub_store.py` lines 219 to 222 | VERIFIED |
| 39 | The host `PATH` follows the stand-in `bin/` in the run environment, and no forge token passes through | behavior | `WV/wv_arms.py` lines 113 to 117 and line 69 | VERIFIED |
| 40 | The freeze stores the hash of `tests/bash_runner.py` and of `scripts/build_lean_plugin.py` outside the manifest | behavior | `WV/wv_freeze.py` lines 242 to 243 | VERIFIED |
| 41 | The commit test has an exemption for `wv_run_start.py` | path | `tests/evals/workflow_value_freeze_support.py`, `REVIEWED_AFTER_FREEZE` | VERIFIED |
| 42 | Both CLIs run with permission prompts off | quote | `WV/README.md` line 36 and limit 2 | VERIFIED |
| 43 | Freeze commit `761938d122` is the freeze of run 2 | behavior | `git log --format='%h %s' -1 761938d122` gives "chore(evals): freeze the workflow-value protocol for run 2" | VERIFIED |
| 44 | ADR-069 names the Program 1 milestone as its revisit condition | quote | `ADR-069-context-corpus-is-the-product.md` line 168 | VERIFIED |
| 45 | `handles_constraint` of `plan-feature` causes 114 of 127 judge rejections in run 1 and 106 of 116 in run 2 | count | failed `judge` items of the last attempt of each slot in `REPORT/run-1/runs.jsonl` and `REPORT/run-2/runs.jsonl` (2026-12-18) | VERIFIED |
| 46 | On fixture `ratelimit`, 70 of 70 `plan-feature` runs fail in each run, in all 7 arm cells | count | same rows, grouped by harness and arm (2026-12-18) | VERIFIED |
| 47 | Rejections per arm are flat, the A/A arm included | count | same rows: run 2 Claude `aa` 11, `base` 15, `lean` 13, `toolkit` 11 of 250; Codex `aa` 23, `base` 23, `toolkit` 20 of 250 (2026-12-18) | VERIFIED |
| 48 | Three tracks have outcome checks and two have shape checks | behavior | `checks` of each track in `WV/tasks.json` | VERIFIED |
| 49 | ADR-087 measured another judge on identical text two times: 13 of 24 tasks moved | quote | `ADR-087-held-out-validated-improvement.md` lines 622 to 632 | VERIFIED |
| 50 | ADR-127 makes evals the gate for a rewrite of a skill | quote | title of `ADR-127-workflow-skills-are-script-drivers.md` | VERIFIED |
| 51 | The band is a registered constant from resamples of pilot F, with a pool of 10 runs of one fixture for a cell | quote | `WV/protocol.json` band block; `REPORT/run-1/registration.md`, "Band evidence" and its first limit | VERIFIED |
| 52 | A track whose A/A cell reads `no reading` counts as inside the control | behavior | `WV/wv_score_read.py` lines 181 to 185: `holds` fails only for `outside` or `missing` | VERIFIED |
| 53 | A judge record holds no digest, and `judge` reuses a stored record with no fault | behavior | `WV/wv_pipeline.py` lines 143 to 163 | VERIFIED |
| 54 | The sanitizer removes arm folder names, model and vendor names, skill file paths, and four words; not a bare skill name | behavior | `WV/wv_judge.py` lines 36 to 47 | VERIFIED |
| 55 | A run can write the Codex rollout files that hold its token counts | quote | `WV/wv_rollouts.py` lines 19 to 24 | VERIFIED |
| 56 | The observer does not read `state/ci` | absence | `grep -n 'state/ci\|"ci"' WV/*.py WV/forge/*.py` gives two hits, both in the stand-in (`forge/gh_stub_store.py` line 219, `forge/gh_stub_checks.py` line 122); scope: those two folders | VERIFIED |
| 57 | The run has a fresh `HOME` and `GH_CONFIG_DIR` | behavior | `WV/wv_arms.py` lines 111 to 124 | VERIFIED |
| 58 | The observer reads the deliverable through a link, inside a jail that binds the fixture folder | behavior | `WV/wv_observe.py` lines 88 to 90 (`is_file` and `read_text` follow a link) and lines 136 to 141 (bind of `HERE`) | VERIFIED by reading; no test ran it |
| 59 | No probe checks the jail properties | absence | `grep -n 'unshare-net\|egress\|loopback\|abstract' WV/*.py`: one hit, the `--unshare-net` flag in `wv_jail.py`; scope: `WV/*.py` | VERIFIED |
| 60 | Five stored `ratelimit` plan deliverables name the refill risk and do not prevent it, and the judge gives one reason for each | behavior | five run folders of run 2 outside the repository (`judge.json` notes and deliverable text), read 2026-12-18; one review seat read all 70 notes | VERIFIED from a source outside the repository |

## Gate results

Results of the `adr-generator` exit gates, 2026-12-18.

| Gate | Result | Record |
|---|---|---|
| 1. Claims ledger | VERIFIED | 44 rows at the hand-off. Row 33 is design reasoning with no measurement and stays `NOT RUN`. Rows 45 to 60 cover text that round 1 of the review added. Round 1 gave four gate escapes (rows 9, 10, 11, 17); the debate log lists them. |
| 2. Documentation accuracy | VERIFIED after correction | One `general-purpose` agent (model `sonnet`) ran Phase 4 of `technical-writing` `references/doc-accuracy.md` on the draft. It returned 10 findings. The author read the cited code for each one, confirmed all 10, and changed the record. Rows 34 to 41 hold the evidence. |
| 3. Self-consistency | VERIFIED after correction | The author compared each Decision item with each other item and with Consequences. Two conflicts: rule 7 promised a verdict for each track while rule 3.4 withholds it after a failed control; rule 3 forbids a judge term in a harness that lacks a condition while runs 1 and 2 lack rule 3.5. Rule 7 now names the complete run with a control in the band. The Implementation Notes now say that runs 1 and 2 are older than the record. |
| 4. Refuting seat | VERIFIED | One `analyst` seat (model `haiku`) read rows 1 to 33. It refuted 0 rows. It named one wording error ("at run time" for a module-level import, now corrected) and five claims with no row (now rows 36 and 41 to 44). |
