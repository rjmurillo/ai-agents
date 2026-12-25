# ADR-087 claims ledger

## Initial consultation cap (2026-12-19)

| Claim | Kind | Check | Result |
| --- | --- | --- | --- |
| Three matches the skill path's selection budget. | Quote | ADR-087 Amendment 2026-11-28, item 3 | `sel_budget` defaults to three candidate consultations per skill. VERIFIED |
| The controller accepts only integers from one to three. Both commands share the check. | Behavior | `scripts/eval/_controller_config.py`, `_positive_int` and `load_config`. `scripts/eval/eval_controller.py`, `cmd_policy` and `cmd_run`. | Both commands call `load_config`. See the [CLI eval](ADR-087-debate-log-7.md#cli-eval). VERIFIED |
| The validated cap controls the loop and the gate's first ledger pin. | Behavior | `scripts/eval/eval_controller.py`, `Controller._run` and `Controller._gate`. `scripts/eval/optimize-artifact.py`, `_gate_decision` and `_write_ledger`. | The controller stops at the cap and passes the same value to `gate`. The gate records the supplied cap on the first charge. VERIFIED |
| The ceiling applies per controller run. The standalone gate and its ledger retain their caller-supplied cap. | Behavior | `scripts/eval/eval_controller.py`, `Controller._gate` and `Controller.run`. `scripts/eval/optimize-artifact.py`, gate parser and `_write_ledger`. | The controller sets `EVAL_LEDGER_DIR` under its state directory. The standalone gate pins its supplied cap on the first charge. VERIFIED |

## Amendment 2026-11-25

Verified 2026-11-25 for issue #7642, covering the "Amendment 2026-11-25" text and
`.project-toolkit/analysis/7678-adr-087-trusted-controller-and-null-control.md`.

| Claim | Kind | Check | Result |
| --- | --- | --- | --- |
| Sub-issues #7678 to #7689 are children of #7642, in that order. | Behavior | `gh api repos/rjmurillo/ai-agents/issues/7642/sub_issues --jq '.[].number'` | `7678 ... 7689`, twelve rows. VERIFIED |
| #7678 blocks #7686 and #7687. | Behavior | `set_issue_relationship.py --issue 7678 --relation blocking --target 7686 7687` | Both `linked`, `failed: []`. VERIFIED |
| #7679 and #7682 are closed as completed. | Behavior | `close_issue.py` output | `state: closed`, `reason: completed` for both. VERIFIED |
| #3436 is closed. | Behavior | `gh issue view 3436 --json state` | `CLOSED`. VERIFIED |
| `optimize-artifact.py report` exists and reads the test group. | Path | `optimize-artifact.py` lines 3252-3269 | `sub.add_parser("report", help="read the test group once, at the end")`. VERIFIED |
| The controller runs scorer, `extract`, `split`, and `gate` itself. | Behavior | `scripts/eval/eval_controller.py`, `Controller.score` and `Controller.run` | Each is a subprocess the controller starts. VERIFIED |
| The proposer workspace holds `feedback.json` (step, artifact path, opt results, opt score, consultations left, last decision) and opt task files. | Behavior | `test_proposer_never_sees_a_held_out_id`, `test_accept_keeps_the_candidate_and_reports_one_bit`, `test_opt_task_files_are_copied_and_nothing_else` | 97 of 97 tests pass after the PR #7699 review fixes. VERIFIED |
| Every step exit restores the incumbent before the gate. | Behavior | `test_reject_restores_the_incumbent`, `test_proposer_that_edits_then_fails_leaves_the_incumbent`, `test_artifact_changed_during_scoring_is_refused` | Pass. VERIFIED |
| A planted workspace symlink does not redirect a controller write. | Behavior | `test_planted_feedback_symlink_is_not_followed` | Pass. VERIFIED |
| `deny_paths` is required, and `policy` lists state, config, and `deny_paths`. | Behavior | `test_bad_config_is_refused[deny_paths-value9]`, `test_policy_lists_state_and_task_paths` | Pass. VERIFIED |
| Both reports set `flaky_halt_threshold_crossed: true` and `recommendation: halt-due-to-flakiness`. | Count | Read both `report.json` files | As stated. VERIFIED |
| An edited task-definition path refuses scoring. | Behavior | `test_edited_task_definition_refuses_before_scoring` | Exit 2, no candidate run directory. VERIFIED |
| The gate cap and ledger root come from the launcher config. | Behavior | `Controller.run` passes `config.max_consultations` and sets `EVAL_LEDGER_DIR` to `state_dir/ledger`; `test_state_dir_is_private_and_holds_the_ledger` | Pass. VERIFIED |
| Python cannot stop a same-user process from reading a file. | Behavior | POSIX permission model: mode `0700` restricts other users, not the owner | Stated as a limit, not a property. VERIFIED |
| The hub does not serve `claude-sonnet-4-6`. | Behavior | `claude -p "reply OK" --model claude-sonnet-4-6` | `API Error: 400 unknown provider for model claude-sonnet-4-6`. VERIFIED |
| Both new reports agree on `fixture_set_sha` and `agent_prompt_sha`. | Count | Read both `report.json` files | `f6310eb016cb...` and `dfcb7790a0e8...` in both. VERIFIED |
| Both runs used `claude-sonnet-5-5`, three runs, zero errors. | Count | `model_id`, `per_fixture_pass_rates` lengths, `error_count` | As stated. VERIFIED |
| Agent recall 0.583 and 0.625; baseline 0.729 and 0.708. | Count | `agent_recall`, `baseline_recall` | 0.583333, 0.625, 0.729167, 0.708333. VERIFIED |
| Flaky fixtures 5 of 8 and 4 of 8. | Count | `flaky_fixtures_detected` | 5 and 4 ids. VERIFIED |
| At threshold 1.0, both runs pass 2 of 8, and the gate ties at 0/3. | Behavior | `extract`, `split --seed 7642`, `gate` | REJECT, gain 0, loss 0, p 1.0, `corpus_verified` and `corpus_pinned` true. VERIFIED |
| A001, A004, A007 agent means moved as stated. | Count | Per-fixture agent scores | 0.33 to 0.50, 0.83 to 0.67, 0.50 to 0.83. VERIFIED |
| At threshold 0.5, only A001 flips, and it is in `opt`. | Behavior | `extract --pass-threshold 0.5`; `split.json` `sel` is A006, A008, A004 | One flip; gate REJECT tie at 1.0. VERIFIED |
| `optimize-artifact.py` remains a supported direct path. | Behavior | `scripts/eval/README.md` still documents the direct loop | VERIFIED |
| An artifact swapped for a symlink is refused, and the restore does not follow it. | Behavior | `test_artifact_swapped_for_symlink_cannot_redirect_the_restore` | Exit 2, denied file unchanged. VERIFIED |
| A denied file edited on a NO_CHANGE step stops the loop. | Behavior | `test_denied_file_edited_on_a_no_change_step_stops_the_loop` | Exit 2 after one step. VERIFIED |
| A `setsid` grandchild cannot stretch the timeout. | Behavior | `test_escaped_grandchild_cannot_stretch_the_timeout` | Exit 3 under 10 s with a 1 s timeout and a 20 s grandchild. VERIFIED |
| A proposer that exceeds the timeout is stopped and the incumbent stays. | Behavior | `test_proposer_timeout_is_external` | Exit 3, artifact unchanged. VERIFIED |
| On Windows only the direct child is killed. | Behavior | `_kill_group` calls `proc.kill()` when `os.name != "posix"` | Code read; not run on Windows. VERIFIED (code), NOT RUN (Windows) |
| Restores keep the artifact's mode. | Behavior | `test_artifact_mode_survives_restore_and_accept`; fails with the `os.chmod` line removed | 0o755 kept. VERIFIED |
| A hard-linked artifact is refused. | Behavior | `test_artifact_hard_linked_to_a_denied_file_is_refused` | Exit 2. VERIFIED |
| The summary digest is read from disk. | Behavior | `test_summary_digest_is_the_file_on_disk` | Pass. VERIFIED |
| A gate exit 1 without a comparison stops the run and spends nothing. | Behavior | `test_gate_refusal_stops_the_run_and_spends_nothing` | Exit 3, `abort` logged. VERIFIED |
| `max_p` reaches the gate. | Behavior | `test_max_p_reaches_the_gate` | `--max-p 0.5` in the gate argv. VERIFIED |
| Scoring that edits controller state is refused before the gate. | Behavior | `test_scorer_that_edits_controller_state_is_refused` | Exit 2, no gate event. VERIFIED |
| The workspace is emptied each step. | Behavior | `test_workspace_is_emptied_between_steps` | Step 2 lists only `feedback.json` and `tasks`. VERIFIED |
| A `trusted_paths` edit stops the loop. | Behavior | `test_trusted_path_edit_stops_the_loop` | Exit 2. VERIFIED |
| The proposer env drops `EVAL_LEDGER_DIR` and honors an allowlist. | Behavior | `test_proposer_env_drops_the_ledger_variable_and_honors_an_allowlist` | Pass. VERIFIED |
| An artifact replaced by a directory is refused and restored. | Behavior | `test_artifact_replaced_by_a_directory_is_refused_and_restored` | Exit 2, file restored. VERIFIED |
| Child stderr goes to the log, not the launcher's stderr. | Behavior | `test_failure_detail_goes_to_the_log_not_stderr` | Pass. VERIFIED |
| SIGTERM raises so the restore runs. | Behavior | `test_sigterm_handler_raises_a_controller_error` (handler only; no signal delivered) | Pass. VERIFIED (handler), NOT RUN (live signal) |
| Held-out tasks in the null control were A004, A006, A008. | Count | `split.json` `sel` from `split --seed 7642` | VERIFIED |
| An artifact inside the workspace, or a non-empty workspace, is refused at start. | Behavior | `test_artifact_inside_the_workspace_is_refused`, `test_non_empty_workspace_is_refused_and_left_alone` | Exit 2, files untouched. VERIFIED |
| A new directory in a trusted path stops the loop. | Behavior | `test_new_file_in_a_trusted_directory_stops_the_loop` | Exit 2. VERIFIED |
| Optimizer calls carry `PYTHONPYCACHEPREFIX` under state. | Behavior | `test_gate_runs_with_bytecode_cache_under_state` | Every call. VERIFIED |
| Scorer runs carry `PYTHONPYCACHEPREFIX` inside their run directory. | Behavior | `test_scorer_runs_with_its_bytecode_cache_in_its_run_dir` | Pass. VERIFIED |
| A task id that could leave its directory is refused. | Behavior | `test_task_file_refuses_ids_that_leave_the_directory` (4 cases) | Pass. VERIFIED |
| `scorer_exit_codes` lets a run with failing tests reach the gate; the default refuses exit 1. | Behavior | `test_scorer_exit_codes_accept_a_run_with_failing_tests`, `test_scorer_exit_one_is_refused_by_default` | Pass. VERIFIED |
| A failed scorer's collected output is moved into state. | Behavior | `test_failed_scorer_output_is_moved_out_of_the_checkout` | Pass. VERIFIED |
| A baseline scorer that edits the artifact or a task file is refused before the split. | Behavior | `test_baseline_scorer_that_edits_the_artifact_is_refused`, `test_baseline_scorer_that_edits_a_task_file_is_refused` | Pass. VERIFIED |
| Linked or same-named task files are refused. | Behavior | `test_task_file_that_is_a_link_is_refused`, `test_task_files_sharing_a_name_are_refused` | Pass. VERIFIED |
| A launcher artifact symlink resolves to its target. | Behavior | `test_launcher_artifact_symlink_resolves_to_its_target` | Pass. VERIFIED |
| SIGTERM during a restore waits for the write. | Behavior | `test_sigterm_during_a_restore_waits_for_the_write` (handler invoked mid-write; no live signal) | Pass. VERIFIED |
| `proposer_env` is required. | Behavior | `test_bad_config_is_refused[proposer_env-None]` | Pass. VERIFIED |
| An artifact inside `state_dir` is refused; a tamper refusal still collects the scorer report. | Behavior | `test_artifact_inside_state_is_refused`, `test_tamper_refusal_still_collects_the_scorer_report` | Pass. VERIFIED |
| A failed baseline scoring run restores the incumbent. | Behavior | `test_baseline_scorer_that_edits_the_artifact_is_refused` | Artifact unchanged after exit 2. VERIFIED |
| A symlinked deny directory resolves and is digested by content. | Behavior | `test_symlinked_deny_directory_is_digested_by_content` | Exit 2 on an edit inside it. VERIFIED |
| An artifact inside `scripts/eval/` is refused at load. | Behavior | `test_artifact_inside_the_eval_directory_is_refused` | Pass. VERIFIED |
| An optimizer call that hangs is stopped within its timeout, with its group killed. | Behavior | `test_optimizer_timeout_is_bounded_and_external` | Exit 3 under 10 s with a 1 s timeout. VERIFIED |
| The artifact may not be the config; a planted `results.json` is not written through. | Behavior | `test_artifact_that_is_the_config_is_refused`, `test_planted_results_file_is_not_written_through` | Pass. VERIFIED |
| Every `collect` output is moved even when one is missing. | Behavior | `test_every_collect_output_is_moved_even_when_one_is_missing` | Pass. VERIFIED |
| A baseline `OSError` still restores the incumbent. | Behavior | `test_baseline_os_error_still_restores` | Pass. VERIFIED |
| An unreadable protected directory is refused. | Behavior | `test_unreadable_protected_directory_is_refused` | Pass (non-root POSIX). VERIFIED |
| On Windows the proposer keeps startup variables, matched case-insensitively. | Behavior | `test_windows_proposer_env_keeps_startup_variables` (`os.name` patched; not run on Windows) | Pass. VERIFIED (logic), NOT RUN (Windows) |
| An oversized optimizer reply is refused; `policy` names `collect` paths. | Behavior | `test_oversized_optimizer_reply_is_refused`, `test_policy_names_collect_paths` | Pass. VERIFIED |
| `max_p` outside `[0, 1]` and `inputs` outside `{run_dir}` are refused at load. | Behavior | `test_bad_config_is_refused` (`max_p` 1.1 and -0.1, external `inputs`) | Pass. VERIFIED |
| A stale report at a `collect` path, or a task path through a linked directory, is refused. | Behavior | `test_stale_report_at_a_collect_path_is_refused`, `test_task_path_through_a_linked_directory_is_refused` | Pass. VERIFIED |
| A protected root that cannot be inspected is refused; caches in deny paths are digested. | Behavior | `test_protected_root_that_cannot_be_inspected_is_refused`, `test_cache_directory_in_a_deny_path_is_digested` | Pass. VERIFIED |
| `run` installs and restores a SIGINT handler. | Behavior | `test_run_installs_and_restores_a_sigint_handler` | Pass. VERIFIED |
| An extract input that escapes the run directory after filling is refused. | Behavior | `test_input_that_escapes_the_run_directory_is_refused` (`../` and sibling-prefix cases) | Pass. VERIFIED |


## Amendment 2026-11-28 (skill path)

Claims in ADR-087 Amendment 2026-11-28, read from the working tree on 2026-11-28.

| Claim | Kind | Check | Result |
| --- | --- | --- | --- |
| `_optimizer_core.split_fingerprint(task_ids, *, seed, sel_ratio, test_ratio)` hashes seed, sorted task ids, and both ratios. | Behavior | `sed -n 316,345p scripts/eval/_optimizer_core.py` | Payload keys `seed`, `tasks` (sorted), `sel_ratio`, `test_ratio`. VERIFIED |
| skillopt has no fingerprint code and no import of `_optimizer_core` today. | Absence | `grep -rn "fingerprint\|_optimizer_core\|scripts/eval" src/claude/skills/skillopt/scripts/ src/claude/skills/skillopt/references/` | No hit in `scripts/`. Reference doc mentions `exposed` only. The scope searched is `src/claude/skills/skillopt/`. VERIFIED |
| The skillopt `eval.json` v1 manifest has `splits`, `exposed`, `tasks`. | Path | `grep -n "exposed\|splits" src/claude/skills/skillopt/references/eval-set-format.md` | Lines 19, 34 to 46. VERIFIED |
| Open Requirement 7 is the test-group reveal path and 10 is the relocatable ledger root. | Quote | `grep -n "^7\. \*\*A one-time\|^10\. \*\*A ledger root" ADR-087-...md` | Lines 669 and 682. VERIFIED |
| Decision Requirement 3 keys the ledger on membership alone and gives the reason. | Quote | `sed -n 205,222p ADR-087-...md` | "over-sharing a budget is safe, resetting one is not". VERIFIED |
| Decision Requirement 5 reports `corpus_verified: false` for unknown-everywhere. | Quote | `sed -n 278,296p ADR-087-...md` | Present. VERIFIED |
| ADR-127 decision 7 item 8 freezes scenarios before the first skill edit. | Quote | `sed -n 138,212p ADR-127-...md` | Item 8, "After that commit the scenario file is frozen until the change merges." VERIFIED |
| `skillopt traces --split sel` exits 2 in a proposer context. | Behavior | plan task B6 | Plan text only. NOT RUN, stated as a decision with PR B named |
| The tag check exists. | Absence | plan task C2.3 names "The tag check passes" | Names a check, no script exists yet. The ADR says "named in the plan". NOT RUN |

## Amendment 2026-12-19

| Claim | Kind | Check | Result |
| --- | --- | --- | --- |
| #3437 kept the binary contract and closed as not planned. | Decision | [Maintainer triage](https://github.com/rjmurillo/ai-agents/issues/3437#issuecomment-5093860509) | The maintainer described the result as expected and cited the absence of a consumer for a continuous contract. Verified. |
| Agent, rule, and hook adapters share boolean verdicts. | Behavior | `rg -n 'dict\[str, bool\]' scripts/eval/_optimizer_adapters.py` | `agent_results`, `rule_results`, `rule_results_multi`, and `pytest_results` return `dict[str, bool]`. Verified. |
| The optimizer CLI refuses non-boolean verdicts before comparison. | Behavior | `rg -n '_checked_verdicts' scripts/eval/optimize-artifact.py` | `_read_results_envelope` calls `_checked_verdicts`, which rejects values that fail `isinstance(v, bool)`. Verified. |
| Both 0.50 and 0.59 fail at the example pass threshold of 0.60. | Behavior | `rg -n 'reducer\(values\) >= pass_threshold' scripts/eval/_optimizer_adapters.py` and [closure measurement](https://github.com/rjmurillo/ai-agents/issues/3437#issuecomment-5094477149) | The threshold is inclusive. The measured verdicts at 0.50, 0.59, and 0.60 were false, false, and true. Verified. |

## Amendment 2026-12-19 (governance companion)

| Claim | Kind | Check | Result |
| --- | --- | --- | --- |
| ADR-022's matrix calls for both records here. | Quote | Read ADR-022 Decision Classification Matrix and Status. | The Split column marks architecture and enforcement Yes. The accepted status notes an open question about the workflow wording. VERIFIED |
| The companion is present and links back to ADR-087. | Path | Run the four-check governance split eval on ADR-087 and the policy. | Both paths and both links resolve, and the policy contains the required template sections. VERIFIED |
| ADR-087 is still proposed. | Quote | Read ADR-087 frontmatter and Status. | Both say proposed. VERIFIED |
| The policy preserves scope, the fixed split, bounded consultations, regression refusal, and corpus identity rules. | Quote | Read Decision Requirements 1 to 5, What This Does Not Require, and Amendment 2026-11-28 alongside the policy. | The policy keeps one-time evaluation out of scope and distinguishes the artifact and skill paths. VERIFIED |
| Unseen-task claims require enforced isolation. | Quote | Read ADR-087 Open Requirement 1 and the controller amendment. | The controller boundary depends on launcher enforcement. VERIFIED |
| Noisy single-run evidence needs a control. The threshold remains optional where the sample supports it. | Quote | Read ADR-087 Validation Status and What This Does Not Require. | The policy requires the control to cite a claim and recommends the optional threshold where powered. VERIFIED |

## Amendment 2026-12-25 (Thresholdout parameter study)

Checked 2026-12-25 for issue #7685. The analysis file is `.project-toolkit/analysis/7685-thresholdout-noise-parameter-study.md`.

| Claim | Kind | Check | Result |
| --- | --- | --- | --- |
| Theorem 25 needs at least 6,731 held-out tasks at tau 1. | Quote | Read Lemma 24 and Theorem 25 in [arXiv:1506.02629](https://arxiv.org/abs/1506.02629), then `theorem25_min_n(1.0, 1, 1, 0.05)` | `n0 = 1536 ln(80) = 6731`. The other bound of Lemma 24 is larger. At tau 0.5 the function gives 26,924. `test_theorem_25_needs_thousands_of_tasks_at_the_loosest_accuracy` pins it. VERIFIED |
| The mechanism arm follows Figure 1 of the paper. | Behavior | Read Figure 1 beside `Thresholdout.answer`. An independent reviewer read both. | Noise scales, threshold refresh, and the empty answer match. A closed-form trip-rate test pins the scales. VERIFIED |
| The base arm is the shipped gate. | Behavior | `_gate_consult` calls `_optimizer_core.gate` | The tail helper equals `mcnemar_exact` on five count pairs. VERIFIED |
| Private noise was usable in 9 of 160 cells, all with 80 or more tasks, a deterministic scorer, and the no-loss clause. | Count | `private_usable` in the committed CSV | 9 true rows, each with those three values. VERIFIED |
| Mean power is 0.276 with noise and 0.277 without when the no-loss clause stays, and 0.350 and 0.357 when it is dropped. Where the better arm was usable, noise won 5 and lost 1 with the clause, and won 0 and lost 5 without it. | Count | `thresholdout_7685/summary.py` on the committed CSV, with a rate over 0.05 false accepts scored as zero | Match. `test_the_analysis_holds_the_tables_that_the_rows_give` pins the tables. VERIFIED |
| A noisy scorer leaves every arm without power from 80 tasks up while the no-loss clause stays. | Count | Every arm's power in those rows of the committed CSV | At most 0.00025. VERIFIED |
| The simulated real edit breaks no task. | Behavior | `draft` in `thresholdout_7685/sim.py` | The `breaks` mask is 0. The analysis lists it as an assumption. VERIFIED |
| The shipped gate accepted a zero-gain edit in 0.15 to 0.58 of loops at 4 to 20 tasks, in about 0.30 at 40 tasks with a deterministic scorer, and in under 0.02 with `max_p` 0.05. | Count | `gate_false_accept` and `gate_max_p_false_accept` in the committed CSV | 0.150 to 0.580, 0.295 to 0.315, and at most 0.0135. VERIFIED |
| With 50 candidates and 80 tasks, noise reached 0.82, zero noise 0.65, and one bit 0.98. | Count | The committed CSV, deterministic scorer, clause kept | 0.816, 0.645, and 0.980. VERIFIED |
| The controller shows the proposer one bit per gated candidate. | Behavior | ADR-087 amendment of 2026-11-25, and `last_decision` in `scripts/eval/eval_controller.py` | A gated candidate returns only its decision. `None` and `NO_CHANGE` mark steps with no gated candidate. VERIFIED |
| Decision Requirement 4 reads exact held-out outcomes. | Behavior | `gate` in `scripts/eval/_optimizer_core.py`, `discordant_loss` | Any loss rejects, with no noise on the count. VERIFIED |
| The simulated edit churn, draft count, and loop length match real loops. | Behavior | None available | NOT RUN. The analysis lists them as assumptions. |
| The false-accept rates are worst case over all proposers. | Behavior | Three proposers simulated | NOT VERIFIED. The analysis says other proposers can do worse. |
