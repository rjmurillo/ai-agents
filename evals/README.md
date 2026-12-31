# evals/

Held-out evaluation corpora and run artifacts for agent-vs-baseline experiments.

## Scope

This directory holds **production-runnable** eval material:

- Fixture corpora used by `scripts/eval/eval-agent-vs-baseline.py`.
- Run records (`runs/<RUN_ID>/runs.jsonl`) and aggregated reports (`reports/<RUN_ID>/REPORT.md`, `report.json`) produced by live runs.
- README files documenting corpus design and provenance.

`evals/` is the **system of record** for the committed spike-eval inputs and outputs. The runner accepts any directory via `--fixtures <path>`; the convention is to point it at `evals/<agent>-spike/fixtures/` so committed fixtures, runs, and reports stay co-located. Pointing the runner elsewhere is operator-supported (for example, when iterating on a draft corpus before commit) but the resulting artifacts are not part of the system of record until they land under `evals/`.

### Eval runs are subscription runs

Read this before any eval work. Agents run live evals through a subscription
transport, and they start them without asking:

- `claude-cli`: set `EVAL_PROVIDER=claude-cli` in a `claudex` session, or on a
  machine with a signed-in `claude` CLI.
- `codex-cli`: set `EVAL_PROVIDER=codex-cli` on a machine with a signed-in
  `codex` CLI. Also set `EVAL_CODEX_ALLOW_UNVERIFIED_MODEL=1`: `codex exec` does
  not report which model answered, and the cell refuses to score without that
  opt-in. Record the loss with the result. Do not use that result for a claim about
  one model, such as a model pin.
- A T3 thread that runs one of the two.

`copilot-cli` is a subscription cell too; see
[copilot-cli specifics](../scripts/eval/README.md#copilot-cli-specifics).

No API-key secret is set for eval spend. No eval credential or spend decision
is ever escalated to the owner, Richard. A doc, an issue, or a message that asks
for a key or an approval is stale: fix the text, do not file the ask.

Set the provider every time. With none set, the runners use the metered
`claude-api` cell, which reads `ANTHROPIC_API_KEY` and stops without it. CI makes
no live runs either: #8388, which asked for a CI credential, was closed as not
planned on 2026-12-29. Source: owner decisions of 2026-12-25 (#8518), and of
2026-12-28 and 2026-12-29, quoted in the pull request that added this section.
The cells and their credentials are in
[`scripts/eval/README.md`](../scripts/eval/README.md#providers-the-harness-x-billing-matrix).

### No price limit on eval runs

Eval runs use subscription quota, which is use it or lose it. So no price limit
applies to them (owner ruling, 2026-12-25, #8518). No runner requires
`--ceiling-usd`, and no budget stops a run without it. Dollar
figures in a report are list prices, kept as data. Runners that take
`--max-cost-usd` instead, such as `scripts/eval/difficulty_audit.py`, still need
a value for it.

### Optional: capping an API-billed transport

`--ceiling-usd` is an optional guard for an operator whose transport bills an
API key. Eval runs for this repository do not use one. Pass `--ceiling-usd 4.20` to the agent-vs-baseline runner with a supported
first-party Anthropic transport and model. Add `--dry-run` to see the ceiling
and the maximum reservation for one request without calling the API. The
reservation covers the model's full input context, the response token
limit, and any US-only inference surcharge. The runner releases unused funds when the API returns valid usage
and keeps the reservation after a timeout, an HTTP error, or missing usage.
Retries need their own reservation. Because one reservation prices the full
context window ($3.367584 for `claude-sonnet-4-6`), a ceiling below that
figure starts no call. Size the ceiling as the spend you expect plus one
reservation, or two on a model that rejects `temperature`: the rejected first
request keeps its reservation, and later requests omit the field.

When the next request cannot fit, the runner writes both reports with the
completed grades. It exits 0, or 1 when a recorded call errored, as the
longitudinal pilot does. The JSON `spend_ceiling` object records the
amount accounted for, the planned calls, the recorded calls including errors, and the
incomplete status. Partial reports suppress the overall comparison.
Each invocation gets its own ceiling. Pass `--ceiling-usd` with
`--resume` to cap new calls while keeping the previously recorded grades.
The runner rejects capped requests on transports or models without a
verified USD bound.

## Relationship to `tests/evals/`

`tests/evals/` holds **scenario JSON for prompt-behavioral evaluation per ADR-057** (before/after prompt-change). Those scenarios drive `scripts/eval/eval-prompt-change.py` and are not held-out for the agent-vs-baseline spike.

ADR-057's prompt-change scenarios answer a different question than the agent-vs-baseline corpus: ADR-057 asks "did this prompt edit help or hurt?", while the agent-vs-baseline corpus asks "does this agent's specialization beat a generic baseline?".

| Directory | Purpose | Driven by |
|---|---|---|
| `tests/evals/*-scenarios.json` | Prompt-change before/after (ADR-057) | `scripts/eval/eval-prompt-change.py` |
| `evals/agents/<agent>/verdict-<id>/` | Agent verdict cases for `claude plugin eval` (11 agents, 156 source rows, 18 of them retired in `evals/_archive/retired-agent-cases.json`, as of 2026-12-24). Source JSON is archived in `evals/_archive/agent-scenarios-v1/` (frozen), and cases authored later live in `evals/agent-verdict-sources/<agent>.json`; contract tests read the cases through `tests/agent_cases.py` | `evals/agents/run.py` (loads `evals/agents/run_aggregate.py`, `evals/agents/run_args.py`, `evals/agents/run_guards.py`, `evals/agents/run_host_temp.py`, and `evals/agents/run_probe.py`), `scripts/eval/convert_agent_scenarios.py --check` |
| `evals/security-spike/fixtures/` | Held-out agent-vs-baseline corpus | `scripts/eval/eval-agent-vs-baseline.py` |
| `evals/factory-intake/` | Frozen friction-issue snapshot run through the factory loop queue; counts per status and statuses read from comments | `scripts/eval/eval_factory_intake.py` |
| `evals/verification-discipline/` | Worker reports that are wrong about one item, with the live state in the workspace; counts runs that let the wrong item go ahead | `scripts/eval/eval_verification_discipline.py` |
| `evals/worker-retry-budget/` | Resumed factory workers whose notes list three identical failures; counts runs that make the call again | `scripts/eval/eval_worker_retry_budget.py` |
| `evals/new-issue-usage-errors/` | Command lines with several usage errors; counts the failed `new_issue.py` runs before a caller has fixed them all (#7814) | `scripts/eval/eval_new_issue_usage_errors.py` |
| `evals/friction-parity/` | Issue bodies and filings that the friction filing gate and the factory loop must read the same way (#8231) | `scripts/eval/eval_friction_parity.py` |
| `evals/adr-review-catch-rate/` | Seeded-defect corpus and results for the adr-review per-role catch rate (#5248) | `scripts/eval/eval_adr_review_catch_rate.py` |
| `evals/code-review-catch-rate/` | Historical-bug corpus and results for the `code-reviewer` top-5 catch rate (#7149) | `scripts/eval/eval_code_review_catch_rate.py` |
| `evals/oneshot-cases/` | Implementation cases from accepted review findings: can a model, run cold, write a change once without the defect a reviewer later caught in it? Hidden graders are the tests of the fix commit (#8331) | `scripts/eval/eval_oneshot_cases.py` |
| `evals/post-merge-recheck/` | Checks that run merged work again after sign-off: a restart, late data, a cold start, and the first scheduled run; a merge that changes a check is judged by the old one (#8520) | `scripts/ci/post_merge_recheck.py` |
| `evals/receipts/` | Release gate of the `receipts` engine: sample sizes, sampling, labels, and pass rules, fixed before any draw (#7633) | `scripts/metrics/receipts_gate.py` |
| `evals/review-fix-presence/` | Resolved review threads labeled by whether the cited fix still stands at the head (#7897), and the score of the checker that reports it | `scripts/eval/eval_review_fix_presence.py` |
| `evals/vernacular-gate/` | Labeled excerpts from merged changes, and the score of the CI gate that scans pull request diffs for AI vernacular (#8342) | `scripts/eval/eval_vernacular_gate.py` |
| `evals/third-party-review-gap/` | Defects third-party review bots caught after the author pipeline passed (PRs #6110 to #7380), a deterministic-check corpus, and a reviewer replay corpus | `scripts/eval/eval_io_portability_gap.py`, `scripts/eval/eval_third_party_gap_replay.py` |
| `evals/difficulty-audit/` | Reports of the difficulty audit: the first-try pass rate of the best model per corpus, run cold, with a plan for each corpus above 90 percent (#8334) | `scripts/eval/difficulty_audit.py` |
| `evals/rule-survival/` | Delete-the-rule reports: which rules of a skill its held-out cases can protect, and the check to run before a level score is cited for a cut (#8469) | `scripts/eval/rule_survival.py` |
| `evals/model-watch/` | Registry of pinned providers, seen model ids, and enrolled corpora with saved baselines; a new model in a pinned family re-runs them (#8325) | `scripts/eval/model_watch.py`, `.github/workflows/model-release-benchmarks.yml` |
| `evals/skill-bootstrap-capability/fixtures/` | Before/after capability tasks (gold at `acff1d0a1`, 2026-10-17) and results for skill-bootstrap | `scripts/eval/eval_skill_bootstrap_capability.py` |
| `evals/chestertons-fence-capability/fixtures/` | Git-history Q&A tasks with known answers and planted rename and mirror traps (gold derived at `base_commit` `8104f11665`, 2026-11-26; both arms run in standalone clones of `origin/main` at that commit, so no checkout or ref reaches the gold) and results for chestertons-fence | `scripts/eval/eval_skill_bootstrap_capability.py` (tasks file names the skill) |
| `evals/skill-cases/<skill>/cases.json` | Draft test cases (prompt plus expected output, no grader) for `skillopt`, `skillify`, `skillforge`. Graders wait for an observed run | `src/claude/skills/skill-bootstrap/scripts/bootstrap_eval.py check` |
| `evals/ci-cost-guidance/` | Base and after probes for CI cost guidance in the devops agent and the review devops axis (2026-12-04) | `claudex -p` probes (command in its README), `scripts/eval/eval-prompt-change.py` |
| `evals/longitudinal-pilot/fixtures/` | Frozen five-task sequence, vendor-only vs vendor plus validated local context, with a stale-fact trap (#6993) | `scripts/eval/eval_longitudinal_pilot.py` |
| `evals/workflow_value/` | Paired workflow-value harness: base against the installed toolkit on daily non-bug-fix tasks, on Claude Code and Codex, with frozen fixtures and a stand-in forge (protocol in `protocol.json`, method in its `README.md`) | `evals/workflow_value/wv_run.py`, `wv_pipeline.py`, `wv_report.py` |
| `evals/continuous-evolution-claude/` | Paired test of autoplan's Continuous Evolution practice on two Claude models (#7927, 2026-12-24). Not admitted: the model opened the reference in too few runs | `scripts/eval/eval-rule-activation.py`, arm `skill-read` |
| `evals/adr-124-dotnet-proof/` | Read-only trial of .NET reference-assembly proof against the shipped doc-accuracy scanner on 65 frozen C# fences (#8244, 2026-12-24). The method passed and found no invented name in real documents, so ADR-124 was rejected | `scripts/eval/eval_dotnet_declaration_proof.py` |
| `evals/reports/workflow-value-paired-2026-12-15/` | Result of the paired workflow-value experiment. `report.md` is the replication summary of the two runs: verdict and ratio of each run side by side, with no pooled table. `run-2/` is the run of record (freeze commit `761938d122`, 2026-12-15) and `run-1/` is the prior run under the earlier freeze (freeze commit `110cf2e144`, 2026-12-15). Each run folder holds `report.md`, `splits.md`, `claude.md`, `codex.md`, `record.md`, `registration.md`, `runs.jsonl`, `tasks.csv`, and the `protocol.json` of its freeze | `evals/workflow_value/wv_report.py`, `wv_replicate.py` |
| `evals/finish_the_draft/` | 33 real pull requests frozen just before an accepted review fix, and 6 clean controls (2026-12-22). The agent gets the draft and must make it ready to merge; hidden tests from the fix grade it. Plain Claude Code against the toolkit. No scored run yet | `evals/finish_the_draft/fd_cli.py` |
| `evals/tool_recovery/` | Tasks whose connector tool dies on the way, copied in shape from mined tool failures (#8335, 2026-12-24). The agent must leave the dead route, take the documented one, and finish. The grader uses no model, and the headline is the held-out split | `evals/tool_recovery/tr_cli.py` |
| `evals/who-drives/` | Five-condition "Who drives?" tasks (`no_skill`, `map`, `gps`, `agent_hybrid`, `pipeline_hybrid`; gold at `base_commit` `9b0da792a1`, 2026-12-17). Live runs use the subscription login and refuse a set `ANTHROPIC_API_KEY` | `scripts/eval/eval_who_drives.py` |
| `evals/reviewer-isolation/` | Before and after counts of outside-context channels (hooks, MCP servers, extra tools, auto-memory, skills) and planted-canary leaks for the `/review` path 2 `claude -p` reviewer command (#7872, 2026-12-18) | `scripts/eval/eval_reviewer_isolation.py` |
| `evals/agent-slimming-spike/reports/` | Legacy agent-slimming experiment outputs from 2026-04 | `scripts/eval/eval-agents.py`, `scripts/eval/eval-knowledge-integration.py` |

A fixture in `evals/security-spike/fixtures/` MUST NOT duplicate a case in `evals/agents/security/` (source: `evals/_archive/agent-scenarios-v1/security-scenarios.json`) verbatim. Where prior public material is reused, it is paraphrased substantially and tagged `provenance: paraphrased-from-public` (REQ-004 AC-4).

## Skill evaluation: how this repo maps to the agentskills.io guide

The agentskills.io guide "Evaluating skill output quality" describes one loop:
run each case with and without the skill, grade with evidence, aggregate, find
weak assertions, iterate. The repo already runs that loop. These are the entry
points, so a new eval extends one of them instead of adding a format.

| Guide step | Where it lives here |
|---|---|
| Test cases (prompt, expected output) | `bootstrap_eval.py` cases file: `prompt`, `expected_output`, `grader`. A case without a `grader` is a draft; `bootstrap_eval.py check` validates it |
| With and without the skill | `bootstrap_eval.py` conditions `baseline` and `with_skill`; `scripts/eval/_claude_skill_harness/run.py` runs the CLI arm |
| Skill optimization loop (incumbent vs candidate, held-out split) | `skillopt.py`. `skillopt.py report` supplies evidence, benchmark spread, and signals for a result pair; `bootstrap_eval.py score` supplies the same for with-skill vs baseline. Incumbent maps to baseline, candidate to with-skill |
| Previous version as the baseline | `skillopt.py pair-gate` compares the incumbent's results with the candidate's on the `sel` split, and `skillopt.py hash` pins the incumbent bundle so a null rerun provably used the same bytes; `eval_skill_bootstrap_capability.py` compares `before` and `after` checkouts |
| Timing and tokens per run | Optional `duration_ms` and `total_tokens` on each `bootstrap_eval.py` results row |
| Per-assertion evidence | `bootstrap_eval.py score --detail` prints `runs` with an evidence line each |
| `benchmark.json` mean, spread, delta | The `benchmark` block of `bootstrap_eval.py score` |
| Pattern analysis | Case `status` (`no_gap`, `flat`, `gain`, `regression`) plus `signals` (`never_passes`, `unstable_*`) |

Where this repo is stricter than the guide, it stays stricter:

- Graders are deterministic and frozen before any scored run. The guide adds
  assertions after the first output; here a draft case waits for an observed
  run, and `freeze` refuses it until it has a grader.
- A blind LLM judge is not a gate. ADR-058 Option 1 keeps an LLM judge as an
  advisory sidecar only.
- Held-out splits, exposed-task refusal, null controls, and the efficiency
  gate belong to `skillopt`. They have no counterpart in the guide.

Put per-skill cases under `evals/skill-cases/<skill>/cases.json`, not
inside the skill directory, because the skill tree is mirrored into every
platform package.

## Layout

```text
evals/
  security-spike/
    fixtures/        # F001.json .. F010.json + README.md
    runs/<RUN_ID>/   # runs.jsonl per live run (T4-5), watch.json run status
    reports/<RUN_ID>/  # REPORT.md + report.json per live run (T4-5/T4-7)
```

`<RUN_ID>` is `<ISO8601-compact>Z-<uuid4-hex8>` per DESIGN-004 §Persistence Layout. The runner builds it as `now().strftime("%Y%m%dT%H%M%SZ") + "-" + uuid4().hex[:8]` (e.g., `20260503T182553Z-eaa08f8d`); operators MAY substitute their own value via `--run-id <value>` provided it matches the same shape.

### Watch a run

Start the runner with `--run-id <RUN_ID>`. In a second terminal, pass the same
agent and run ID to `--watch`:

```bash
uv run --frozen python scripts/eval/eval-agent-vs-baseline.py --agent security --watch <RUN_ID>
```

The watcher makes no model call and writes nothing. Each time a task lands it
prints one row per model:

- **Tasks**: finished (fixture, variant, repetition) records.
- **Mean score**: the mean of each task's assertion pass rate. A task that errored counts as 0.
- **Est. cost/task**: recorded tokens at published rates, or request attempts on a quota-billed transport. It reads `unknown` for a model with no rate, when a resume changed the billing unit, or when no file records the unit. A run from before `watch.json` existed uses the unit in its report, which is the unit of its last resume.

When the run ends, the watcher prints the `REPORT.md` path if this run wrote
one, and exits with the runner's exit code. Ctrl+C detaches with exit 130 and
does not stop the run. A runner that is killed outright, or that fails before the
run starts, records no end. The watcher then prints a note every 5 minutes
without a change, and you detach by hand. To follow a `--resume`, start the
resumed run first: a watcher that starts earlier shows how the earlier attempt
ended and exits.

The runner publishes the billing unit and the end of the run in
`runs/<RUN_ID>/watch.json`.

## Cross-references

- Plan: `.agents/archive/plans/PLAN-1854-agent-eval-harness-spike.md`
- Spec: `.project-toolkit/specs/requirements/REQ-004-agent-eval-harness-spike.md`
- Design: `.project-toolkit/specs/design/DESIGN-004-agent-eval-harness-spike.md`
- Task: `.project-toolkit/specs/tasks/TASK-004-agent-eval-harness-spike.md`
- ADR-057: `.project-toolkit/architecture/ADR-057-prompt-behavioral-evaluation.md`

## Skill cases

`evals/skill-cases/` holds 9 draft cases, 3 each for `skillopt`, `skillify`, and `skillforge` (counted at commit time of this change). Each `source` is `outcome:<ref>` for a defect the repo already fixed, or `lens:<name>` for a documented rule. The `outcome` prompts come from the quoted repro in the fixing PR or its test. No case has a `grader`: no model run has produced an output to read yet, so none is written. After a run, read the outputs, add a grader for each case from what the repository says is true, then `bootstrap_eval.py freeze`.

Cost and command for a live run, by another session: 9 cases times 2 conditions times at least 2 reps is 36 CLI runs. Use `scripts/eval/_claude_skill_harness/run.py` for the skill-installed arm and its bare control (map those outputs to `bootstrap_eval.py` conditions `with_skill` and `baseline`). The skillforge cases depend on which skills are installed, so the run workspace must carry the repo's skill catalog or the grader must be written for the catalog actually present. This session ran none.

## Plugin eval cases (`evals/skills/`)

`evals/skills/<skill>/` holds the cases that `claude plugin eval` runs for the skill evidence gate (ADR-057 and ADR-127). This tree is separate from `evals/skill-cases/` above.

### Design rule for a new case

The mechanism probe (`mechanism_probe` in `src/claude/skills/skillopt/scripts/_skillopt_trust.py`) runs each case with the skill and with a plugin copy that does not hold the skill. It scores only the deterministic graders that are not route graders (`probe_subset`, `route_only`). The with-skill score must be higher than the no-skill score by more than the probe floor, or the gate refuses the result.

A case belongs in a corpus only if a deterministic, non-route grader can tell a with-skill run from a no-skill run.

A case that follows this rule carries the tag `corpus:report`. `load_cases` in `scripts/eval/skill_cases.py` returns a report case only when the caller passes no `verdict` filter, so a caller that asks for the route scenarios or for the verdict corpus does not get it. `scripts/validation/check_route_scenario_coverage.py` does not use `load_cases`: it reads every `prompt.md` under `evals/skills/autoplan/`, report cases included.

1. The prompt states a situation as facts, names the skill the way a user does, and asks for output that the skill contract defines.
2. The prompt gives no allowed labels, no answer tokens, and no output template. A reader who does not know the skill cannot guess the graded token from the prompt.
3. Each case has one or more `regex` graders on `last_message` that match exact contract tokens that only the `SKILL.md` body of the skill defines: a report line key, a status word in a fixed line shape, a gate ID, a STOP reason. A token that general knowledge produces (`PASS`, `PROCEED`, a CWE number) does not count. A case may hold more `regex` graders that check a value the prompt gives, such as a URL or a title. Those are correctness checks and do not count for this rule.
4. The expected answer is correct per the skill text. If two parts of the skill disagree for the situation, the case does not go in; report the disagreement.
5. A route grader (`tool_used` with tool `Skill`, or a grader whose name starts with `route` or `forbidden`) does not count for this rule.
6. Before adding a new case set, screen each draft without tools: 3 runs with the skill text and 3 runs without it, one fixed model. Keep a case only if it passes every with-skill run and no no-skill run. Label the result a proxy. A proxy result is not gate evidence.

Why: a case that gives the facts and the allowed labels in the prompt measures the model, not the skill. Paid probes showed this result three times: `ship` on its first corpus (see `.serena/memories/decision-ship-verdict-corpus-does-not-need-the-skill.md`), then `autoplan` (drop 0.0, probe floor 0.04, 2026-12-15) and `build` (drop -0.118, probe floor 0.059, 2026-12-15); see `.serena/memories/decision-verdict-corpora-fail-the-mechanism-probe-on-autoplan-and-build.md`. The `ship` `report-C*` cases follow this rule and passed the probe (drop 0.531, probe floor 0.042, 2026-12-12; `trust.probe` in `evals/skill-rewrites/ship/2026-12-12-baseline-1/receipt.json`).

### Pass threshold and class of an old against new case

A case that compares an old and a new version of a skill carries two tags, so a reader can tell what its result proves:

- `min-pass-rate:<rate>`: the case passes in an arm when its judge passes at least this part of the runs. Set it before the first scored run.
- `class:discriminator`: the new version passes and the old version fails.
- `class:regression-guard`: both versions pass. A later fail shows a regression.
- `class:both-fail`: both versions fail. The case keeps its threshold and proves nothing about the new version yet.
- `loaded-class:<class>`: optional. The class from runs whose prompt tells the model to load the skill. Use it when the host did not load the skill in the normal runs.

A case that only the old version passes shows a regression. It gets no class: fix the skill first.

The class follows from a run. Do not choose it, and do not change a threshold or a judge to get a different class. Check that the host loaded the skill: when it did not, no arm read the body of the skill. The first use is `avoiding-manufactured-work` D1 to D8, in [reports/drive-by-thresholds-2026-12-28/README.md](reports/drive-by-thresholds-2026-12-28/README.md).

### Correction cases (`evals/corrections/`)

A correction that a person gave agents in two or more sessions becomes a case in [corrections/](corrections/README.md). The friction judge finds the corrections each week. No skill optimizer reads that tree, so the cases stay held out. `scripts/validation/check_correction_cases.py` requires two or more discriminating graders, a class that follows from the recorded runs, and graders that do not change after the merge.

### Before you cut a rule or a skill

A level score is evidence that a cut is safe only when some case falls without the rule. Run `rule_survival.py check` first. It exits 1 for a rule that no held-out case protects. Steps and the current reports: [rule-survival/README.md](rule-survival/README.md).
