# ADR-057 claims ledger

Verified 2026-11-25 for Amendment 2026-11-25 (ADR-127 decision 9). Base `c0b72f8539`.

| Claim | Kind | Check | Result |
| --- | --- | --- | --- |
| The 2026-07-22 amendment says "Do not add a new blocking gate." | Quote | `grep -n` on ADR-057 | VERIFIED. Line 277 holds the sentence. |
| The 2026-07-22 amendment names `pre_pr.py` plus a CI leg for a later gate. | Quote | Read ADR-057 lines 271-284 | VERIFIED. "it belongs in `scripts/validation/pre_pr.py` plus a CI leg". |
| The check runs as the `Skill Rewrite Evidence (ADR-127)` gate. | Path | `grep -n` on `scripts/validation/pre_pr_sequence.py` | VERIFIED. Line 566. |
| The check runs as the `Check ADR-127 skill rewrite evidence` step of `Validate PR`. | Path | `grep -n` on `.github/workflows/pr-validation.yml` | VERIFIED. Line 328, job `validate-pr`. |
| The check calls no model. | Behavior | Read `check_skill_rewrite_evidence.py` and `skill_rewrite_evidence.py` | VERIFIED. Only `git` subprocesses. The runner module loads, and only its pure functions are called. |
| The runner `--output` gains an `identity` block with seven fields. | Behavior | Read `run_identity` at `scripts/eval/eval-prompt-change.py:1087`; run `tests/eval/test_eval_prompt_change_identity.py` | VERIFIED. 7 tests pass. |
| The text sent to the model does not change. | Behavior | `--dry-run` on the ship skill before and after the edit | VERIFIED. Both report `before_chars` 33320, `after_chars` 33320, 48 calls. |
| An unresolved value is written as `null`. | Behavior | `test_unresolvable_ref_records_none`, `test_missing_scenarios_file_records_none` | VERIFIED. |
| The check never reads `gate.verdict` as truth and calls the runner's `acceptance_gate`. | Behavior | Read `verify_results` in `skill_rewrite_evidence.py`; negative control test | VERIFIED. `test_hand_edited_pass_blocks` fails a PASS file whose runs regress. |
| Floors: 8 scenarios, 6 carried, base failures pass every after run. | Behavior | `MIN_SCENARIOS`, `MIN_CARRIED` constants; `TestFloors` | VERIFIED. 5 floor tests pass. |
| The move rule needs 3 lines of 32 or more characters. | Behavior | `MOVE_MIN_LINES`, `MOVE_MIN_CHARS` in `skill_rewrite_skills.py` | VERIFIED. Lines 36 and 37. |
| The earlier draft fired on 51 skill changes in 400 commits. | Count | Corpus script over `git rev-list --first-parent -n 400` at `c0b72f8539` (2026-11-25) | VERIFIED. Output "commits 400 gated hits 51". |
| The verbatim rule fired on 5 skill changes in 4 commits. | Count | Same corpus at `c0b72f8539` (2026-11-25) | VERIFIED. Hits in f1203fed72, 99d82cdcbf (two skills), 94da4a9db9, a15edf93d4. |
| In each hit, `SKILL.md` shrank and a reference file gained the removed lines. | Behavior | `git show --stat` on the 4 commits | VERIFIED for shrink and growth. That the text moved rather than was rewritten is INFERRED from the verbatim overlap count. |
| No template sets `metadata.shape`. | Absence | `git grep -n "^  shape:" -- templates src/claude .claude` | VERIFIED. No match. |
| ADR-114 keeps agent verdicts advisory. | Behavior | Read ADR-114 decision 8 | VERIFIED. Line 53: "An agent verdict is advisory". The new check is not an agent workflow. |
| CODEOWNERS covers `scripts/validation/` but not `scripts/eval/`. | Absence | `grep -n "validation\|eval" .github/CODEOWNERS` | VERIFIED. Line 77 is `/scripts/validation/`. No `scripts/eval` line. |
| A merge's own edits count toward the freeze and append-only rules. | Behavior | `git diff-tree -r -z --cc --name-status` on a scratch repo; `test_merge_resolution_edit_blocks` | VERIFIED. Plain commit `M a`; clean merge empty; resolution `MM a`. A resolution equal to one parent hides the edit, so a second add of a path also fails. |
| CI passes the PR head commit as `--head-ref`. | Behavior | Read the step in `pr-validation.yml`; `test_head_ref_reads_the_named_commit` | VERIFIED. |
| List-form `allowed-tools` is read. | Behavior | `test_list_form_grants_are_read`, `test_non_string_grants_fail_closed` | VERIFIED. |
| The recompute agrees with the runner's own `run_comparison` and `acceptance_gate`. | Behavior | `TestEndToEndConformance`, 7 tables | VERIFIED. |

Rows added after `adr-review` round 1 (`ADR-057-debate-log-2.md`).

## Amendment 2026-11-25: the /spec CI leg is deleted

Claims in the 2026-11-25 amendment or edited sentences of ADR-057. The owner-statement row is `NOT RUN`: it names a source this ledger did not re-query, so the amendment attributes it to the owner and does not assert it as a measurement.

Commands ran in the working tree of branch `ci/delete-agent-env-jobs` at head `7cfb378901` with the ADR amendments uncommitted. The deletion commit is `3f145f26fd` on base `e74b842786`.

| Claim | Kind | Command | Result |
|---|---|---|---|
| slash-command-quality.yml no longer exists | absence | `test ! -e .github/workflows/slash-command-quality.yml && echo absent` | VERIFIED: absent |
| advisory_agent_workflows no longer lists slash-command-quality | absence | `grep -c 'slash-command-quality' src/claude/skills/pr-review/pr-review-config.yaml` | VERIFIED: 0 |
| No workflow invokes eval-prompt-change.py | absence | `grep -rln 'eval-prompt-change' .github \| wc -l` | VERIFIED: 0 |
| The acceptance gate returns FAIL on a regression when run | behavior | `uv run pytest tests/eval/test_eval_prompt_change.py -q -k test_regression_fails_gate` (asserts `gate["passed"] is False` at test line 1004) | VERIFIED: 1 passed, 149 deselected in 0.16s |
| tests/evals/spec-scenarios.json still exists (scenario set cited in the edited sentence) | path | `test -f tests/evals/spec-scenarios.json && echo present` | VERIFIED: present |
| Owner statement: latest 100 deployments of agent-claude and agent-copilot show none approved or run | quote | `echo 'owner statement in the task brief, 2026-11-25; not re-queried'` | NOT RUN: owner statement in the task brief, 2026-11-25; not re-queried |

## Second pass, 2026-11-25

Rows for the reworded first sentences of the 2026-11-25 amendment (the owner's stated reason and its scope). Commands ran on 2026-11-25 in the working tree of branch `ci/delete-agent-env-jobs` at head `879dff55b3` with the ADR amendments uncommitted. The deletion commit is `3f145f26fd` (2026-11-25).

| Claim | Kind | Command | Result |
|---|---|---|---|
| Commit 637b60d749 is a bot stats commit dated 2026-11-13 | behavior | `git log -1 --format='%h %cs %an %s' 637b60d749` | VERIFIED: 637b60d749 2026-11-13 github-actions[bot] chore(stats): update reviewer signal statistics (#7327) |
| That commit title is what the reviewer-stats workflow writes | behavior | `git show 637b60d749:.github/workflows/update-reviewer-stats.yml \| grep -n 'update reviewer signal statistics' \| head -n 2 \| tr '\n' ' '` | VERIFIED: 165: --message "chore(stats): update reviewer signal statistics" \ |
| update-stats declared agent-claude from commit d73c0cf0fe (2026-11-05) | behavior | `git log -1 --format='%h %cs' d73c0cf0fe; git show d73c0cf0fe:.github/workflows/update-reviewer-stats.yml \| grep -n 'environment: agent-claude' \| tr '\n' ' '` | VERIFIED: d73c0cf0fe 2026-11-05 39: environment: agent-claude |
| The parent of d73c0cf0fe did not declare it | absence | `git show d73c0cf0fe^:.github/workflows/update-reviewer-stats.yml \| grep -c 'environment: agent-claude'` | VERIFIED: 0 |
| At 637b60d749 the job still declared it | behavior | `git show 637b60d749:.github/workflows/update-reviewer-stats.yml \| grep -n 'environment: agent-claude' \| tr '\n' ' '` | VERIFIED: 57: environment: agent-claude |
| Owner statement: the latest 100 deployments of agent-claude and agent-copilot show none approved or run | quote | none: the source is the owner's statement, not a query this ledger ran | NOT RUN: attributed to the owner in the ADR text, with the window stated |

## Third pass, 2026-11-26

Rows for the text the reduced panel added on 2026-11-26: the decision-maker line and the rewritten clause about commit `637b60d749` (2026-11-13). Commands ran on 2026-11-26 in the working tree of branch `ci/delete-agent-env-jobs` at head `879dff55b3` with the ADR amendments uncommitted. The deletion commit is `3f145f26fd` (2026-11-25).

| Claim | Kind | Command | Result |
|---|---|---|---|
| Commit 637b60d749 changes a metrics report and a memory file | behavior | `git show --format= --name-only 637b60d749 \| tr '\n' ' '` | VERIFIED: .project-toolkit/metrics/agent-pr-intervention.md .serena/memories/pr-review/pr-comment-responder-skills.md |
| That report says it was generated 2026-11-12 | quote | `git show 637b60d749:.project-toolkit/metrics/agent-pr-intervention.md \| grep -o -m1 'Generated 2026-11-12 from GitHub PR events'` | VERIFIED: Generated 2026-11-12 from GitHub PR events |
| At 637b60d749 the report is built and uploaded inside `update-stats` (lines 53 to 114) | behavior | `git show 637b60d749:.github/workflows/update-reviewer-stats.yml \| sed -n '53,114p' \| grep -c -E 'agent-intervention\|upload-artifact'` | VERIFIED: 3 |
| At 637b60d749 `publish-stats` starts at line 115, needs `update-stats`, and declares no environment | behavior | `git show 637b60d749:.github/workflows/update-reviewer-stats.yml \| sed -n '115,200p' \| grep -n -E '^    needs:\|^    environment:\|download-artifact@\|open_bot_pr.py' \| cut -c1-60 \| tr '\n' ' '` | VERIFIED: 6:    needs: update-stats 30:        uses: actions/download-artifact@9000827ccba6bdab6 43:          python3 -I scripts/ci/open_bot_pr.py \ |
| The two-job layout landed in 4273c7d5e2 (2026-11-11) | behavior | `git log -1 --format='%h %ad %s' --date=short 4273c7d5e2` | VERIFIED: 4273c7d5e2 2026-11-11 fix(ci): publish reviewer stats through a bot pull request (#7317) |
| Commit 3f145f26fd deleted the slash-command-quality workflow | behavior | `git show --format= --name-status 3f145f26fd -- .github/workflows \| grep -i 'slash-command' \| tr '\t' ' '` | VERIFIED: D .github/workflows/slash-command-quality.yml |
| The first debate log named in the pointer line exists | path | `ls .project-toolkit/critique/agent-env-adr-amendments-2026-11-25-debate-log.md` | VERIFIED: .project-toolkit/critique/agent-env-adr-amendments-2026-11-25-debate-log.md |
| The merged pull request body calls the commit scheduled workflow output | quote | `git log -1 --format=%b 637b60d749 \| grep -o -m1 'Scheduled workflow output committed on a bot branch'` | VERIFIED: Scheduled workflow output committed on a bot branch |

## Fourth pass, 2026-11-26

Rows for the two sentences reworded when `main` content was merged into branch `ci/delete-agent-env-jobs` (head `17db22a931`, 2026-11-26). The conflicts were resolved against `6c0a0fc5db` (2026-11-26), a local merge of `main` (`4d104e9a8f`, 2026-11-26) into the pull request #7630 head `f4557cc4f2` (2026-11-25). That merge commit was never pushed. Squash commit `dff887317c` (2026-11-26) on `main` holds the same tree. That tree carries the ADR-127 amendment from pull request #7629 (`4d459a2206`, 2026-11-26), whose check calls the runner's `acceptance_gate` in CI. The sentences "no CI job invokes them" and "No CI job runs `eval-prompt-change.py` now" were narrowed to match. Commands ran on 2026-11-26 in the merged working tree before the merge commit.

| Claim | Kind | Command | Result |
|---|---|---|---|
| `Validate PR` runs the ADR-127 evidence check | path | `grep -n 'Check ADR-127 skill rewrite evidence' .github/workflows/pr-validation.yml \| cut -d: -f1` | VERIFIED: 328 |
| The check loads the runner as a module | behavior | `grep -n 'spec_from_file_location' scripts/validation/skill_rewrite_evidence.py \| cut -d: -f1` | VERIFIED: 53 |
| The check calls the runner's `acceptance_gate` | behavior | `grep -n 'runner.acceptance_gate(' scripts/validation/skill_rewrite_evidence.py \| cut -d: -f1` | VERIFIED: 265 |
| No workflow file names `eval-prompt-change` | absence | `grep -rln 'eval-prompt-change' .github \| wc -l` | VERIFIED: 0 |
| The merged ADR cites no deleted workflow path | absence | `grep -c 'slash-command-quality.yml' .project-toolkit/architecture/ADR-057-prompt-behavioral-evaluation.md` | VERIFIED: 0 |
| Line 277 still holds "Do not add a new blocking gate." | quote | `sed -n '277p' .project-toolkit/architecture/ADR-057-prompt-behavioral-evaluation.md \| grep -c 'Do not add a new blocking gate.'` | VERIFIED: 1 |
| `6c0a0fc5db` and `dff887317c` hold the same tree | behavior | `git diff --quiet 6c0a0fc5db dff887317c; echo $?` | VERIFIED: 0 |
| Merging `main` into the pull request #7630 head gives the tree of `dff887317c`, from pushed commits only | behavior | `git merge-tree --write-tree f4557cc4f2 4d104e9a8f \| cut -c1-12; git rev-parse dff887317c^{tree} \| cut -c1-12` | VERIFIED: 984f58ed058c both times, run 2026-11-27 |
| The check calls no model | quote | none: the ADR-127 amendment states it ("It is deterministic and calls no model") and the first ledger section above verifies it | NOT RUN: cited from the amendment and the row "The check calls no model." above |

Correction, 2026-11-27: an earlier draft of this pass called `6c0a0fc5db` the last tip of the pull request #7630 branch. `git ls-remote origin refs/pull/7630/head` prints `f4557cc4f2`. The intro above now says what `6c0a0fc5db` is, and the last row gives a check that needs no local-only commit.


## Amendment 2026-11-28 (plugin eval migration)

Claims in ADR-057 Amendment 2026-11-28, read from the working tree on 2026-11-28. No paid `claude plugin eval` pass ran.

| # | Claim | Kind | Command | Result |
| --- | --- | --- | --- | --- |
| 1 | `claude plugin eval --help` lists `--tag`, `--judge-model`, `--max-cost-usd`, `--no-publish`, `--runs`, `--ablation`, `--json`. | behavior | `claude plugin eval --help \| grep -nE '^\s+--(tag\|judge-model\|max-cost-usd\|no-publish\|runs\|ablation\|json)'` | All seven printed (lines 15, 44, 47, 49, 66, 77, 81). VERIFIED |
| 2 | The host publishes the HTML report to claude.ai by default when the account supports it. | quote | same help, `--publish-report` text | "already the default when your account supports it". VERIFIED |
| 3 | ADR-127 decision 7 item 3 reads "The grade is a label match, not a quality judgment." | quote | `grep -n "label match, not a quality judgment" ADR-127-workflow-skills-are-script-drivers.md` | Line 175. VERIFIED |
| 4 | ADR-058 makes the LLM judge advisory and the gated signal deterministic. | behavior | `grep -n -i "advisory\|deterministic" ADR-058-agent-eval-discipline.md` | Lines 53, 156, 158, 309, 370. VERIFIED |
| 5 | `tests/evals/skill-scenarios/` and `tests/evals/<skill>-scenarios.json` exist today. | path | `ls -d tests/evals/skill-scenarios; ls tests/evals/*-scenarios.json` | Directory and files present. VERIFIED |
| 6 | `check_skill_rewrite_evidence.py` calls `load_runner()` and holds `_JUDGE_PATHS` and `_SKILL_PATH_PATTERNS`. | path | `grep -n "load_runner\|^_JUDGE_PATHS\|^_SKILL_PATH_PATTERNS" scripts/validation/check_skill_rewrite_evidence.py` | Lines 102, 115, 358, 438. VERIFIED |
| 7 | `evals/skill-rewrites/skill-doctor/` holds legacy results files, and `evals/_archive/` exists. | path | `ls evals/skill-rewrites/*/ evals/_archive` | `results.json` and `results-2.json` present, archive directory present. VERIFIED. The refuting seat found no `schema` key in `results.json`, so the ADR no longer says "schema 1" |
| 8 | The host default judge model is `haiku`, so "the host default is not a pin" is accurate. | quote | help, `--judge-model` | "Override LLM-grader model (default: haiku)". VERIFIED |
| 9 | The spec's buy-versus-build record says the host runner records real tool traces. | quote | `grep -n "real tool traces" SPEC-plugin-eval-migration.md` | Present in "Buy-vs-build decision". VERIFIED |
| 10 | The adapter exits 3 on a `claudeVersion` or `schemaVersion` mismatch. | behavior | plan task B2 acceptance criteria | Plan text only, code not written yet. NOT RUN, stated as a decision with PR B named |
| 11 | The served model is readable from the trace. | behavior | none | UNCONFIRMED by the spec. The ADR states the fallback and does not assert it. NOT RUN |
| 12 | Per-run cost rates. | count | none | INFERRED in the spec. The ADR states stage caps and the ceiling only. NOT RUN |
| 13 | The $50 monthly line and the 2 hour line are in Cost Expectations. | quote | `grep -n "exceeds \$50" ADR-057-prompt-behavioral-evaluation.md` | Present. VERIFIED |

## Amendment 2026-12-01 (agent corpus migration)

Checked against the working tree on 2026-12-01, branch `t3/agent-corpus-plugin-eval-migration` at 53e65aae06.

| # | Claim | Kind | Check | Result |
|---|---|---|---|---|
| 1 | The spec defers agent corpora with the trigger "after C2 shows the noise floor on skills". | quote | `sed -n 352p .project-toolkit/specs/SPEC-plugin-eval-migration.md` | Line 352 holds the Deferred item with that trigger. VERIFIED |
| 2 | `JUDGE_PATHS` starts at `check_skill_rewrite_evidence.py:268`. | path | `sed -n 268p scripts/validation/check_skill_rewrite_evidence.py` | `JUDGE_PATHS = (`. VERIFIED (line 266 on 2026-12-02; re-read at line 268 on 2026-12-03) |
| 3 | 119 cases for 11 agents at 53e65aae06. | count | `git ls-tree -r --name-only 53e65aae06 evals/agents`, count `verdict-*/prompt.md` and distinct agents | 119 cases, 11 agents. VERIFIED |
| 4 | 5 agents are under 8 cases: code-simplifier 2, pr-test-analyzer 2, silent-failure-hunter 3, analyst 4, architect 5. | count | same listing, per agent | 2, 2, 3, 4, 5. VERIFIED |
| 5 | The 14 source files moved to `evals/_archive/agent-scenarios-v1/`, none left in `tests/evals/`. | count | `git ls-tree` of both directories at 53e65aae06 | 14 archived, 0 left. VERIFIED |
| 6 | `tests/agent_cases.py` exists. | path | `git cat-file -t 53e65aae06:tests/agent_cases.py` | blob. VERIFIED |
| 7 | `convert_agent_scenarios.py --check` reads the archive and passes. | behavior | `uv run python scripts/eval/convert_agent_scenarios.py --check` | exit 0, "119 cases match". VERIFIED |
| 8 | `MIN_GATED = 8` and `MIN_CARRIED = 6` at `skill_rewrite_receipt.py:61-62`. | quote | `sed -n 61,62p scripts/validation/skill_rewrite_receipt.py` | Both present at lines 61-62 on 2026-12-03. VERIFIED |
| 9 | The receipt has `skill_tree_sha256`, `prompt_surface_sha256`, and `skill` fields. | path | `grep -n` in `_skillopt_evidence_receipt.py` | Lines 7, 8, 33. VERIFIED |
| 10 | The PR A1 trust passes are in `evals/skills/ledger.jsonl`. | count | `grep -c '"skill": "agent:' evals/skills/ledger.jsonl` | 4 lines. VERIFIED |
| 11 | An `--agent` pass does not prove the host selected the agent. | quote | `sed -n 27,28p evals/agents/run.py` | Docstring states it at lines 27-28 on 2026-12-03. VERIFIED |
| 12 | The read covers the case tree whose `git ls-files -s` listing hashes to f6e77b271c, unchanged since 01684fd8cf. | behavior | `git ls-files -s evals/agents \| grep -v /_trust/ \| git hash-object --stdin`; `git diff --stat 01684fd8cf HEAD -- evals/agents` | f6e77b271cc3858ba104f4e968618897e7a5e3b5, empty diff. VERIFIED |
| 13 | PR A2 and PR A3 code (`--agent-file`, agent gate, no-agent staging, `evals/agents/ledger.jsonl`). | behavior | none | Not written. NOT RUN, stated as a decision with its PR |
| 14 | Only the 14 verdict source files in `SOURCES` (`scripts/eval/convert_agent_scenarios.py:35`) are the agent corpus. | absence | `git grep -l neutral-editor` | `tests/evals/agents/neutral-editor.md` is a recurrence-ablation fixture read by `tests/test_recurrence_ablation_contract.py`, not a verdict source. VERIFIED |

Refuting seat (analyst, Haiku, 2026-12-01): 2 factual findings, both fixed in the draft before hand-off. F1: the draft quoted "`$50 per month, reassess`", text that ADR-057 does not hold (line 160 states the rule in other words); the draft now paraphrases line 160. F2: the draft named the owner decisions D1 to D3, which collide with D1 to D4 of Amendment 2026-11-28; the draft now names them by content. Rows 7 and 12 were UNAVAILABLE to the seat (no shell); the writer ran both commands, results above.

Round 1 revision, 2026-12-01 (after the six-seat round 1 of `.project-toolkit/critique/ADR-057-debate-log-5.md`):

| # | Claim | Kind | Check | Result |
|---|---|---|---|---|
| 15 | The read binds 464 case and grader files that hash to `f4f35cd45d3bdb5d1a6b46c586e970523dbda124` at 01684fd8cf and at 53e65aae06. Row 12 is superseded by this narrower binding. | behavior | `git ls-tree -r <ref> -- evals/agents \| grep -E '	evals/agents/[^_/][^/]*/verdict-[^/]+/(prompt\.md\|graders/[^/]+\.md)$' \| git hash-object --stdin`, and `grep -c` of the same rows, at both refs | Same 40-hex value and 464 rows at both refs. VERIFIED |
| 16 | 29 `.md` files are in `src/claude/agents/`, and 11 agents have a case tree. | count | `ls src/claude/agents/*.md \| wc -l`; row 3 | 29 and 11. VERIFIED |
| 17 | The PR A1 trust passes cost $0.235463 over 4 ledger lines. | count | sum of `cost_usd` over the `"skill": "agent:` lines of `evals/skills/ledger.jsonl` | 0.235463. VERIFIED |
| 18 | No agent and no skill corpus has a `split.json` on this branch. | absence | `ls evals/agents/*/split.json evals/skills/*/split.json` | No match in either tree. VERIFIED |
| 19 | Every case of the 5 small agents has deterministic `regex` graders, so gated counts equal directory counts. | count | analyst seat round 1 read of the grader files | Two `regex` graders with `arm: both` per case. VERIFIED by the analyst seat, not rerun by the writer |

Round 2 revision, 2026-12-01 (after round 2 of `.project-toolkit/critique/ADR-057-debate-log-5.md`):

| # | Claim | Kind | Check | Result |
|---|---|---|---|---|
| 20 | The runner copies the whole agent tree into the staged root (`evals/agents/run.py:155`), and no tracked file under an agent tree is outside the 464 bound paths at 53e65aae06. | behavior, count | read `evals/agents/run.py:151-156`; `git ls-files evals/agents` filtered to agent trees, minus the 464-path pattern, counted | `shutil.copytree(source, cases / agent)` at line 155 on 2026-12-03 (163 earlier that day, 157 on 2026-12-02, 139 at 53e65aae06); 0 extra files. VERIFIED |

## Amendment 2026-12-02 (agent evidence safety and provenance)

| Claim | Kind | Check | Result |
|---|---|---|---|
| The existing amendment retains schema 2 and the hand-built aggregate limit. | behavior | Read item 3 of the 2026-12-01 amendment and the 2026-11-28 item 6 in ADR-057. | VERIFIED. Both provisions are explicit. |
| The November 28 amendment counts refusals as failures. | quote | Read the run-classes paragraph in the 2026-11-28 amendment, item 3. | VERIFIED. The text says a refusal counts as failed on both sides. |
| A2 review at `8d1fe7ab92` (2026-12-02) reports model identity, stored classification, and trust/gate scoring gaps. | behavior | Read the independent specification review result in the A2 session. | VERIFIED, review findings, not a claim that any change has passed. |
| The owner approved the expanded scope and revised refusal policy on 2026-12-02. | behavior | Owner answers to decisions D1 and D2 in the A2 session. | VERIFIED, user-stated decision. |

The new Decision items specify intended behavior, not current implementation claims.

## Amendment 2026-12-08 (noise-aware agent regression gate)

Rows marked "session" were produced in the A3 session from session evidence outside Git (`~/src/scratch/a3-iso/`); a reviewer cannot re-run it from the repository. Round 1 of `ADR-057-debate-log-8.md` deferred committing the script and aggregates (see that log).

| Claim | Kind | Check | Result |
|---|---|---|---|
| Amendment 2026-11-28 item 5 says "The floor binds the keep decision of a hillclimb, not the regression gate." | quote | read `ADR-057-prompt-behavioral-evaluation.md:437` | VERIFIED. The Noise floor row ends with that sentence, now followed by a supersession pointer. |
| Amendment 2026-11-28 says "A null edit can still be blocked or kept by chance, and no override flag exists." | quote | read `ADR-057-prompt-behavioral-evaluation.md:455` | VERIFIED. |
| ADR-127 decision 7 item 7 says "Each scenario of either kind must pass every scored run on the after side." Its purpose is at lines 192 to 194. | quote | read `ADR-127-workflow-skills-are-script-drivers.md:192-195` | VERIFIED. |
| The Noise floor row measures the fraction of scored runs passing the declared deterministic grader set. | quote | read `ADR-057-prompt-behavioral-evaluation.md:437` | VERIFIED. |
| The stable-base fraction comes from Amendment 2026-09-30. | path | read `ADR-057-prompt-behavioral-evaluation.md:286` heading | VERIFIED. |
| `required_passes` is at `skill_rewrite_case_stats.py:43`; `compare_noise_aware` at 233; the flip line at 249; the after-runs line at 250; the floor test `drop > floor + EPSILON` at 255. | path | `grep -n` on the working tree, 2026-12-08 | VERIFIED. |
| The old reason text is "after score X is below baseline Y". | quote | read `skill_rewrite_case_stats.py:204` | VERIFIED. |
| `FLOOR_MAX = 0.1` at `skill_rewrite_receipt.py:68`; the floor check at 191; `floor_findings` at 320; the routing at 321. | path | `grep -n` on the working tree, 2026-12-08 | VERIFIED. |
| The tier checks run for agent case trees only; the tier check is at `skill_rewrite_cases.py:290` and the merge-base tier removal block and override at 294-296. | path | `grep -n` on the working tree, 2026-12-08 | VERIFIED. |
| The agent tier uses 3 runs and the security tier 5. | behavior | `skill_rewrite_receipt.py:64-65` | VERIFIED. |
| The only `tier` value in `evals/` is `"security"`. | absence | `grep -rho '"tier": *"[^"]*"' evals/`, 2026-12-08 | VERIFIED. One hit. |
| Receipt floors are 0.04378634673444751 (`50d3bb4824`) and 0.02857142857142857 (`aa8d78c8d4`). | count | `trust.floor.floor` of the baseline and candidate receipts on local branches `a3-orchestrator-receipts` and `a3-orchestrator-receipts-o3` | VERIFIED in session; the branches are not pushed. |
| The orchestrator tree has 35 gated cases at both commits. | count | `aggregate_stats` over `read_tree` at each commit | VERIFIED in session. |
| `compare` failed 12 of 12 ordered same-agent pairs; with verdict-S24 removed, 3 of 6 failed at `aa8d78c8d4` on verdict-S2 and verdict-S19. | count | session script calling `aggregate_stats` and `compare` | VERIFIED in session. |
| Plug-in replay at 3 runs: shipped 90.2% and 86.6%; r2 98.1% and 97.0%, two-case catch 63.6% and 72.4%; shipped two-case catch 95.0% and 95.7%; probe and forced-zero 100%; `compare` 0.0%. | count | `replay_rules.py`, 4000 trials, seed 7 | VERIFIED in session, 2026-12-08 run. |
| At 5 runs: shipped 85.1% and 85.2%, two-case catch 99.9%; `compare` 0.0%. | count | `replay_rules.py`, `for n in (3, 5)`, seed 7 | VERIFIED in session, 2026-12-08 run. |
| Flake block kept blocking: 47.5% and 49.9% at 3 runs. Per-case Jeffreys: 62.1% and 61.4%. | count | `replay_rules.py`, seed 11 block | VERIFIED in session, 2026-12-08 run. |
| Pooled-class model: fail 13.1% and 12.8% (PASS 86.9% and 87.2%); 270 and 288 stable runs; failures with a flip 95% to 99% across plug-in and pooled-class. | count | `why_fail.py`, 4000 trials, seeds 11 and 13 | VERIFIED in session, 2026-12-08 run. |
| Fit check: all 6 ordered pairs PASS at `50d3bb4824`; 4 of 6 at `aa8d78c8d4`, with baseline to candidate FAIL on a verdict-S19 flip and rerun to candidate FAIL on verdict-S19 and verdict-S2 flips; 10 of 12 overall. | count | `all_pairs.py` over the stored aggregates | VERIFIED in session, 2026-12-08 run. |
| Owner decisions D9 = B and D10 = A on 2026-12-08. | behavior | owner answers in the A3 session | VERIFIED, user-stated decision. |

## Amendment 2026-12-17 (retire owner-read attestation)

Checked on the working tree of `feat/retire-owner-read-attestation` on 2026-12-17, base `680237fcaa`.

| Claim | Kind | Check | Result |
|---|---|---|---|
| The owner directed on 2026-12-17 to skip the owner attestation, keep validation, and remove the human from the loop. | behavior | The owner message of 2026-12-17 to the coordinating session | VERIFIED, user-stated decision. The amendment paraphrases it and is its durable record. |
| Amendment 2026-11-28 item 8 says "Cases and graders from a PR the owner has not read do not run in a paid pass." | quote | Read `.project-toolkit/architecture/ADR-057-prompt-behavioral-evaluation.md:448` | VERIFIED. The sentence is struck through and a supersession pointer follows. |
| Amendment 2026-12-01 item 6 and its Consequences paragraph carry the `owner-read.json` clauses. | quote | Read `.project-toolkit/analysis/ADR-057-amendment-2026-12-01-agent-corpus-migration.md:14-15,19` | VERIFIED. Line 15 holds the supersession note. |
| The removed code held two hashes: `read_hash` (verdict prompts and graders) and `read_hash(trust=True)` (every tracked file under `_TRUST_PREFIX`). | behavior | `git show 680237fcaa:scripts/validation/skill_rewrite_owner_read.py` lines 24, 47-61, 66-83 | VERIFIED. |
| `read_hash`, `OWNER_READ_FILE`, `_owner_read_problem`, and `_TRUST_PREFIX` appear in no code, test, doc, or eval file at head. Dated records under `.project-toolkit` (ADR-078 ledger line 26) and these new files, including `ADR-057-debate-log-10.md`, still name them. | absence | `git grep -n "read_hash\|OWNER_READ_FILE\|_owner_read_problem\|_TRUST_PREFIX" -- scripts evals tests docs src .github` on 2026-12-17 | VERIFIED. Zero hits. `evals/agents/owner-read.json` is deleted. |
| Live and historical text that still names `owner-read.json`: this amendment, the ledger, ADR-057 line 495 (line 448 is the struck owner-read sentence, which names no file), the 2026-12-01 amendment lines 14 and 15, `scripts/eval/README.md`, `skill_rewrite_owner_read.py:7`, `tests/test_agent_cases_owner_read.py:3,83-94` (test text that names the retired file), ADR-078 line 415, `ADR-078-amendment-2026-12-04-claims-ledger.md:26`, `ADR-057-debate-log-5.md:40`, `ADR-057-debate-log-11.md:26,68`, and two `.serena/memories` notes. | classification | `git grep -n "owner-read.json"` on 2026-12-17, and `grep -n -i "owner read"` in the two memory notes (lines 90, 109, and 102) | VERIFIED. Each hit is a retirement pointer or a dated record. The two memory notes are stale and are not written from this worktree. |
| The tracked `evals/agents/_trust/` tree holds 5 files at `680237fcaa` (2026-12-17), and all match `_TRUST_BOUND`. | count | `git ls-files -z evals/agents/_trust` and `test_the_tracked_trust_tree_matches_the_allowed_layout` | VERIFIED. |
| `_trust_unbound` runs on a `--trust` pass, and `_unbound` runs only for a named agent. | behavior | Read `scripts/validation/skill_rewrite_owner_read.py:77-110,142-149,169` | VERIFIED. |
| The local guards are `_dirty` (line 58), `_unbound` (line 77), `_trust_unbound` (line 95), `_ignored` (line 111), `_refusal_reasons` (line 123), `_trust_reasons` (line 163), and `refusal` (line 189) in `scripts/validation/skill_rewrite_owner_read.py`, and `trust_grants` (line 262) in `scripts/validation/skill_rewrite_trust_grants.py`. | path | Read both files | VERIFIED at `9d26cbeeed` (2026-12-17). |
| `trust_grants` refuses a `--trust` pass when a trust case prompt, or any tracked `prompt.md` under `evals/agents/_trust/`, has `allowed_tools` other than `[]`, `artifact_publish` other than `false`, either key absent, a repeated key, a key outside the eight in `PROMPT_KEYS`, U+0085, U+2028, U+2029, or CRLF fences; when a directory under `cases/`, tracked or not, has the name of a repo-local skill; when the probe carries a key beyond `name` and `description`, or fences other than exactly `---`; or when a file is not a regular file, does not parse, cannot be decoded, is not UTF-8, holds more than 1 MiB (`MAX_FILE_BYTES`), nests brackets deeper than `MAX_NESTING` (32), holds a number of more than 1000 digits, or holds more than `MAX_LINES` (100) frontmatter lines; or when the probe frontmatter holds more than `MAX_PROBE_CHARS` (4096) characters or an `&`, `*`, or `!`. `_unreadable` checks the frontmatter text before any parser runs: for a case prompt it drops double-quoted JSON strings, then refuses a run of more than 1000 digits and bracket or brace nesting deeper than `MAX_NESTING`; for the probe, which is YAML, it refuses the same digit run and more than `MAX_NESTING` opening brackets, counted without regard to quotes. A refused case prompt gets the same reason on every interpreter, whatever the recursion limit or the integer digit limit. A probe `name` or `description` that is not text refuses, so block-style YAML nesting in those two keys is refused whether the parser overflows or reads it. Block nesting under another probe key still refuses, through the key check or the parser, with a reason that can vary. The probe checks keep the loader of the probe, which compares every key with each earlier key, to a small mapping without anchors, aliases, or tags. It reads the working tree. | behavior | Read `scripts/validation/skill_rewrite_trust_grants.py:30-43` (`PROMPT_KEYS`, `PROBE_KEYS`), `:47-115` (`_JSON_STRING`, `MAX_NESTING`, `MAX_LINES`, `_depth`, `_unreadable`), `:118-218` (the file checks), `:221-234` (`_staged_skill`), `:262-298` (`trust_grants`, `_file_grant`), and `evals/skills/run.py:71-80` for the staged skill (a symlinked `.claude/skills/<name>` entry is exempt there and in `_staged_skill`). `tests/validation/test_skill_rewrite_trust_grants.py` holds 88 tests: a parametrized grant test of 59 cases (among them the nesting limit with brackets, braces, closers in strings, and closers first; the same limit for the probe with quotes and closers in strings; the digit limit; a probe `name` that is a block list, a probe and a prompt of more than 100 frontmatter lines, and a probe with an anchor, an alias, a merge key, a tag, or a key flood on one line), and the remaining tests cover a 600-digit number and a string holding brackets, which are not refused, hostile lines of 80 KB refused through the whole guard in under 2 seconds (six cases), a prompt and a probe of more than and of exactly 1 MiB (four cases), the `RecursionError` backstop for a prompt and the probe, the pin of `TRUST_PROBE` to `TRUST_AGENT`, brackets in the probe body, which are not counted, an empty probe block with an allowed prompt key, a non-UTF-8 file (two cases), a staged local skill, an empty untracked directory named after a local skill, a shipped skill name, the key set against the converter output, an error with no message, an unreadable `cases/` directory (`OSError`, caught in `refusal`), a symlinked prompt, a hidden index edit, a grader file, an agent pass, and the five-grant cap. `tests/validation/test_skill_rewrite_owner_read_paths.py` holds 26 tests (114 in both files), among them `test_the_committed_trust_tree_grants_nothing`, which runs the whole guard on the committed bytes. On 2026-12-17, at `9d26cbeeed`, I ran twenty-five mutations over the 114 tests of both files and restored the source after each. The unmutated run passed 114. Failed tests per mutation: read only `cases/oracle/prompt.md` (2), take case names from `git ls-files` (1), drop the `trust_grants` call from `_trust_reasons` (71), drop the regular-file check (1), catch no `OSError` in `refusal` (1), let an `artifact_publish` of `0` pass and no other value (1), refuse an `artifact_publish` of `true` only, so `0` and an absent key pass (2), drop the type-name fallback of `refusal` (1), drop `tags` from `PROMPT_KEYS` (22), skip the nesting refusal (9), count `[` and not `{` (1), let the depth go below zero (1), keep strings in the prompt count (2), count the probe by depth and not by openers (1), drop the digit check (2), count the whole probe file instead of its frontmatter (2), drop the probe text check (1), drop the `RecursionError` arm of `_prompt_unreadable` (2), write the string pattern as `"(?:[^"\\\n]|\\.)*"`, which backtracks (2: the timing cases), drop the line cap (2), drop the probe character cap (3), drop the anchor, alias, and tag check (7), drop `!` from that check (4), drop the file size cap (2), and compare the file size with `>=` (2). At `9d26cbeeed` the two files passed on Python 3.14.8 and 3.15.2 and with `PYTHONINTMAXSTRDIGITS` set to 0, 640, and 4300, and the grant file passed with a recursion limit of 200 and of 1,000,000 (on a 512 MB stack). | VERIFIED for the guard. |
| The committed `_trust` tree passes the grant check. | behavior | `refusal(repo, None, trust=True)` returned `""` on the 5 tracked files at `642b11d549` (2026-12-17); `test_the_committed_trust_tree_grants_nothing` repeats it in CI on the current files. | VERIFIED by the CI test. |
| Case prompts are read with `skill_cases.parse_frontmatter` (`scripts/eval/skill_cases.py:50`, JSON values, last repeated key wins) and the keys with `skill_cases.frontmatter_lines` (line 31, the fence reader that `parse_frontmatter` also calls) and the probe with `parse_frontmatter` of `scripts/hook_utilities/frontmatter_block.py:271` under PyYAML, which that module's loader rejects for a repeated key. No new value parser exists. | path | Read both definitions and the imports at the top of `skill_rewrite_trust_grants.py` | VERIFIED for the guard. How the host parses a case prompt is not proved by any repository file. |
| Both trust prompts set `allowed_tools: []` and `artifact_publish: false`, and the probe has no `tools` key. | quote | Read the 3 tracked prompt and probe files under `evals/agents/_trust/` at `fa841a4c1c` | VERIFIED. |
| The repository states no host default for an absent `allowed_tools` or `artifact_publish`, and no smoke result shows that `allowed_tools: []` denies every tool. The one default found is for the HTML report (ADR-057 line 448), which `--no-publish` overrides. `SPEC-plugin-eval-migration.md:103` and `migrating-to-plugin-eval.md:52` describe `allowed_tools` as the read-only set, and the spec lists host items as UNCONFIRMED (`SPEC-plugin-eval-migration.md:361`). | absence | Read ADR-057 line 448 and `src/claude/skills/skillopt/scripts/_skillopt_plugin_eval.py` (`--no-publish`, lines 112 and 136); `git grep -n -i "allowed_tools"` over `*.md` outside `evals` and `.serena`, on 2026-12-17; `claude plugin eval --help`; `scripts/eval/_control_ablation_claude.py:106-110` keeps `--tools` apart from `--allowedTools`. | VERIFIED for that scope. Spec text is intent, not a host result. The guard refuses an absent key for that reason. |
| An agent that omits `tools` inherits them. | quote | `.claude/rules/claude-agents.md:35` (MUST item 9: "omitting `tools` inherits it", said of the subagent grant that includes `Agent`) | VERIFIED as a repository rule. The repository holds no run that shows how the host combines it with a case `allowed_tools`. |
| The removed `owner-read.json` recorded commit `718c19858f` dated 2026-12-14 for its verdict hash. | quote | `git show 680237fcaa:evals/agents/owner-read.json`: `"commit": "718c19858f"`, `"date": "2026-12-14"`; `git log -1 718c19858f` shows 2026-12-14 | VERIFIED. |
| All 145 verdict prompts under `evals/agents/<agent>/` carry `allowed_tools: ["Skill", "Read", "Glob", "Grep"]` and `artifact_publish: false`. The converter writes both from constants, so the CI parity test binds them to the converter. No grant check runs before a local paid pass. | count | `git grep -h '^allowed_tools:' fa841a4c1c -- 'evals/agents/*/verdict-*/prompt.md'` piped through `sort | uniq -c` on 2026-12-17: one value, 145 lines; same for `artifact_publish`. Read `scripts/eval/convert_skill_scenarios.py:43,562-563`. | VERIFIED. Flagged in the PR body, not changed. |
| The old `_unbound` read `git ls-files` without `-z`, so a quoted stray path never matched `_BOUND` and was refused. | behavior | `git show 680237fcaa:scripts/validation/skill_rewrite_owner_read.py` line 13 of `_unbound` | VERIFIED. The change affects the message and a legitimate non-ASCII path. |
| `evals/agents/run_guards.py` holds `require_regular_inputs` (line 20) and `owner_read_refusal` (line 36), and `evals/agents/run.py:318` calls it. | path | Read both files | VERIFIED. |
| `evals/skills/run.py:96-109` adds `--no-publish` and `--trust-plugin` and refuses a `--publish` argument. `evals/skills/run.py` holds no owner-read check. | path | Read the lines; `grep -n -i owner evals/skills/run.py` returns 0 hits | VERIFIED. |
| The agent runner allows only a fixed set of host arguments. | behavior | Read `evals/agents/run.py:39-43` and `evals/agents/run_args.py` | VERIFIED. |
| The pytest workflow runs every partition in full on every PR. | behavior | Read `.github/workflows/pytest.yml:8-14`, `scripts/ci/run_pytest_partition.py:2-8`, and `ADR-101-enforcement-planes.md:33` (selector retired 2026-10-08, owner amendment 2026-12-02) | VERIFIED. |
| `check_skill_rewrite_evidence.py` runs in CI at `.github/workflows/pr-validation.yml:336`. It applies `JUDGE_PATHS` (line 316, prefix at line 331, `_trust` at line 340) and the `cases_sha256` receipt match only to a gated skill or agent body. | path | Read the script lines 411-413 and the workflow lines 320-336 | VERIFIED. A change with no gated body is not examined. This change adds `scripts/eval/skill_cases.py` at line 320, because the grant check imports it: `test_every_module_the_gate_and_both_runners_load_is_a_judge_path` failed with that module missing, and passes with it (2026-12-17). |
| The converter skips directories that start with `_`. | path | Read `scripts/eval/convert_agent_scenarios.py:216,225` | VERIFIED. So the parity test never reads `_trust`. |
| `agent-safety` is named in no file under `.github/workflows`, and `.github/scripts/quality_gate_agents.py:15,28` is the only hit under `.github`. | absence | `git grep -n -i "agent-safety\|agent_safety" -- .github` on 2026-12-17; the axis text lives in `src/claude/skills/review/references/agent-safety.md` | VERIFIED. No workflow calls that script. |
| `tests/test_convert_agent_scenarios.py:_is_gate_input` allows only `<agent>/split.json`. | path | Read the function and `test_check_passes_on_the_committed_tree` at line 265 and `test_check_fails_on_a_loose_file_in_an_agent_directory` at line 305 | VERIFIED. |
| PR #8009 merged on 2026-12-12 at `9e5b10e4084e`. Its body records the 2026-12-06 review at `054a36dce3` with conditions 1 to 5. | behavior | `gh pr view 8009 --repo rjmurillo/ai-agents --json state,mergedAt,mergeCommit,body` | VERIFIED. |
| `evals/agents/ledger.jsonl:15` records an `owner_safety_waiver` dated 2026-12-11 with scope "ADR-057 item 6 independent safety approval for A3 on current revision". | quote | Read `evals/agents/ledger.jsonl` line 15 | VERIFIED. |
| `ADR-057-amendment-2026-12-02-agent-evidence-safety.md:16` holds the gate sentence, two sentences without an A3 scope, and a closing sentence. | quote | Read the line | VERIFIED. |
| `skill_rewrite_owner_decision.py:37` defines `OWNER_DECISION_FILE`, the file applies to skills only, and `.github/CODEOWNERS:139` routes it to the owner. | path | Read the module docstring, line 37, and CODEOWNERS; `git diff -- scripts/validation/skill_rewrite_owner_decision.py` is empty | VERIFIED. |
| ADR-078 lines 414-415 describe the owner read and the hash as measured on 2026-12-04. | path | Read `.project-toolkit/architecture/ADR-078-autoplan-orchestrator-router-boundary.md:410-415` | VERIFIED. |
| PR #8169 (`fix/implementer-s5-s6-verdict-cases`) changes verdict cases. | behavior | `gh pr view 8169 --repo rjmurillo/ai-agents --json state,headRefName,title` | VERIFIED on 2026-12-17: state OPEN, head `fix/implementer-s5-s6-verdict-cases`, title "repurpose implementer S5 and S6 for live scaffold hard stops". The amendment states no merge or CI result for it. |
| CI refuses a stray tracked file under an agent directory through the converter `--check`. | behavior | Copied `evals/agents` to a scratch directory, added `qa/notes.md`, ran `uv run python scripts/eval/convert_agent_scenarios.py --repo-root . --out <copy> --check` on 2026-12-17; read `convert_agent_scenarios.py:236-247` | VERIFIED. Exit 1 with `extra: qa/notes.md`. The `_trust` tree is outside the converter (line 216). |
| The PR #8009 body lists five conditions: 1 the runner starts outside any git checkout with `--out` under a scratch directory; 2 the environment holds only `PATH`, an empty `HOME` and `CLAUDE_CONFIG_DIR`, `DISABLE_AUTOUPDATER`, `UV_CACHE_DIR`, `ANTHROPIC_BASE_URL`, and `ANTHROPIC_AUTH_TOKEN`; 3 the offered tools are a subset of Skill, Read, Glob, Grep, ToolSearch, and TaskStop, with `dontAsk`; 4 a trace scan stops the campaign on any other tool call; 5 "Only the 6 agents above and `--trust` run. A corpus change needs a new review." | quote | `gh pr view 8009 --repo rjmurillo/ai-agents --json body`, section "Safety approval", read on 2026-12-17 | VERIFIED. |
| No guard in `evals/agents/run*.py` or `evals/skills/run.py` enforces conditions 2, 4, or 5, and none pins the condition 3 subset. `trust_grants` in `skill_rewrite_trust_grants.py`, outside that search scope, pins an empty tool list for the `_trust` prompts only. `run_args.py` blocks flag widening only. `build_root` (`evals/skills/run.py:61-64`) enforces only the `--out` half of condition 1. | absence | `grep -n -i "dontAsk\|CLAUDE_CONFIG_DIR\|DISABLE_AUTOUPDATER\|allowedTools\|trace scan" evals/agents/run*.py evals/skills/run.py` and, for condition 5, `grep -n -i -E "ELIGIBLE|only the|allowed_agents|AGENTS *=|choices=" evals/agents/run.py evals/agents/run_guards.py evals/agents/run_args.py` (3 hits, all prose in a docstring or comment: `run.py:27`, `run.py:338`, `run_args.py:6`; none is a guard) on 2026-12-17, read of `run_args.py:27-28,73-75` | VERIFIED for that scope. `scripts/eval/_claude_cli.py` holds isolation helpers that these runners do not import directly. The adapter `src/claude/skills/skillopt/scripts/_skillopt_plugin_eval.py:221` runs the host command with no `env=`. |
| The 2026-12-11 waiver note reads "Owner affirmed proceeding without independent proof of host isolation for current plugin execution." The ledger path is excepted from the dirty check, and CODEOWNERS has no entry for `evals/agents`. | quote | Read `evals/agents/ledger.jsonl:15`, `skill_rewrite_owner_read.py:40,65`, and `grep -n "evals/agents\|ledger.jsonl" .github/CODEOWNERS` (0 hits) | VERIFIED. |
