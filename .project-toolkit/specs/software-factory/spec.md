# ai-agents software factory | Specification

Status: Draft, 2026-12-10. Owner: Richard Murillo.
Scope: what the ai-agents factory produces, how consumers pin and register a release, the self-improvement loop that improves the factory from friction it finds itself, the model router, and the autonomy boundary. It does not design harness code. [Implementation plan](plan.md)
Repository state cited here is from commit `c185c60300` (2026-12-11) unless a line says otherwise.
Related: [SPEC-paired-ab-eval-gate](../SPEC-paired-ab-eval-gate.md), [PRD-toolkit-net-improvement-over-base-model](../PRD-toolkit-net-improvement-over-base-model.md), [SPEC-plugin-eval-migration](../SPEC-plugin-eval-migration.md), [ADR-112](../../architecture/ADR-112-risk-tiered-action-boundaries.md), [ADR-127](../../architecture/ADR-127-workflow-skills-are-script-drivers.md), [ADR-111](../../architecture/ADR-111-skill-model-pins-project-per-harness.md), [ADR-092](../../architecture/ADR-092-omit-plugin-manifest-version.md).

## Direction of record

The owner gave this direction in a voice call on 2026-12-10 and in a written steering note the same day. No verbatim transcript is in the repository. The text below paraphrases the brief, so it is not a quotation.

1. ai-agents is a software factory. It builds components (skills, agents, MCP servers, evals) that ship to other repositories so that they can run their own factories.
2. The factory must improve itself from friction it finds on its own, not from issues the owner points out.
3. The factory needs a model router trained on the owner's own run corpus, not on public benchmarks. On failure, fallback switches providers, never models. The router is a selection layer, not a failure fallback.
4. Cheaper routing that loses pass rate is a regression, not a saving.

An enterprise pilot repository factory is instance one and the reference test case. Its details stay outside this repository. This spec generalizes from that pilot and does not copy it.

## Step 0 First Principles

### Q1 Demand Reality

The owner requested it on 2026-12-10. The instance-one pilot needs a versioned toolkit release with evidence, and it assumes recorded, replayable sessions that no component provides today. The owner's fleet consumes the toolkit in every session through the plugin marketplaces.

### Q2 Status Quo

The owner finds friction by reading sessions and files issues. A person runs eval programs (paired A/B, plugin-eval, SkillOpt passes) by hand, one registration at a time. Model choice is the session default, and nothing places a task on a tier by measured outcome.

### Q3 Desperate Specificity

The most blocked party is the owner. The owner is the only observer of factory friction and the only router of models. Proof: 76.3% of top-level T3 Code runs from 2026-11-10 to 2026-12-11 on the owner's primary machine used the two top Claude tiers (section 9.1).

### Q4 Narrowest Wedge

The narrowest useful wedge is one ClickHouse table of runs joined to outcomes and cost, fed by one transcript adapter. That gives the first cost-per-accepted-outcome number by task class. Every later component consumes it.

### Q5 Observation

- The paired gate failed twice on cost with no pass-rate gain. The PRD headline is 34 of 40 against 34 of 40 at 2.02 times the median tokens. H1 is 34 of 40 against 35 of 40 at 1.49 times.
- H2 measured R = 1.1320 with 100.0% against 100.0% on 28 tasks.
- Skills started in 0 of 330 toolkit runs.
- The friction signals exist (`scripts/failure_classifier/friction.py`), but they feed only a Stop-hook nudge, not a loop.

### Q6 Future-fit

At 10 times the run volume, hand review of sessions stops working. The recorded corpus becomes more valuable. The design holds if storage is partitioned by time and payload text stays out of the hot tables.

## 1. Words used in this spec

| Word | Meaning here |
|---|---|
| Factory | The versioned set of components, policies, data and loops that produces toolkit releases. Not the "Factory Droid" harness in `REQ-A01`. |
| Component | One shippable unit: a skill, agent, rule, hook, MCP server, eval suite, or one of the factory components in sections 3 to 9. |
| Consumer factory | Another repository that registers a toolkit release and runs its own work with it. Instance one is the first. |
| Run | One top-level task execution in one harness, from request to final reply. A run has one or more attempts. |
| Accepted outcome | A run result that passes its verifier and is kept. For a PR: merged and not reverted inside the observation window. For other work: a verifier pass or a gold label. |
| Skill routing | Choosing which skill or agent handles a request (`autoplan`, RoutingEval). This spec does not change it. |
| Model routing | Choosing the model, effort and harness for a task. This is the router in section 9. |
| Fallback | Retry after a provider error (HTTP 429, quota). It switches providers. It is not model routing. |

## 2. Product surface

### 2.1 What the factory produces

| Kind | Today | Where it ships |
|---|---|---|
| Skills, agents, rules, hooks | Present. Source in `templates/` and `src/claude/`, with generated trees per harness. | Plugin marketplaces: `.claude-plugin/marketplace.json` (plugin `project-toolkit`, source `./src/claude`), `.github/plugin`, `.agents/plugins`, `.cursor-plugin`, `.grok-plugin`. |
| CLI vendoring | Present. `packages/ai-agents-cli` publishes npm `@rjmurillo/ai-agents` (0.7.0 on 2026-12-10). | npm, through `publish.yml` (see `RELEASING.md`). |
| Eval suites | Present. `evals/skills/<skill>/<case-id>/`, `evals/agents/`, `evals/routing-benchmark/`. | In repo. Outside the plugin source `src/claude`, whose top level holds agents, hooks, lib, rules and skills, so marketplace installs do not receive them. |
| Factory components | Absent: recorder, schema, observers, judges, labelers, measurement views, router policy. | New. Sections 3 to 9. |

### 2.2 Versions and pins

ADR-092 bans a `version` field in plugin manifests and marketplace entries. A consumer pins a release by the git commit SHA of the marketplace source, or by the npm package version. The factory adds one file per release: the release manifest.

The release manifest holds:

1. The commit SHA and an ISO date.
2. One row per component: name, kind, and content digest (SHA-256 of the component tree, the same method as `skill_tree_sha256` in the schema-2 receipt).
3. The harness versions the release was evaluated on (the capability-matrix pin pattern from `scripts/eval/eval_routing_benchmark.py`).
4. A pointer to the evidence for each component (section 2.3).

A consumer that pins a SHA gets exactly the digests in that manifest. A withdrawn component is listed as withdrawn in a later manifest. It does not disappear from history.

### 2.3 Evidence each release carries

Each component row links to:

- Its latest eval receipt (schema 2, from `evals/skill-rewrites/` or `evals/agent-rewrites/`) and the aggregate result it binds.
- Effectiveness numbers from real runs, with the denominator, the window and the cost unit (section 7). A component with no measured runs says "not measured". It never shows a blank or a zero.
- The judge identities used for any judged number (section 5.2).
- Known regressions and open findings above the severity floor, as counts and finding IDs. No transcript text.

### 2.4 How a consumer factory registers a release

This generalizes the reviewed catalog entry from instance one.

1. **Readiness.** The consumer runs a readiness scan of its repository at a named commit and stores the receipt. `docs/agent-readiness.md` is the starting criteria set.
2. **Entry.** The consumer submits one reviewed entry to its own versioned catalog. The entry holds: consumer repository ID, toolkit release SHA, the enabled component subset with digests, the model and harness profile, the telemetry and redaction profile, the readiness receipt and its commit, and the accountable owner.
3. **Admission.** Only a merged, enabled entry admits runs. An entry grants routing eligibility only. Credentials stay in the consumer's identity system.
4. **Upgrade.** A new release is a new entry. Before it is enabled, the consumer replays its own recorded cases against the new release (section 3.4) and compares results.
5. **Disable.** A disabled entry stops new runs. History stays readable.

### 2.5 Telemetry from consumers

Consumer data stays with the consumer. The recorder and schema (sections 3 and 4) ship as components, so a consumer can run its own loop. A consumer can return aggregate effectiveness counts per component digest. Payload text never leaves the consumer.

## 3. Recording

### 3.1 Purpose

Observers, judges, labelers, measurement and the router all read recorded runs. So recording comes first.

### 3.2 What gets recorded

| Record | Key fields |
|---|---|
| Session | session ID, harness and version, host class, start and end, operator-private flag |
| Run | run ID, session ID, parent run ID (for subagents), request pointer, task class (filled later), config snapshot ID |
| Attempt | attempt ID, run ID, ordinal, model ID, effort, harness, start and end, status |
| Event | event ID, attempt ID, sequence, type (model call, tool call, tool result, subagent spawn, subagent result, handoff, fallback, approval, error), latency, token counts, exit code, payload pointer |
| Config snapshot | toolkit commit SHA, component digests, settings hash, model selection, effort, harness version, routing decision ID |
| Outcome | run ID, verifier results, PR and merge state, revert within window, human interventions, final status |

Every record carries a correlation set: session, run, attempt, agent, skill, model, tool, MCP server and external operation IDs. The primary join to the request log (section 4.1) is `session_id` plus a time window. The documented hub columns hold `file`, `session_id` and `ts`, and no request ID that transcripts also carry. A shared request ID is a dependency (section 14).

The base is the observability skill's event schema, `src/claude/skills/observability/schema.json`. It requires `timestamp`, `event_type` and `session_id`, and its event types are `tool_call`, `decision`, `metric`, `error`, `session_start` and `session_end`. The factory schema extends it with run, attempt, outcome and config snapshot records and with the event types above. A valid observability line stays valid factory input.

### 3.3 Sources and adapters

The recorder reads what harnesses already write. It does not change harness behavior.

| Source | Existing parser to reuse |
|---|---|
| Claude Code JSONL transcripts | `scripts/eval/_claude_stream.py`, `src/claude/skills/avoiding-manufactured-work/scripts/friction_report.py` (reads `projects/<slug>/*.jsonl`) |
| Codex rollouts | `scripts/eval/_codex_rollout.py` |
| Copilot CLI transcripts | `scripts/eval/_copilot_cli_transcript.py` |
| T3 Code orchestration records (runs, attempts, subagents, handoffs) | `src/claude/skills/skill-doctor/scripts/session_corpus_sources.py` reads T3 state read-only today |
| LLM proxy request log | The reference deployment's ClickHouse `hub` database (section 4.1) |
| Cross-source session mining | `src/claude/skills/skillopt/scripts/mine_sessions.py` (`sources`, `rank`, `tasks`, `collect`, `merge`: per-skill invocation and user-correction rates from transcripts), `src/claude/skills/skill-doctor/scripts/collect_sessions.py`, REQ-049 cross-source friction mining |

### 3.4 Replay

A replay case freezes five things: the original request, the repository snapshot (commit SHA plus dirty-file patch), the config snapshot, tool fixtures for side-effecting tools, and the expected outcome with its verifier.

A replay runs baseline and candidate in isolated worktrees. It changes one factor at a time: model, effort, harness, one component digest, or the routing policy. Replay has no forge write, deploy or outbound credentials. Replay re-executes from the frozen start. It is not a byte-for-byte replay, because model output varies. So a replay comparison needs repeats and reports variance.

Reuse the fail-closed patterns of `eval_routing_benchmark.py`. A missing credential stops the run before any process starts. A harness version that differs from the pin stops the run. Every result row stamps its versions. A record whose inputs are missing or expired is marked unreplayable.

### 3.5 Privacy at the capture boundary

- Redact secrets at capture, before storage. Reuse the redaction step that the `spec` skill uses (`redact_secrets.py`).
- Payload text (prompts, responses, tool output) goes to operator-private storage only. Hot tables hold counts, IDs, digests and pointers.
- The public repository receives counts, digests and synthetic or redacted cases only. This follows the precedent of `scripts/metrics/friction_calibration.py`, which writes counts and IDs to `sessions.jsonl` and keeps samples in a separate sensitive directory.
- A finding, verdict or proposal that lands in a PR body cites IDs and counts. It never quotes session text.

## 4. Storage and query

### 4.1 What exists

The reference deployment has a ClickHouse database `hub`. The CLIProxyAPI proxy writes one row per model request.

- **Tables:** `requests` (with the full `raw` log) and `requests_meta` (without `raw`).
- **Views:** `usage_daily`, `usage_by_account` and `errors`.
- **Columns include:** `ts`, `session_id`, `provider`, `account`, `attempts`, `requested_model`, `model`, `effort`, `input_tokens`, `output_tokens`, `cache_read_tokens`, `cache_write_tokens`, `reasoning_tokens`, `first_byte_ms`, `is_error` and `status`.
- **Backfill:** a history importer copies older calls from local session files of six tools into the same table, tagged `Version: history-import/1`.
- **Access:** agents read through a read-only `reader` user.

This source is the operator's hub-logs skill documentation, not a live schema query, because the hub was unreachable from this session.

The `hub` data is request-level only. It has no run, attempt, outcome, task class, finding, verdict or label. Every factory table below is new.

### 4.2 New database `factory`

Put factory tables in a separate database so the proxy's write path stays untouched. Use one ingest identity, separate from `reader`. Creating that identity and the database needs the owner (section 10).

| Table | Grain | Notes |
|---|---|---|
| `sessions`, `runs`, `attempts` | One row per entity | Keyed by stable IDs. `ReplacingMergeTree` with a version column, so re-ingest is idempotent. |
| `events` | One row per event | Partitioned by month. Payload pointer only. |
| `config_snapshots` | One row per distinct snapshot | Keyed by snapshot digest. |
| `outcomes` | One row per run | Joined from verifier receipts, forge state and revert detection. |
| `findings` | One row per observer finding | Section 5.1. |
| `verdicts` | One row per judge verdict | Section 5.2. |
| `labels` | One row per label | Section 6. |
| `dataset_members` | Case membership per dataset version | Holds split assignment (train, held-out) and is append-only. |
| `proposals`, `experiments` | One row per proposed change and per gated comparison | Section 8. |
| `routing_decisions` | One row per router decision | Section 9.5. |
| `releases` | One row per release manifest | Section 2.2. |

Join `factory.attempts` to `hub.requests_meta` on `session_id` plus a time window. If a later harness release writes a request ID that the proxy also logs, use it as the primary key. Count total prompt size as `input_tokens + cache_read_tokens + cache_write_tokens`. That matches the hub-logs rule.

### 4.3 Query surfaces for improvement work

Improvement agents query named views, not raw tables:

- `v_cost_per_accepted` by task class, model, effort and week.
- `v_friction_by_component`.
- `v_open_findings`.
- `v_judge_agreement`.
- `v_route_outcomes`.
- `v_component_effectiveness`.

Every agent query has a `LIMIT` or an aggregate. Agents read payload text only by one named ID, through the operator-private path.

### 4.4 Splunk

The brief names Splunk as a store in the owner's environment. `git grep -il splunk` at `c185c60300` finds no Splunk integration. The hits are unrelated text and vendored JavaScript. The event schema is store-neutral JSON lines, so a Splunk HTTP Event Collector adapter is possible for a consumer that uses Splunk. This spec does not build one.

## 5. Observers and judges

### 5.1 Observers

Observers watch runs and write findings without a human asking. Scripts come before models.

**Deterministic detectors first.** They reuse the existing signals:

- The `FRICTION_WEIGHTS` in `scripts/failure_classifier/friction.py`: `tool_error`, `permission_denial`, `failed_retry`, `edit_churn`, `stop_feedback`, `error_streak`.
- The workaround candidates from `friction_report.py`.

They add three detectors:

- **Stall:** no progress event for a set time while the run is active.
- **Retry loop:** the same failing command three or more times.
- **Refusal:** an authoritative refusal followed by a repeat call.

**Model observers second.** They cover defect classes that scripts cannot see: redundant tests, scope creep past the request, unverified completion claims, and a skill that should have started but did not.

**Finding record.** Each finding holds:

- Finding ID, run and attempt.
- The event ID range that is the evidence (pointers, not text).
- Class from a versioned taxonomy, and severity.
- The suspected component and its digest.
- Detector ID and version, and confidence.
- A dedupe key.

**Recurring clusters.** Findings cluster by class and component. A cluster becomes eligible for a proposal at 8 or more independent runs across 3 or more sessions. That is a provisional default, and the owner sets it. The 8 matches the evidence floor in `evals/routing-benchmark/PREDICTIONS.md` and the gated-case floor in the ADR-127 gate.

**Observer precision.** Each detector has a human-labeled check sample. REQ-048 is the precedent: 228 labeled rows, out-of-fold 12 of 16 correct. A detector below its precision floor stays in shadow. It logs findings, but its findings cannot start a proposal.

### 5.2 LLM judges

A judge grades a run output against one named criterion.

- **Judge identity.** The identity is the digest of: the rubric file, the concrete model ID (resolved, never an alias), the prompt template, the effort, and the reducer (for example, median of 3).
- **Identity change.** Any change to these inputs makes a new judge identity. A new identity needs fresh calibration.
- **Verdict record.** Each verdict holds: verdict ID, subject (run, attempt or artifact), criterion ID and version, judge identity, label or score, rationale pointer, cost and time.
- **Today.** About 504 LLM grader files exist in `evals/skills/*/graders/judge.md` (2026-12-10). The plugin-eval receipt records `judge_model` per pass, and `scripts/eval/eval-rule-activation.py` records `judge_model` per payload. No per-verdict judge version field exists in the host schema. This spec adds it.
- **Calibration.** Each criterion has a human-labeled calibration set. Record agreement with its denominator. A judge below the agreement floor is diagnostic only.
- **Independence.** The change a judge grades cannot edit that judge. The ADR-127 gate already blocks edits to `JUDGE_PATHS` in the same branch. Where the inventory allows, the judge model comes from a different family than the proposer model.
- **Cost.** Judges cost money. Each judge has a sampling policy and a daily budget line in the spend ledger (`evals/skills/ledger.jsonl` pattern).

Judge verdicts are diagnostic input. Only a deterministic verifier, a calibrated judge above its agreement floor, or an authorized person clears a gate.

## 6. Labelers

Labelers turn findings, verdicts and verifier results into eval-ready data.

1. **Label record.** A label holds: subject, task class, outcome (pass, fail or partial), defect class, source (human, verifier or judge), labeler ID and version.
2. **Label grades.** Human and verifier labels are gold. Judge labels are silver. A gate reads gold labels only. Silver labels can seed candidate datasets for human review.
3. **Task classifier.** It assigns each run a task class. The router and the measurement views need it. Taxonomy v1: bug fix, feature, refactor, tests, docs, review, CI triage, PR follow-up, research, operations. Deterministic signals go first: the skill invoked, files touched, the PR label. A judge goes second. A human-labeled sample checks it.
4. **Dataset build.** Cases use the existing layout `evals/skills/<skill>/<case-id>/{prompt.md, graders/*.md}` and `split.json`. Cases built from private sessions stay in operator-private storage. Only redacted or synthetic cases enter the public repository.
5. **Split discipline.** Partition by task before selecting failing cases and held-out cases. Use a seeded split, as `friction_calibration.py split` does. The proposer never reads the held-out partition.

## 7. Effectiveness measurement

### 7.1 Units

The primary number is **cost per accepted outcome, by task class**. Every cost number shows three units:

- **Tokens:** total prompt plus output tokens.
- **API-equivalent dollars:** from a versioned price table.
- **Pool burn:** the share of a subscription quota window that the work used.

Every cost number shows the pass rate, its denominator, and the number of runs. A token ratio never appears without the pass-rate delta and its sample size.

### 7.2 Decision rule

Reuse the thresholds in `SPEC-paired-ab-eval-gate.md`. They are provisional defaults, and the owner sets them.

- R is median tokens per task, candidate over baseline.
- Comparable cost is R at or below 1.25.
- Materially lower cost is R at or below 0.80.
- A pass needs a higher pass rate at comparable cost, or an equal pass rate at materially lower cost.
- Parity at about 2 times the cost is a fail.

This rule governs component changes: skills, agents, rules and hooks. Those changes usually add cost. A router policy version is cheaper by design, so section 9.5 sets its rule. The owner can merge the two rules under D1.

A difference must clear the noise floor before anyone reads it. Use the A/A control and `noise_floor` in `src/claude/skills/skillopt/scripts/_skillopt_trust.py`.

### 7.3 Per component and per model

**Per component.** Effectiveness is the paired difference with the component on and off, on replayed cases. On live data the number is observational and is labeled so.

**Per model and effort.** The number is cost per accepted outcome by task class, with an interval.

### 7.4 Cautionary case of record

H2 (`evals/reports/swe-bench-paired-ab-h2-2026-12-09/report.md`): the registered Claude cohort measured R = 1.1320 at 100.0% against 100.0% pass on 28 tasks. The repository verdict is "Registered D8 grid: Inconclusive. D11 cost-parity reading: Not read." That verdict comes from a mid-run model deviation. The owner reads the result as bad return on investment: more tokens, no pass-rate gain. The factory reports a result like this as "no gain at higher cost". It never reports one as a saving.

## 8. Improvement path

This is the friction-reduction cycle, mechanized. The brief says cycle 1 ran by hand after a 2026-12-04 directive. A search of `.project-toolkit`, `docs` and `.agents` for that directive, and of git log since 2026-12-03 for `friction`, found no record. So this spec takes the brief as the only source.

### 8.1 Flow

1. **Cluster.** A recurring cluster from section 5.1 becomes a proposal. The proposal names the target file, the predicted fix, the predicted regression, and the evidence IDs.
2. **Freeze.** The loop freezes an eval before it writes any fix. The eval has two parts: cases that reproduce the finding (they fail on baseline) and a held-out set. The eval is pinned read-only (`_skillopt_evidence_cli.py pin`, then `pin-check`).
3. **Candidate.** The proposer writes the candidate change in a worktree. It fills one evidence entry per patch (`_skillopt_evidence_cli.py manifesto-check`).
4. **Paired run.** Run baseline and candidate on the frozen eval, with repeats (`evals/skills/run.py`, `skillopt pair-gate`).
5. **Gate.** Accept only if the candidate fixes the predicted cases, adds at least one held-out pass, has zero held-out regressions, passes all policy checks, and meets the rule in 7.2.
6. **PR.** A PR carries before and after numbers, the schema-2 receipt, and the finding IDs. The ADR-127 gate in `pre_pr.py` and `Validate PR` checks the receipt.
7. **Review and merge.** Section 10 sets who can merge.
8. **Live check.** After merge, the loop measures the same cluster on live runs for a set window. If the cluster does not drop beyond the noise floor, the loop proposes a revert.

The loop logs a rejected proposal with its scores. A rejected edit is a valid result. It goes into the known-bad buffer (`skillopt buffer-add`).

### 8.2 What the loop may edit

**Editable:** skill files (`SKILL.md`, `references/`), agent prompt templates (`templates/agents/`), rule text (`templates/rules/`), and the router policy file (section 9).

**Protected:**

- Evals, graders, judges, held-out sets, verifiers and gate scripts.
- Budgets and the spend ledger.
- Permission policy and `settings.json`.
- CI workflows and ADRs.
- The fallback configuration.

The gate checks resolved paths, not names.

### 8.3 Cadence and budget

One batch per week. A fixed spend ceiling per batch goes into the ledger before the batch starts. If the ceiling is reached, the batch stops and reports.

## 9. Model router

### 9.1 Problem, measured

Source: T3 Code's local run records on the owner's primary machine. The window is 2026-11-10 to 2026-12-11. This counts top-level runs only. The machine also recorded 10,396 subagent runs in the same window. Those are not counted.

| Model | Runs | Share |
|---|---|---|
| claude-opus-5-5 (two Claude instances) | 6,840 | 60.1% |
| claude-fable-5-2 (two Claude instances) | 1,835 | 16.1% |
| claude-sonnet-5-5 | 962 | 8.5% |
| All other models (Codex, Devin, Gemini, Grok, Droid, Muse) | 1,738 | 15.3% |
| Total | 11,375 | 100% |

Opus and Fable together are 76.3% of runs. Opus ran at medium effort in 3,264 runs and at high effort in 2,056. The token-weighted mix across all machines is unknown. The hub was unreachable from this session. The first plan milestone measures it from `hub.usage_daily`. These counts neither confirm nor contradict a token-weighted claim.

### 9.2 Conflict with current repository policy

`templates/agents/orchestrator.shared.md` sets tiers: Bounded, Specified, Judgment, Escalate. It says: "No model/task table is authoritative." It also says: "tiers and labels advisory." `AGENTS.md` says "no model/task table, labels advisory". A router that maps task class to a starting model is a model/task table.

The same file also says: "Derive the route from discovered context (stack, tests, verifier, harness controls, local evals)." This spec reads the router as a measured, versioned, revertible output of local evals. It is not a static table. That reading still needs an ADR or an amendment that the owner approves before the router acts on live runs. Until then, the router runs in shadow only (section 9.7).

**Prior art.** `scripts/eval/eval_model_routing.py` writes `evals/model-routing/REPORT.md` and `routing.json`. That report picks, per agent and skill, the "lightest sufficient" model: the cheapest model whose mean recall trails the best model by at most 0.10 on fixture corpora. Policy v1 (section 9.5) keeps that shape. It changes the evidence from fixture recall to cost per accepted outcome on recorded and replayed runs, and the scope from agent to task class.

### 9.3 Training data

- **Inputs:** `factory.runs`, `attempts`, `outcomes`, `labels` and the task class, joined to `hub.requests_meta` for tokens and cost.
- **Harvest:** run data from the owner's machines, through the recorder adapters (section 3.3) and the history-import pattern.
- **Excluded:** public benchmarks. SWE-bench, Terminal-Bench and similar suites are not training data. They can serve as an external sanity check only.
- **Minimum data:** a task class needs at least 30 labeled runs per candidate arm before the router can move that class off the incumbent. That is a provisional default, and the owner sets it.

### 9.4 Inventory model

The router reads an inventory file. It never hardcodes models. Instance values live in operator-local configuration, not in this repository.

| Entity | Fields |
|---|---|
| Provider | ID, models offered, error semantics for fallback |
| Subscription pool | ID, provider, quota window, reset time, current burn, reserved-for (for example "small jobs only") |
| Model | concrete ID, provider, tier (bounded, specified, judgment, escalation), effort options, context limit, price row |
| Harness | ID, version, models it can run, effort control, handoff support |
| Handoff edge | source harness, target harness, supported strategies |

The inventory refreshes from the harness provider settings, the proxy's account and usage data, and the price table.

### 9.5 Decisions the router makes

| Point | Decision | Evidence it reads |
|---|---|---|
| Start | Model, effort, harness and pool for a new task | Task class, policy table, pool burn and reset times, reserved pools |
| Escalate | Raise effort in the tier, then move one tier up | The orchestrator triggers (`acceptance_failed`, `repair_repeated`, `cross_file_contract_missed`, `diff_scope_exceeded`), an observer stall finding, a judge verdict below threshold |
| Effort | Change effort without changing the model | Same as escalate, plus phase boundaries |
| Family | Choose model family per task class | Measured cost per accepted outcome by class |

Each decision writes a `routing_decisions` row:

- Decision ID, run and attempt.
- Decision point, chosen arm, and the candidates with their scores.
- Policy version and inventory snapshot.
- The trigger evidence IDs.
- Whether the decision was applied or shadow.

**Policy v1** is a table per task class. Each row holds a candidate arm (model, effort) with its measured success rate and cost per accepted outcome. The router picks the cheapest arm that is non-inferior on success to the incumbent. Non-inferior means the lower bound of the interval is no worse than the incumbent minus a tolerance. The tolerance is 0 by default, and the owner sets it.

**Rule for a policy version.** A new policy version ships for a class only when two things hold on replay and in shadow. First, its pass rate is non-inferior to the incumbent: the lower bound is no worse than the incumbent minus the tolerance. Second, its cost per accepted outcome is lower than the incumbent's beyond the noise floor. Section 7.2 does not apply to router policy versions.

**Exploration.** A budgeted share of eligible tasks goes to a challenger arm. That applies only to reversible task classes. A learned classifier replaces the table only when the table stops improving the number. No abstraction comes before a present use case.

### 9.6 Fallback is a separate layer

**The standing rule.** On failure, fallback switches providers, never models. The source is the owner's 2026-12-10 steering note. A repository search found no durable copy of it. The search ran over `.claude/rules`, `src/claude/rules`, `AGENTS.md`, ADR-111 and `SPEC-harness-agnostic-llm-fallback.md`, and repo-wide for "never models" and "switches providers".

**The reference deployment.** A local proxy retries a 429 or quota error on the next provider in an ordered chain. It is configured outside this repository.

**What the router must not do:**

- Write the fallback configuration.
- Run on a 429 or quota error.
- Treat a fallback event as a routing decision.

The recorder writes fallback as its own event type. Measurement attributes a fallback attempt to "fallback", not to the router's arm.

### 9.7 Handoff contract

A mid-flight model change must carry enough state for the receiving model to continue without a re-read of the whole thread. T3 Code already has the substrate. Three handoff strategies appear in the owner's T3 records (full thread summary, delta since the target last saw the thread, manual context) and context transfers typed as provider handoff, subagent spawn, subagent result and fork. Its summary is free text. The contract adds a structured envelope:

| Field | Content |
|---|---|
| Identity | Task ID, run ID, routing decision ID, source and target (model, effort, harness, pool) |
| Goal | Pointer to the request. The user's constraints, verbatim. The acceptance criteria. |
| Position | Current plan, completed steps, next step |
| Workspace | Worktree path, branch, HEAD SHA, dirty-file list, untracked files |
| Evidence so far | Commands run, with exit codes for the last N and every failing one. Files read and edited. Open findings. |
| Decisions | Decisions taken and the ones still owed to the user, with their source |
| Budget | Spend so far and the remaining reservation |
| Reason | Trigger and evidence IDs |

**Acceptance check.** The receiving model restates the goal and the next step. If the restatement does not match the envelope, the handoff blocks and the run stays on the source model.

**Implementation surface.** The surface is T3 Code. A selection hook sets the model selection for a new run. An escalation action creates a provider handoff that carries the envelope. T3 Code is outside this repository. This repository ships the policy file, the decision script, the envelope schema and the router evals.

**Rollout order.** Shadow (decide and log only), then canary (one reversible task class), then live per class.

### 9.8 How the loop grades the router

The router is a component like any other.

- **Primary number:** cost per accepted outcome by task class, before and after each policy version, in all three cost units.
- **Regression rule:** a policy version that lowers pass rate beyond the tolerance is a regression, even if cost falls. The loop reverts it.
- **Inconclusive results:** the incumbent stays.
- **Shadow accuracy:** each shadow decision records its predicted outcome and cost. The loop compares them with what the incumbent actually produced.

## 10. Autonomy boundaries

Action tiers come from ADR-112. An action whose tier is unclear takes the higher tier.

| The loop may do this on its own | Tier | Condition |
|---|---|---|
| Query the factory views. Run observers, judges and labelers. Write findings, verdicts and silver labels. | Read-only, plus writes to `factory` tables through the ingest identity | Inside the daily budget |
| Create a worktree. Write a candidate. Run frozen evals. Commit locally. | Reversible local | Worktree outside the clone, not on `main`, inside the batch budget |
| Push a branch. Open a PR that carries a receipt and before and after numbers. | Shared repository | Needs a standing authorization from the owner (decision D4), through the `github` skill scripts only |
| Change the router policy in shadow mode | Reversible local | No live effect |

| Still needs the owner | Why |
|---|---|
| Merge any loop PR | No written low-risk auto-merge criteria exist. A later criteria set needs its own decision. |
| Spend above a budget line, or a new budget | Spend |
| Create the `factory` database or the ingest identity | Agents are read-only on ClickHouse today |
| Put the router live on any class (canary or live) | Changes production placement. Also needs the ADR from section 9.2. |
| Any outbound step: a release tag, npm publish, a consumer-facing manifest, a post outside the repository | Outbound |
| Any edit to a protected path (section 8.2), the fallback configuration, or an ADR | Gate integrity |
| Force-push, hook bypass, recursive delete, admin merge | Consequential tier: human only |

**Kill criteria for the loop itself:**

1. A change whose eval does not improve the measured number beyond the noise floor does not ship.
2. A merged change whose live check fails gets a revert proposal.
3. The loop stops and reports when any one of these happens:
   - Four consecutive batches produce no accepted change that holds in the live check.
   - Spend reaches the batch ceiling.
   - Any write touches a protected path.
   - Judge agreement on any gating criterion falls below its floor.
4. Only the owner restarts a stopped loop.

## 11. Operator views

These views come from Warp's 2026-08-27 article and Zach Lloyd's AI Engineer talk (uploaded 2026-11-09). Both are vendor material. The talk views come from automatic captions only, because nobody watched the video. The brief names a 2026-09-21 How I AI episode. Its note was not at the named vault path. These views use the two Warp sources instead.

| View | What the operator sees | Source tables |
|---|---|---|
| Run explorer | Every run across harnesses, with drill-down to attempts, events and (private) conversation | `runs`, `attempts`, `events` |
| Factory metrics | Cost per accepted outcome split by inference, compute and judge cost. Throughput. Automation share (human touchpoints per accepted outcome). Trend lines. | `outcomes`, `hub.requests_meta`, `v_cost_per_accepted` |
| Scores | Each judge criterion over time (for example, redundant tests), with drill-down to failing runs | `verdicts`, `v_judge_agreement` |
| Improvement queue | Each recurring cluster with "seen N times", its proposal, eval status, and before and after numbers | `findings`, `proposals`, `experiments` |
| Cost against quality | Per task class, each model and effort arm on a cost-quality plot from replay, with sample sizes | `experiments`, `v_route_outcomes` |
| Router | Model mix by task class, by run and by token. Escalations. Pool burn against reset time. Shadow decision accuracy. | `routing_decisions`, `hub.usage_by_account` |
| Judge health | Agreement with human labels per judge identity, and drift after a model change | `verdicts`, `labels` |

Any SQL dashboard tool over ClickHouse can build these. This spec does not choose one.

## 12. Acceptance tests

| ID | Exercise | Pass condition |
|---|---|---|
| AC01 | Ingest one day of Claude Code, Codex and T3 records twice | One row per entity after the second ingest. Every attempt joins to proxy rows or is flagged unjoined, with a count. |
| AC02 | Ingest a transcript that holds a synthetic secret fixture | The fixture is absent from every table, view and replay case. |
| AC03 | Replay one recorded run with a different model | Baseline and candidate use the same frozen snapshot and verifier. The report shows paired pass rate, tokens and variance. A run without a credential stops before any process starts. |
| AC04 | Feed a run with a retry loop, a stall and a refusal repeat | Each produces one finding with event pointers and detector version. No duplicate after re-run. |
| AC05 | Change a judge's model ID | Verdicts after the change carry a new judge identity. Gating on that criterion blocks until calibration is recorded. |
| AC06 | Build a dataset from findings | The held-out partition is not readable by the proposer's identity. Private cases never enter the public repository. |
| AC07 | Propose an edit that fixes the cluster but breaks a held-out case | The gate rejects it with scores. The known-bad buffer records it. |
| AC08 | Propose an edit to a judge or eval file | The path check rejects it before any run. |
| AC09 | Report a candidate with R = 1.13 and an equal pass rate | The report reads "no gain at higher cost". The gate fails it. |
| AC10 | Run the router in shadow for one week | Every new run has a decision row. The router view shows predicted against actual outcome and cost per class. |
| AC11 | Send a 429 to a routed run | Fallback switches provider. No routing decision is written. Measurement attributes the attempt to fallback. |
| AC12 | Hand a task from a judgment-tier model to a specified-tier model mid-run | The envelope carries every field in 9.7. A failed restatement blocks the handoff and the run continues on the source model. |
| AC13 | Put a policy version live on one class that loses pass rate | The live check flags a regression and the loop proposes a revert, even though cost fell. |
| AC14 | Publish a release manifest | Every component row has a digest and evidence pointers. Unmeasured components read "not measured". |
| AC15 | Instance one registers a release, then upgrades | The upgrade replays the consumer's cases before the entry is enabled. A disabled entry stops new runs. |

## 13. Where the brief and the repository differ

| Brief says | Repository or measurement says | This spec |
|---|---|---|
| The H2 result is a 1.13x token ratio with no pass-rate gain, judged bad return on investment | The registered Claude cohort is R = 1.1320, 100.0% against 100.0%, on 28 tasks. The repository verdict is "Inconclusive" and "Not read" because of a model deviation. | Both are quoted. The owner's reading governs the cautionary case. |
| Token usage is nearly all Opus and Fable | 76.3% of top-level T3 runs on one machine (section 9.1). The token-weighted mix is not measured. | The plan measures it in M0. |
| Reuse the T3 thread watch and its friction reports | No scheduled task covers friction. T3 has a feedback table with the right shape and 0 rows. 220 thread messages mention "friction". | Section 5.1 builds observers on repository detectors. Wiring to the T3 feedback table is optional. |
| Dec 4 friction-reduction directive, cycle 1 by hand | No record was found in the paths searched (section 8). | The brief is the only source. |
| Splunk is a named store | No Splunk integration is in the repository. | Adapter possible, not built (4.4). |
| The routing benchmark the pilot thread found | It exists. It compares skill and agent orchestration strategies, and model mixes inside them, on 6 scenarios. It is not a task-start model router. | Reused for replay patterns and arms, not as the router. |
| Router decides starting model per task type | The orchestrator policy says no model/task table is authoritative | Shadow only until an ADR decision (9.2). |
| The How I AI note at the named vault path | Not found at that path | Views come from the Warp talk and article (11). |
| The loop may make reversible, eval-gated changes inside the toolkit on its own | ADR-092 omits manifest versions, so a merge to `main` reaches every consumer that does not pin a SHA. A merge is therefore outbound. ADR-112 puts push and PR in the shared-repository tier, which needs a user task request. | The loop works on its own up to a local commit with a receipt. Push and PR need standing authorization D4. Merge stays with the owner until written auto-merge criteria exist (D6). A revert is possible, but unpinned consumers receive the change first. |
| The instance-one pilot is the first workload the loop observes | The pilot has no recorded runs yet. Its own first milestone still has to select a service. | The loop observes the owner's fleet first. Plan step M4.5 adds the pilot when it records runs. |
| No model routing exists | `eval_model_routing.py` and `evals/model-routing/REPORT.md` already pick the lightest sufficient model per agent and skill on fixtures | Policy v1 builds on that rule (9.2). |

## 14. Infrastructure this design depends on that does not exist yet

1. The ClickHouse `factory` database and an ingest identity. Agents hold read-only access today.
2. Recorder adapters that write the section 3.2 records. Parsers exist. A writer does not.
3. A config snapshot per run. No live-session record in this repository carries the toolkit SHA or component digests. Searched: `git grep -l skill_tree_sha256 -- scripts src/claude` finds only eval receipt and rewrite-gate code.
4. Outcome joins: verifier receipts, merge state and revert detection per run.
5. A replay runner for recorded sessions. Today's replays cover PR diffs and corpora, not sessions.
6. A task classifier and taxonomy.
7. Per-verdict judge identity in the grader schema, and a calibration store.
8. A private dataset store for cases built from sessions.
9. The router inventory file, the decision script and the envelope schema.
10. T3 Code hooks for run-start selection and structured handoff. These are outside this repository.
11. A release manifest generator.
12. Dashboards over the `factory` views.
13. A durable copy of the fallback rule. Today it exists only in the owner's steering note.
14. Hub reachability from agent sessions when the operator's secret store is locked. This session could not reach the hub for that reason.
15. A request ID that both harness transcripts and the proxy log carry. Without it, joins use `session_id` plus a time window.
16. Recorded runs from the instance-one pilot. It has none yet.

## 15. Decisions the owner holds

| ID | Decision | Default in this spec |
|---|---|---|
| D1 | Thresholds: R limits, noise floor, cluster size, minimum runs per arm, non-inferiority tolerance | The values marked provisional above |
| D2 | Create the `factory` database and the ingest identity | Needed for M1 |
| D3 | ADR or amendment that lets a measured router policy set starting models | Router stays shadow until approved |
| D4 | Standing authorization for the loop to push branches and open PRs | Not granted. The loop stops at a local commit until approved. |
| D5 | Budget lines: daily judge spend, weekly batch ceiling, router exploration share | None. Each milestone asks for its line. |
| D6 | Written criteria for any auto-merge | None. Every merge stays human. |
| D7 | Where operator-private payloads and private datasets live, and their retention | Operator-private storage on the owner's private network |
