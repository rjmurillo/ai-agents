# ai-agents software factory | Implementation plan

Status: Proposed, 2026-12-19. Owner: Richard Murillo. [Specification and acceptance tests](spec.md)
Scope: build the recording, storage, observer, judge, labeler, measurement, improvement and router components, in dependency order. Then attach release evidence and consumer registration. Instance one (the private enterprise pilot) is the first consumer workload the loop observes. Validate on internal records and add the pilot in M4 step 5 once its private recordings exist. Pilot data stays outside this repository.

Recording and the ClickHouse schema come first. Observers, judges, labelers, measurement and the router all read recorded runs. The harvest and the schema land before any router training.

## Delivery sequence

| Milestone | Depends on | Exit evidence | Acceptance |
|---|---|---|---|
| M0. Decide and measure today | Owner decisions D1, D2, D5, D7 | Dated thresholds, private retention rules and budget lines. A token-weighted model mix from the hub. | none (baseline) |
| M1. Event schema and `factory` database | M0 (D2) | Schema committed. Database and ingest identity live. Idempotent ingest of a fixture day. | AC01 |
| M2. Harvest and recorder adapters | M1 | One week of real runs from Claude Code, Codex, Copilot CLI and T3 in `factory`, joined to proxy rows, with redaction proven | AC01, AC02 |
| M3. Outcomes, task classes, measurement v1 | M2 | Cost per accepted outcome by task class and model, from real runs, with denominators | AC09 |
| M4. Observers and the first views | M2 for collection, M3 for class metrics. | Deterministic findings on live runs. Run explorer and improvement queue views. | AC04 |
| M5. Judges, labelers, datasets | M3, M4 | Calibrated judge identities. Gold and silver labels. One private dataset with a hidden held-out split. | AC05, AC06 |
| M6. Session replay | M2 for runner, M5 for paired proof. | Paired replay report for one recorded case under two models | AC03 |
| M7. Connect replay to the improvement loop | M4, M5, M6. Verify D4 coverage before push. | One finding taken through eval, candidate, gate and receipt with before and after numbers. PR when authorized. One rejected proposal logged. | AC07, AC08, AC09 |
| M8. Model router | M3 (training data), M5 (judge triggers), M6 (arm comparison). Live steps need D3. | Shadow week, then one canary class, graded by the loop | AC10, AC11, AC12, AC13 |
| M9. Release evidence and consumer registration | M3 for manifest, M6 for upgrade replay, M7 and M8 metrics when available. | A release manifest with digests and evidence. Instance one registers and upgrades. | AC14, AC15 |

M4 and M6 can run in parallel after M2. Router inventory and envelope work (M8 steps 1 and 2) can start after M1, because neither one trains on data. M9 can start after M3 and fill in numbers as later milestones produce them.

Size labels describe integration complexity. S is bounded to one interface. M crosses one component boundary. L needs end-to-end proof across systems. These are not calendar estimates.

## M0. Decide and measure today

1. **Owner (S).** Record decisions D1 (thresholds), D2 (`factory` database and ingest identity), D5 (budget lines) and D7 (private storage and retention) from spec section 15. **Done when** each value has a dated record.
2. **Agent with hub access (S).** Measure the token-weighted model mix for the last 30 days from `hub.usage_daily`, split by provider and model. Use total prompt plus output tokens. Repeat the run-count mix from T3 records on every machine that runs T3. **Done when** the report extends the section 9.1 query with dated per-model counts, source coverage and machine count. Use the read-only gateway.
3. **Agent (S).** Write the task taxonomy v1 file and the price table file, both versioned. **Done when** both files exist and every model in the M0 mix has a price row.

## M1. Event schema and `factory` database

1. **Agent (M).** Write the event schema for the records in spec section 3.2 as JSON Schema under `.agents/schemas/`. Extend `src/claude/skills/observability/schema.json`; do not replace it. Include the correlation set and the config snapshot. **Done when** a schema test accepts one fixture per record type and rejects one malformed fixture per type.
2. **Owner (S).** Create the `factory` database and the ingest identity on the ClickHouse host. Agents keep read-only `reader` access to `hub`. **Done when** the ingest identity can insert into `factory` and cannot write to `hub`.
3. **Agent (M).** Write the DDL for the tables in spec section 4.2. Use `ReplacingMergeTree` with version columns and monthly partitions on `events`. Build latest-version reads first. Expose each section 4.3 view as its data becomes available. **Done when** the DDL applies cleanly and a double ingest of a fixture day returns one logical row per entity before background merges.

Reuse: the hub-logs query conventions (always `LIMIT` or an aggregate, never select payload text) apply to every `factory` view.

## M2. Harvest and recorder adapters

1. **Agent (M).** Write one adapter per source. Wrap the existing parsers: `scripts/eval/_claude_stream.py`, `scripts/eval/_codex_rollout.py`, `scripts/eval/_copilot_cli_transcript.py`, and the read-only T3 reader in `src/claude/skills/skill-doctor/scripts/session_corpus_sources.py`. Each adapter emits schema records and never changes the source. **Done when** each adapter passes on a fixture from its harness.
2. **Agent (M).** Add redaction at the capture boundary (the `spec` skill's `redact_secrets.py`). Route payload text to operator-private storage. Put pointers in `events`. **Done when** AC02 passes: a synthetic secret fixture is absent from every table, view and replay case.
3. **Agent (M).** Add the config snapshot. Record the installed toolkit SHA and component digests at run time, plus the served model and effort. Require contemporaneous evidence for backfills. Exclude unknown snapshots from version comparisons, training and replay. **Done when** every ingested run has a snapshot ID, or is flagged "no snapshot" with a count.
4. **Agent (M).** Backfill history. Start from `skillopt/scripts/mine_sessions.py` and `skill-doctor/scripts/collect_sessions.py` for source discovery. Deduplicate by source and event ID. Keep distinct calls in a session and reconcile overlapping T3 and harness records. **Done when** a census reports runs per source and month, and a second backfill adds zero rows.
5. **Agent (S).** Join attempts to `hub.requests_meta` on `session_id` plus a time window. **Done when** AC01 passes and unmatched and ambiguous shares are reported per source. A fixture with overlapping attempts must never double-charge a request.
6. **Instance one (M).** Point the recorder at the pilot's own private store, under the pilot's redaction profile. **Done when** the pilot's runs land in its store and none land in the owner's `factory` database.

## M3. Outcomes, task classes, measurement v1

1. **Agent (M).** Join outcomes per run: verifier receipts where they exist, PR and merge state through the `github` skill scripts, and revert detection inside the observation window. **Done when** each run has an outcome or an explicit "unknown" with a reason.
2. **Agent (M).** Build the task classifier, with deterministic signals first (skill invoked, files touched, PR labels). Label a sample of 100 runs by hand to measure its accuracy. **Done when** the accuracy and its denominator are recorded and the classifier fills `runs.task_class`.
3. **Agent (M).** Fill `v_cost_per_accepted` and `v_component_effectiveness`. Show all three cost units, the pass rate, and n. **Done when** the view reproduces one known case by hand. Verify both H2 fixtures from section 7.4 (AC09). The 28-task subset shows no gain at higher cost. The completed comparison meets cost parity and fails the improvement gate.

This milestone produces the baseline that M7 and M8 compare against.

## M4. Observers and the first views

1. **Agent (M).** Extend the scheduled friction judge and ingest existing T3 friction reports by key. Map the deterministic signals from `scripts/failure_classifier/classifier.py`, `friction.py` and `friction_report.py` into observer jobs that write `findings`. Add the stall, retry-loop and refusal-repeat detectors. **Done when** AC04 passes.
2. **Agent (M).** Measure each detector's precision on a human-labeled sample. Start from the REQ-048 labels in `.project-toolkit/analysis/req-048-friction-v2-labels.csv`. **Done when** each detector has a recorded precision, and detectors below the floor run in shadow.
3. **Agent (M).** Build the run explorer and improvement queue views over `factory`. **Done when** the owner can open one finding and reach its run and events. The private payload path must stay behind the operator-private access.
4. **Agent (S).** Attach observers to the existing judge schedule. Keep private findings out of public filing. Their spend counts against the D5 budget line. **Done when** observers run unattended for one week and write findings without a human request.
5. **Instance one (M).** After the pilot records runs, run the same observers and views against the pilot's own store, inside the pilot's environment. **Done when** the pilot's findings appear in its own improvement queue and none reach the owner's `factory` database.

## M5. Judges, labelers, datasets

1. **Agent (M).** Add judge identity (digest of rubric, model ID, template, effort and reducer) and the verdict record to the grader path used by `evals/skills/run.py`. **Done when** AC05 passes: a model ID change produces a new identity, and gating blocks until calibration exists.
2. **Owner and agent (M).** Label a calibration set per gating criterion by hand. Record agreement with its denominator. **Done when** each gating criterion has a judge above its agreement floor, or is marked diagnostic only.
3. **Agent (M).** Write the labeler, which turns findings, verdicts and verifier results into `labels` with gold and silver grades. **Done when** labels exist for the M4 week and only gold labels are marked gate-eligible.
4. **Agent (M).** Build one private dataset from a recurring cluster. Partition by task, then select failing and held-out cases with a seeded split. **Done when** AC06 passes: the proposer identity cannot read the held-out cases, and no private case is in the public tree.

## M6. Session replay

1. **Agent (L).** Write the replay runner for frozen cases (spec section 3.4). Reuse the fail-closed credential check, the version pins and the per-row version stamp from `scripts/eval/eval_routing_benchmark.py`. Reuse the paired isolation pattern from `evals/workflow_value/`. Use fixtures for side-effecting tools. **Done when** AC03 passes.
2. **Agent (M).** Run one recorded case under two models with repeats. Report paired pass rate, tokens and variance. **Done when** the report exists and its numbers reproduce on a second run within the noise floor.

## M7. Connect replay to the improvement loop

1. **Agent (M).** Wire proposal creation from eligible clusters to the SkillOpt evidence path: `_skillopt_evidence_cli.py` (`weakness-check`, `manifesto-check`, `pin`, `pin-check`) and `skillopt.py` (`pair-gate`, `buffer-check`, `buffer-add`). **Done when** one proposal carries its target file, predicted fix, predicted regression and evidence IDs.
2. **Agent (M).** Apply the existing blueprint path gate and the narrower scope in spec section 8.2. Before candidate work, divert rewrites that require protected receipts to the separate authorized process. **Done when** AC08 passes.
3. **Agent (L).** Run one full cycle on an eligible instruction change that requires no protected receipt. Freeze the eval, write the candidate, run the paired comparison, apply the gate, write the receipt. Follow the authorized ship stage. Without coverage under D4, stop at the local receipt and commit. **Done when** the cycle shows one accepted or rejected change with before and after numbers, and AC07 passes on a deliberately bad candidate.
4. **Agent (M).** Join the existing live check to the recorded cluster and attach a revert proposal on failure. **Done when** a merged change has a live-window result recorded against its cluster.
5. **Agent (S).** Exercise the existing abort and operator resume paths. Add spend and calibration stops from section 10. **Done when** a simulated protected-path write and a simulated ceiling hit each stop the loop and produce a report.

## M8. Model router

1. **Agent (M), after M1.** Write the inventory file schema and a loader. The loader reads the harness provider settings, proxy account usage and the price table. Keep instance values in operator-local configuration. Test multiple subscriptions per provider and a pool reserved for small jobs. **Done when** the loader lists every model in the M0 mix with tier, pool and price.
2. **Agent (M), after M1.** Write the handoff envelope schema (spec section 9.7) and a validator. **Done when** the validator accepts a complete envelope and rejects one with a missing workspace field.
3. **Agent (M).** Integrate policy v1 with the director worker row and decision receipts. Verify the checked-in routing contract before connecting live placement. Start from the lightest-sufficient rule in `scripts/eval/eval_model_routing.py`. Train it from M3 data. **Done when** the script returns a decision with candidates and scores for each task class that has the minimum runs, and returns "incumbent" for the rest.
4. **Owner (S).** Decide D3 (the ADR or amendment on measured routing policy). **Done when** the decision is recorded. Without it, the router stays in shadow.
5. **T3 Code maintainer (L).** Add the run-start selection hook and the escalation action that carries the envelope. This work is outside this repository. **Done when** a T3 run can read a decision before start, and an escalation creates a provider handoff with a valid envelope (AC12).
6. **Agent (M).** Run shadow mode for one week. **Done when** AC10 and AC11 pass: every eligible run has a decision row, and a 429 produces a fallback event without a second decision. A retry that changes model fails the compatibility fixture.
7. **Owner, then agent (M).** After D3, budget approval, successful paired replay and shadow validation, randomize one reversible class between incumbent and challenger. Use an independent-arm interval for the canary and a paired interval for replay. **Done when** the router view shows before and after cost per accepted outcome for that class, and AC13 passes on a simulated regressing policy. Keep the incumbent when evidence is incomplete.

## M9. Release evidence and consumer registration

1. **Agent (M).** Write the release manifest generator and require compatibility receipts for MCP servers. Include commit SHA, component digests, harness versions and evidence pointers. **Done when** AC14 passes.
2. **Agent (M).** Write the consumer catalog entry schema and its validator (spec section 2.4). **Done when** the validator rejects an unmerged entry, a duplicate key and a missing readiness receipt.
3. **Instance one (M).** Register a release, replay the pilot's own cases on an upgrade, then enable it. **Done when** AC15 passes in the pilot's environment.
4. **Owner (S).** Approve the first published manifest. Publishing is outbound. **Done when** the manifest ships with a release.

## Reuse map

| Need | Existing component |
|---|---|
| Scheduled judge and T3 thread correlation | `scripts/friction_judge/` and [judge operations](../../operations/friction-judge/README.md) |
| Improvement, protected paths, ledger, live checks | [Blueprint](../../factory/improvement-loop/blueprint.yaml) and `scripts/factory/improvement_loop.py` |
| Dispatch and quota decisions | [Director](../../factory/director.md) and [standing rulings](../../factory/threads.md) |
| Paired work without a live forge | [Workflow value harness](../../../evals/workflow_value/README.md) |
| Transcript parsing | `scripts/eval/_claude_stream.py`, `_codex_rollout.py`, `_copilot_cli_transcript.py`, `skill-doctor/scripts/session_corpus_sources.py` |
| Friction signals | `scripts/failure_classifier/classifier.py`, `friction.py`, `avoiding-manufactured-work/scripts/friction_report.py`, `scripts/metrics/friction_calibration.py` |
| Labeled friction data | `.project-toolkit/analysis/req-048-friction-v2-labels.csv` |
| Eval cases and runner | `evals/skills/<skill>/<case-id>/`, `evals/skills/run.py`, `evals/agents/run.py` |
| Gating and evidence | SkillOpt (`src/claude/skills/skillopt/scripts/`), `scripts/validation/check_skill_rewrite_evidence.py`, schema-2 receipts |
| Trust checks | `_skillopt_trust.py` (`noise_floor`, `mechanism_probe`, `oracle_check`, `served_model`), `_skillopt_taxonomy.py` |
| Spend ledger | `evals/skills/ledger.jsonl` and `_skillopt_ledger.py` |
| Fail-closed comparison runs | `scripts/eval/eval_routing_benchmark.py` |
| Model placement prior art | `scripts/eval/eval_model_routing.py`, `evals/model-routing/REPORT.md` |
| Event schema base | `src/claude/skills/observability/schema.json` |
| Session mining | `skillopt/scripts/mine_sessions.py`, `skill-doctor/scripts/collect_sessions.py` |
| Decision thresholds | `SPEC-paired-ab-eval-gate.md` |
| Action tiers | ADR-112 |
| Request log | ClickHouse `hub` database and its history importer (operator deployment, outside this repository) |
| Handoff substrate | T3 Code context handoffs and transfers (outside this repository) |

## Risks

| Risk | Likelihood and impact | Trigger, owner and response |
|---|---|---|
| Too few labeled runs per task class for the router | Likely, high | The agent reports n per class from M3. Classes under the minimum stay on the incumbent. |
| Judges disagree with humans | Plausible, high | The M5 calibration shows low agreement. The criterion stays diagnostic. Gates use verifiers only. |
| Payload text leaks into a public file or PR | Plausible, high | AC02 and a pre-commit scan catch it. Quarantine the record, rewrite the file, and report to the owner. |
| The loop proposes changes that pass evals but do not hold live | Plausible, medium | The M7 live check fails. The loop proposes a revert. Two counted cycles without a qualifying PR trigger the existing abort. |
| T3 Code hooks are not available | Plausible, medium | M8 step 5 cannot proceed. The router stays in shadow and logs its decisions. Measurement still runs. |
| Hub access interrupted | Possible, medium | Record the gap and retry through the read-only gateway. Incomplete coverage blocks promotion. |
| A cheaper route loses quality without detection | Plausible, high | The M8 live check reads pass rate first. A regression reverts even when cost fell. |

**Deferred until evidence warrants it:** a learned router model beyond the policy table, a Splunk adapter, new auto-merge grants, shipping consumer telemetry back to the factory, and phase-level model switching inside one task.
