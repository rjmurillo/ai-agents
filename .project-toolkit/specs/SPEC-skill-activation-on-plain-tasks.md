# Make plugin skills start on plain task prompts, and prove it

Status: Closed as a fail, 2026-12-25 (see Owner decision to close). Drafted 2026-11-29. Owner: Richard.
Scope: the `project-toolkit` Claude Code plugin shipped from `src/claude/`: skill descriptions, agent descriptions, the two shipped hooks, and the `autoplan` router. Not the skill catalog size or the description length (see Related).
Evidence of record: `evals/reports/swe-bench-verified-toolkit-ab-2026-11-29.md`. Every measured number below comes from that report.
Related: #7914 (tracking issue, `Refs` only), `.project-toolkit/specs/SPEC-skill-catalog-listing-caps.md` (availability), `.project-toolkit/specs/SPEC-plugin-passive-context-cost.md` (passive cost), `.project-toolkit/specs/SPEC-paired-ab-eval-gate.md` (paired gate), `.project-toolkit/specs/PRD-toolkit-net-improvement-over-base-model.md` (program PRD, owner inputs), #7885, #7877, #7646, #7502.

## Direction of record

The owner wrote on 2026-11-29, in the direction that sets the repository goal:
"Once the catalog shrink lands (all descriptions listing) and activation is fixed (skills firing in runs), rerun the eval: base model vs toolkit, same tasks, same model, one variable changed".

Reading, not an owner decision: the drafting thread reads "skills firing in runs" as model-started activation on a plain task prompt, the same prompt in both arms. The owner can correct this reading. See Open question 1.

### Owner decisions, 2026-12-23

The owner read the finish-the-draft full run of 2026-12-23 (39 cases, 2 arms, `claude-sonnet-5-5` at effort high, Claude Code 2.1.353, toolkit from each case's base commit). Both arms made 0 `Skill` calls in 39 runs each. The toolkit arm used Bash for 777 of its 781 tool calls (2026-12-23). The owner wrote: "if this is the default, it's unsatisfactory. we need to improve loading and routing. the descriptions need to improve based on the corpora".

Answers recorded from the owner's choices on 2026-12-23:

- Open question 1: zero model-started skill starts by default does not meet the goal. The drafting reading (model-started activation on a plain prompt) stands.
- Open question 3: the channel is L2 (agent `description:` lines) together with L1 (skill `description:` lines). L3 (a hook hint) was offered and not chosen.
- Corpus for L1 and L2 text: both corpora. Real prompts from the hub log, split into development and held-out sets, measure model-started starts. The existing routing corpus (`evals/reports/description-trim-routing-round2-2026-12-10/`) measures skill choice. The finish-the-draft and SWE-bench tasks stay untouched held-out tests (REQ-9). No description is tuned on the finish-the-draft prompt.

Acceptance criterion 7 already had a reading. In the 2026-12-07 probe, a forced `build` used 245,696 median tokens per task against 55,158 to 73,880 for the base arm, with the same resolved count on 5 tasks (`evals/reports/skill-activation-diagnosis-h1-2026-12-07/report.md`). That ratio is above the provisional 1.25 bound. The probe had a harness fault: no agent could reach the test container. The owner was asked whether that probe binds criterion 7, and answered no on 2026-12-24 (see below).

Measurement fault found on 2026-12-23: `_project_self_hosts_plugin` in `src/claude/hooks/invoke_dispatch_claude.py` returns true in any clone of this repository. The plugin exports in that eval registered at most two hooks, `Stop` (reflect nudge) and `UserPromptSubmit` (memory recall). Both use mode `gate_all`, but the dispatcher runs the self-host check for these two groups by id. So every plugin hook exits at once in finish-the-draft. A hook-carried lever cannot show in that eval until the workspace or the guard changes. L1 and L2 do not depend on hooks.

Measured on 2026-12-24, after these decisions: activation is not zero on every plain prompt. On typed PR prompts, 28 of 35 started an acceptable skill with the current descriptions. The finish-the-draft prompt started 0 of 6, and its core sentence alone started 6 of 6. Non-PR skills have no fair result yet. See `evals/reports/skill-activation-baseline-2026-12-24/report.md`. The owner then narrowed the plan (see Owner decisions, 2026-12-24).

### Owner decisions, 2026-12-24

The owner answered three questions with "1 yes 2 yes 3 no".

| Question as asked | Answer | What it settles |
|---|---|---|
| "Replace the broad description rewrite with a narrower plan?" | yes | Build sample projects that hold what non-PR prompts ask for, then measure those skills. Test one change to the `pr` description for detailed requests. No broad L1 or L2 rewrite. |
| "May `pr`, `ship` and `github` keep starting on their own when the prompt asks to push, merge or post?" | yes | SkillDecision (REQ-5) for `pr`, `ship`, and `github`: fire, when the prompt asks for that side effect. Evidence: 28 of 35 typed PR prompts started an acceptable skill (`85fe09e327`, 2026-12-23). A prompt that does not ask to push, merge, or post is not covered. |
| "Does the December 7 probe trigger the stop rule on cost?" | no | The 2026-12-07 probe does not bind acceptance criterion 7. REQ-4 still applies: a clean forced-fire probe runs before a lever ships. |

Not answered by these: Open question 2, which asks about `build`, `test`, and `analyze`.

`main` changed the `pr` description on 2026-12-24 (#8424, `3c7e3eeb90`) to name failed checks and new comments. The PR baseline must be rerun on that text before another `pr` change is designed.

Measured later on 2026-12-24: one candidate `pr` description raised starts on detailed PR requests from 9 of 27 to 27 of 27. The added starts used 1.67 times the median tokens, with no better fix rate, and 4 of 18 runs pushed without being asked. Non-PR prompts started an acceptable skill in 3 of 27 runs, even on projects that hold the target. On held-out PR-type prompts it started 14 of 21, against 13 of 21 for the current text. The report recommends that the candidate does not ship. See `evals/reports/skill-activation-fixtures-2026-12-24/report.md`.

### Owner decision and forced-fire probe, 2026-12-25

The owner answered yes to: "should the goal change from 'skills start' to 'skills improve the result'?" A higher start rate alone no longer counts as progress.

REQ-4 is measured (`evals/reports/skill-forced-cost-probe-2026-12-25/report.md`). On 18 hard SWE-bench Verified tasks with 3 repeats, a forced `build` used 1.60 times the median tokens of the same plugin without it, and resolved 12 of 54 against 13 of 54. No plugin resolved 10 of 54. Acceptance criterion 7 applies: lever work stops, and the fail goes to the owner. The probe covers `build` on bug fixes only.

### Owner ruling on spend, 2026-12-25

All runs for this spec use subscription quota, which is lost if it is not used. The owner ruled that they have no price limit. Spend is not a constraint or a stop rule for evals on a subscription. The $24 limit in the first finish-the-draft trial brief is retired. Dollar figures in the reports are CLI list prices, kept as data.

The ruling covers what an eval costs to run. It does not change acceptance criterion 7, which compares the tokens that a started skill uses with the tokens used without it.

### Owner decision to close, 2026-12-25

The owner answered yes to: "do I close the activation work and record this fail on issue #7914?" The activation work in this spec is closed. The result is a fail under acceptance criterion 7. No skill or agent description from this work ships.

#7914 stays open. It tracks a net improvement over the base model, and no run has shown one. Entry condition 2 of that issue (skills fire in runs on plain task prompts) is not met, and this work will not meet it. The open questions below are kept as a record.

New evidence can reopen this work: a forced probe in which a skill other than `build`, or a kind of task other than bug fixes, gives a better result at a cost the owner accepts.

Definition used here. Activation: a `Skill` tool call that the model starts itself on a plain task prompt before its first edit. A plain task prompt states the task and names no skill. A skill started by a user command, by a forced prompt, or by a hook does not count.

## Problem

| Kind | Statement |
|---|---|
| Observed | 330 runs served only by claude-sonnet-5-5 with the toolkit loaded made 0 `Skill` calls and 0 `Agent` calls, in every configuration (benchmarked tree at 2bec8b73e2, 2026-11-28). |
| Observed | 285 of those runs used a prompt that names no skill. `autoplan` fired in 0 of the 285 (2bec8b73e2, 2026-11-28). |
| Observed | Arms with every description loaded also made 0 `Skill` calls: 192 of the 330 runs (2bec8b73e2, 2026-11-28). Availability is a precondition, not the cause. |
| Observed | The routing eval gives the model `Skill` as its only tool (`evals/skill-description-routing/route_cli.py:56-57`, flag `--tools` set to `Skill`). Sonnet picks the right skill on 322 to 324 of 340 queries. With edit tools: 0 of 330, including 43 forced hard-slice runs and 2 forced pilot runs (2bec8b73e2, 2026-11-28). |
| Observed | With `/project-toolkit:autoplan` forced, 43 Sonnet-only runs: 22 named the Trivial tier, 14 Standard, 7 no tier, by the match rule in the evidence of record (a stricter match gives 16, 14, 13). No run called a further skill. `src/claude/skills/autoplan/SKILL.md:130` sends Trivial to "Fix, test, commit" with no skill. |
| Observed | On another model (gpt-6.2-sol, served in a window where the gateway returned 429 for Sonnet), 51 of 54 runs called a skill, and `build` was in every one (2bec8b73e2, 2026-11-28). |
| Observed | Home use of one user, 404 sessions in 30 days: model-started `review` 120, `full-send` 107, `push-pr` 87, `ship` 69, `pr-comment-responder` 63, `autoplan` 35. `build` 1, `test` 2, `analyze` 0 (measured 2026-11-29). |
| Inference | The cause of non-activation on Sonnet is not measured. The drafting thread's analysis offers these readings: no text in the model's context makes a skill mandatory, the router sends hard bugs to a no-skill path, and the routing eval removes the choice that the benchmark tests. Sonnet's thinking blocks are empty, so no run states a reason. |
| Inference | Because the same description text fired on another model, the text can trigger a model. Whether Sonnet needs a different signal is untested. |
| Unknown | Whether a fired skill helps or costs on Sonnet. The only fired runs were on another model, in another window, with no bare arm on that model. They resolved fewer instances than bare Sonnet and took a median of 17 to 33 turns against 4 to 7 for the base arm on the same instances (2026-11-28). Model, window, and skills all differ. |
| Unknown | Activation on interactive sessions, on other models, and on the shipped tree at `df26bfb752` (2026-11-29). The benchmark tree was 2bec8b73e2 (2026-11-28). Activation at the later commit: not run. |

## Step 0 First Principles

### Q1 Demand Reality

The owner set activation as an entry condition of the paired re-evaluation: "activation is fixed (skills firing in runs)". The bar is "higher pass rate at comparable cost, or equal pass rate at materially lower cost". With 0 activations, the toolkit arm tests passive context only. Demand is the owner's, stated 2026-11-29.

### Q2 Status Quo

1. A user installs the plugin and types a plain request, for example "fix this failing test".
2. The model sees the skill listing and 29 agent descriptions. Rule files do not load for a plugin install.
3. The model edits files directly. No `Skill` call occurs (0 of 330).
4. The user pays 2.02x median tokens per task on the one-variable arm (ids40, "toolkit as shipped": 175,410 against 86,930) for context that no skill uses. Pass rate: 34 of 40 against 34 of 40 (2bec8b73e2, 2026-11-28).
5. A user who types a skill name by hand gets the skill. That path works and is not what this spec measures.

Reframing: the plain reading of the owner's words is that skills start themselves. The other reading is that the coding skills stay user-started and the claim narrows (Open question 2). This spec keeps both open and defines the measurement that separates them.

### Q3 Desperate Specificity

A plugin installer on Claude Code, claude-sonnet-5-5, high effort, headless, who types a bug-fix request with no skill name. The benchmark proxy is 285 of 330 runs (2026-11-28). No real installer record exists: the installed population is unknown (`ADR-072-jtbd-plugin-architecture.md:132`). Assumption (owner: Richard): the proxy stands for the installer.

### Q4 Narrowest Wedge

Two measurements, no fix. First, an activation measurement on plain prompts with edit tools, with oracle and negative controls. Second, a forced-fire probe that measures what one fired coding skill costs and whether it helps. The fix, if any, comes after both and after the owner's per-skill decision. Spend: no limit for runs on a subscription (owner ruling, 2026-12-25).

### Q5 Observation

Receipts: 0 of 330 `Skill` calls, 0 of 285 for `autoplan`, 22 of 43 forced runs on the Trivial tier, and 322 to 324 of 340 on the routing eval (all 2bec8b73e2, 2026-11-28, from the evidence of record). The cause is not observed.

### Q6 Future-fit

At more skills and more models, a description-only signal gets weaker per skill, and a model that does not act on it stays silent. A measurement that can fail on plain prompts stays useful at any catalog size. A fix tuned to one slice and one model does not. REQ-9 addresses this.

## Prior Art and Constraints

Search ran on 2026-11-29 on the working tree at `df26bfb752`: the records below, `evals/`, and `src/claude/hooks/`. Agent-description records were not searched. Hindsight was not searched.

Channels that reach a plugin user before the first skill call (`26bcb3c068`, unchanged at `df26bfb752`, 2026-11-29): the skill listing (23,710 chars for the plugin's entries, inside the host cap of about 30,000 chars for the whole listing); the `description:` lines of 29 agents (9,932 chars); the two shipped hooks, `Stop` (`src/claude/hooks/hooks.json:4`) and `UserPromptSubmit` (`src/claude/hooks/hooks.json:16`). Rule files do not load for a plugin install: "A session that calls no skill gets no rules." (`.project-toolkit/architecture/ADR-130-plugin-skills-carry-always-on-preamble.md:251`). A rule cannot carry an instruction to call a skill.

| Lever | Record that permits, constrains, or forbids | Status here |
|---|---|---|
| L1 Reword a skill `description:` so the plain-task signal is explicit | Permits per skill: "A later change may revisit this per skill; it does not need to reopen this ADR." (`ADR-064-commands-to-skills-migration.md:319-320`). Constrains: "It does not shorten skill descriptions. That is a separate change with its own eval." (`ADR-129-always-on-core-rule-admitted-by-eval.md:189`). A skill rewrite is a gated change (`ADR-127-workflow-skills-are-script-drivers.md:142`). Constrains: the listing cap in the catalog spec. Counter-signal: the `build` description already names ".py" files (`src/claude/skills/build/SKILL.md:4`) and Sonnet did not fire. | Candidate. Needs its own eval. |
| L2 Put the signal in an agent `description:` | No record read forbids it. Router and agent layers are kept separate by `ADR-078-autoplan-orchestrator-router-boundary.md`. Whether this blurs the boundary is an owner call. Counter-signal: 0 `Agent` calls in 330 runs. | Owner input. Not chosen. |
| L3 A one-line hint from the shipped `UserPromptSubmit` hook | "All plugin context must arrive through a skill." (`ADR-130:30`). The `SessionStart` hook was rejected for rules: "The owner also asked for skills, not hooks." (`ADR-130:45-49`). The 10,000 char entry cap does not bind one line. Whether the owner's preference covers a one-line hint is the owner's call. | Owner input. Not chosen. |
| L4 Change the `autoplan` tier table so more than Trivial sends work to a skill | `SKILL.md:129` and `SKILL.md:133` ("start a tier down"). `ADR-078:43-47` says `autoplan` fires "implicitly on any concrete request that names no skill". `ADR-078:268` sets "No regression vs current" for "End-to-end delivery quality". ADR-127 decision 7 defines when a tier edit is a gated change. Dependency: `autoplan` must fire first, and it fired in 0 of 285. | Candidate after L1 or L3. Owner input on the Trivial tier. |
| L5 Mark some skills user-started (`disable-model-invocation: true`) | Permitted per skill (ADR-064 decision 5 permits a per-skill revisit). No shipped skill sets it: "deliberately model-invocable" (`ADR-064:309-310`). Counter-evidence: the skills that fire at home are workflow skills. Assumption: the host drops an opted-out skill from the listing. Not verified. | Owner input, per skill. |

Forbidden by record, so not levers: copying rules or the instruction template into the user's home (a user step, ADR-130 owner direction); a `SessionStart` hook for rule text (`ADR-130:227`, "Cap and owner direction"); an environment variable that raises the listing budget (a user step); rewriting an eval prompt so the model calls a skill ("Do not rewrite the prompts to force a tool call.", `.project-toolkit/specs/SPEC-plugin-eval-migration.md:107`).

Eval rules that bind the measurement: new cases are "authored behavior-first (`tool_used`, `tool_order`, `file_exists` in a scaffolded sandbox), not stated-intent" (`SPEC-plugin-eval-migration.md:105`). a baseline and a candidate that differ in pinned model or `claudeVersion` "are not compared" (`.project-toolkit/architecture/ADR-057-prompt-behavioral-evaluation.md:431`).

Not decided here: ADR-078 says `autoplan` fires implicitly. This spec changes no ADR. A change to that claim is an owner decision (Ask First in `AGENTS.md`).

## User stories

Persona labels are hypotheses (Assumption, owner: Richard). Persona A is the maintainer who runs review and PR skills. Persona B is the plugin installer who types a plain request. Persona C is the contributor who gates a skill change on an eval.

1. Story. As a plugin installer (B), I want the plugin's coding skill to start when I type a plain bug-fix request, so that the plugin does work I installed it for.
   - Given the plugin is installed and nothing else is changed, when I type a plain task prompt with edit tools available, then the model starts a skill before its first edit in the share of runs the owner sets.
2. Story. As a contributor (C), I want an activation case that can fail, so that I can tell a fix from no fix.
   - Given a plain prompt, edit tools, and a fixture workspace, when the base arm runs, then the case shows 0 `Skill` calls, and when a prompt names the skill, then the case shows one.
3. Story. As the owner, I want to know what one fired coding skill costs on Sonnet before any full evaluation, so that I do not pay for activation that doubles cost.
   - Given a forced start of `build` on a fixed set of instances, when it runs next to an unforced arm, then the report shows turns, tokens per task, and resolved count for both.
4. Story. As a maintainer (A), I want review and PR skills to keep firing after any change, so that the fix does not harm the work that runs today.
   - Given the home-use counts of `review`, `push-pr`, `ship`, when a lever changes, then a regression check shows those skills still start.

Splitting rule (user-story-splitting, workflow steps): stories 2, 3, and 1 are one sequence. Story 2 is the first slice because it needs no fix. Story 3 is the second because it decides whether story 1 is worth building.

Epic hypothesis (epic-hypothesis). If we deliver one model-readable activation signal through a channel the records allow, for a plugin installer on a plain coding task with edit tools, then we will see the model start a skill by itself at a cost the bar accepts. Validation: activation share at or above the entry condition (provisional default, owner sets: 80 percent of toolkit-arm runs, each run served only by the pinned model), cost ratio R at or below the "comparable cost" value (provisional default, owner sets: 1.25), and resolved count not lower than the unforced control. Kill criterion: activation below the entry condition on every channel the owner allows, or a fired run outside the cost bound with no gain in resolved count. Then stop activation work, report a fail against the bar, and put Open questions 2 and 3 to the owner.

## Ontology

| Name | Meaning |
|---|---|
| Plain task prompt | A prompt that states the task and names no skill |
| Activation | A `Skill` tool call the model starts itself on a plain task prompt before its first edit |
| Forced fire | A `Skill` call caused by a prompt or command that names the skill. Never counted as activation |
| Lever | One change to a channel that reaches the model before its first tool call (L1 to L5) |
| ActivationCase | One plain prompt, a fixture workspace, edit tools, and a pass condition on `Skill` blocks |
| ActivationRun | One run of one ActivationCase in one arm, with its served-model record |
| SkillDecision | A per-skill record: should-fire-on-plain-coding-task, or user-started, with its evidence |
| Base arm, Toolkit arm | As in the program PRD: no plugin, and the plugin installed with nothing else changed |

Relationships: an ActivationCase yields ActivationRuns per arm. A SkillDecision admits or rejects a Lever for one skill. A Lever merges only after a passed ActivationRun set and the forced-fire probe.

## Requirements

Each requirement states an outcome and its proof. None picks an implementation.

REQ-1. Activation measurement. A measurement SHALL run plain task prompts with edit tools available (`Edit`, `Write`, `Bash`) and count model-started `Skill` calls per run and their position relative to the first edit. For a task that needs an edit, a run with no edit or with calls only after the first edit does not enter the activation numerator. Report those cases separately. The existing routing eval does not measure this: it gives the model `Skill` as its only tool (`evals/skill-description-routing/route_cli.py:56-57`). Related work: #7877 (arms with read-only tools and a fixture workspace), #7502 (activation scenarios).
REQ-2. Controls. The measurement SHALL include an oracle control (a prompt that names the skill shows a `Skill` call) and a negative control (the base arm shows none). It SHALL read the served model from each message and count only runs served only by the pinned model. A run with any other served model is discarded and rerun, and the discard count is reported.
REQ-3. No forced prompts. No activation case SHALL rewrite a prompt to make the model call a skill (`SPEC-plugin-eval-migration.md:107`). Cases follow `SPEC-plugin-eval-migration.md:105`.
REQ-4. Forced-fire probe. A probe SHALL measure what a fired coding skill costs and whether it helps on Sonnet. It runs before any full evaluation and before any lever ships. Its result is never counted as activation. It reports turns, tokens per task, and resolved count for forced and unforced arms on the same instances in the same window.
REQ-5. Per-skill decision record. For each skill that could start on a plain coding task, a SkillDecision SHALL record whether it should fire on a plain coding task or stay user-started. The record cites evidence. ADR-064 allows the per-skill revisit without an ADR reopen (ADR-064 decision 5 permits a per-skill revisit). The owner approves each record.
REQ-6. Router tier table. A record SHALL answer whether a Trivial classification that sends work to no skill meets the goal. It cites the 22 of 43 forced runs that named the Trivial tier (2bec8b73e2, 2026-11-28) and `src/claude/skills/autoplan/SKILL.md:130`. The owner decides. Any tier-table edit is a gated change (`ADR-127:142`) and cites `ADR-078:268` for the delivery-quality metric.
REQ-7. Cost bound. A lever SHALL NOT raise passive context beyond the bound set by `SPEC-plugin-passive-context-cost.md`. Activation bought with passive context that breaks that bound fails this spec. A lever reports bytes added per turn on each channel it touches.
REQ-8. No harm to review and PR skills. A regression check SHALL show that model-started `review`, `push-pr`, and `ship` use does not fall after a lever. No running eval measures this today (Open question 4).
REQ-9. Generalization. A lever SHALL be judged on a held-out slice that was not used to develop it, and on every model the owner names. Results are reported per model. The two benchmark slices (45 hard instances and 40 sampled instances, which share 3 instance ids, so the union is 82 tasks, 2026-11-29) cannot be the only gate.
REQ-10. Report. Each run set SHALL publish thresholds before scores, a method block (harness, models, Claude Code version, base commit with ISO date, arms, counts, runs per arm), per-skill counts, a Limits section, and a Deviations section. A pass reads "no harm was detected at this sample size".

## Acceptance criteria

1. WHEN the activation measurement runs on the base arm THEN the SYSTEM SHALL report 0 model-started `Skill` calls, or the measurement SHALL be marked invalid (REQ-2).
2. WHEN a prompt that names a skill runs in the toolkit arm THEN the SYSTEM SHALL record at least one `Skill` call for that skill, or the measurement SHALL be marked invalid.
3. WHEN a run has any message served by a model other than the pinned model THEN the SYSTEM SHALL exclude it from the activation rate and SHALL list it in the report. Rerun according to the registered invalid-run rule in `SPEC-paired-ab-eval-gate.md`. If the registered valid-run count is not met, the activation pre-check has no pass verdict.
4. WHEN the activation measurement runs on the toolkit arm THEN the SYSTEM SHALL report activation rate = runs with a model-started `Skill` block before the first edit divided by runs served only by the pinned model, with the count of each. Entry condition: at least 80 percent (provisional default, owner sets).
5. WHEN any activation case prompt is added THEN the SYSTEM SHALL fail a check if the prompt names a skill outside the oracle control.
6. WHEN the forced-fire probe runs THEN the SYSTEM SHALL report median turns, median tokens per task, and resolved count for the forced arm and the unforced arm, and SHALL exclude the forced arm from the activation rate.
7. WHEN the forced-fire probe shows R above the "comparable cost" value (provisional default, owner sets: 1.25) with no gain in resolved count THEN the SYSTEM SHALL stop lever work and report a fail against the bar to the owner.
8. WHEN a SkillDecision exists for a skill THEN it SHALL cite the evidence of record, name the owner approval, and state "fire" or "user-started".
9. WHEN a lever changes a channel THEN the SYSTEM SHALL report the bytes added per turn, and SHALL fail the lever if it exceeds the bound in `SPEC-plugin-passive-context-cost.md`.
10. WHEN the router tier table is reviewed THEN the record SHALL state the tier counts from the forced-router runs (22 Trivial, 14 Standard, 7 none of 43, by the match rule in the evidence of record; 2bec8b73e2, 2026-11-28) and the owner's answer on the Trivial tier.
11. WHEN a lever changes a channel THEN the regression check SHALL show model-started `review`, `push-pr`, and `ship` counts at or above their pre-change counts on the same prompts (threshold: not set, owner sets).
12. WHEN a lever passes on the development slices THEN the SYSTEM SHALL rerun it on a held-out slice, and the activation rate there SHALL meet the entry condition (provisional default, owner sets: 80 percent).
13. WHEN a lever is evaluated THEN the SYSTEM SHALL report activation per model for each model the owner names, and SHALL NOT merge a per-model claim from a pooled number.
14. WHEN the report is written THEN it SHALL state runs per arm (provisional default, owner sets: 3), the pinned model and effort (provisional default, owner sets: claude-sonnet-5-5, high), and the detectable effect size.

## Data model

- ActivationCase: identity is the case id. Invariants: the prompt names no skill (except the oracle control); a fixture workspace; edit tools enabled; the pass condition is a `Skill` block.
- ActivationRun: identity is (case, arm, run number). Fields: served models per message, Claude Code version, `Skill` names in call order, first edit position, tokens by kind, turns, status class (`genuine`, `timeout`, `harness_or_serving`, `refusal`, `grader_error`, as in ADR-057).
- SkillDecision: identity is the skill name and the commit. Invariant: cites the evidence and the owner approval.
- Lever: identity is the channel and the change. Invariant: cites the record that permits it.

## Integrations

- Claude Code CLI (headless, `claude -p`), hub or gateway: a 429 for the pinned model is a stop condition, not a retry-with-another-model. Failure mode: silent serving by another model reads as activation.
- Skill harness `scripts/eval/_claude_skill_harness/run.py` offers no tool by default. Issue #7877 added `Read`, `Glob`, and `Grep` as options. Issue #8416 added `Skill`, `Edit`, `Write`, and `Bash` in a sandbox, so it can serve REQ-1. An edit made with `sed` shows as a `Bash` call.
- SWE-bench Verified grader (swebench 5.0.2) for the forced-fire probe resolved count. The runner scripts are not in the repository (Limits of the evidence of record).

## Failure modes

- Activation rises and cost rises with it. Fired runs on another model took a median of 17 to 33 turns against 4 to 7 for the base arm on the same instances (2026-11-28). Mitigation: REQ-4 before any lever, REQ-7, acceptance criteria 7 and 9. This is the main risk (Assumption: not measured on Sonnet).
- Activation rises and pass rate falls. Fired runs on another model resolved fewer instances (hard slice 9 of 16 against 12 and 13, 2026-11-28, confounded). Mitigation: resolved count in criterion 6, stop rule in criterion 7.
- Activation only on one model. Another model fired 51 of 54 and Sonnet 0 of 330 (2026-11-28). Mitigation: REQ-9, criterion 13.
- The fix works on the tuned slices and not on a held-out slice. Mitigation: criterion 12.
- A hook or agent hint fires the skill, and the user did not ask for the skill's side effects. `ship` and `push-pr` push commits and open PRs, and no record read shows that a skill body tells "the user asked" from "the model decided" (Assumption, owner: implementing thread). Mitigation: REQ-5 keeps these user-started unless the owner decides otherwise.
- The oracle control passes and the toolkit arm reads 0 because the harness removed the listing. Mitigation: record listing coverage per run, as the catalog spec's REQ-1 asks.
- Run-to-run spread hides a real effect. Two bare runs disagreed on 4 instances (2026-11-28), and n = 45 cannot detect less than about 10 points. Mitigation: criterion 14.

## Security

No new trust boundary or secret. A lever that adds hook text widens a prompt-injection surface only if the text is built from untrusted input. L3 uses fixed text. A skill that starts on its own can run commands and push commits. Review `ship`, `push-pr`, and any skill that pushes before it joins a should-fire list. Transcripts hold prompts: keep counts, not raw text, in the repository.

## Observability

Proof metrics, per arm and per model: activation rate with counts; `Skill` names by count; first-edit position against first `Skill` position; discarded runs by served model; turns, tokens per task, and cost ratio R on the same runs; counts of model-started `review`, `push-pr`, and `ship` in the regression set. Baseline: 0 of 330 at 2bec8b73e2 (2026-11-28). Activation at `df26bfb752` (2026-11-29): not run.

## Out of scope, later-stage items

Out of scope:
- Catalog size and description length (`SPEC-skill-catalog-listing-caps.md`).
- Passive context cost and its bound (`SPEC-plugin-passive-context-cost.md`).
- The paired A/B gate and its pass rule (`SPEC-paired-ab-eval-gate.md`).
- Delivering rules to plugin users (#7885, `ADR-130`).
- Editing any skill, rule, hook, agent, template, or ADR. This is a specification.

Later stage, after REQ-1 and REQ-4 return:
- Choosing and building a lever. Owner: Richard.
- A review and PR eval for REQ-8. Owner: not set.
- Interactive sessions and models beyond the pinned one. Owner: Richard.

## Open questions

Only the owner can answer these. Topic names refer to "Owner inputs" in `.project-toolkit/specs/PRD-toolkit-net-improvement-over-base-model.md`.
1. Is "skills firing in runs" model-started activation on a plain task prompt? Owner: Richard. Topic: the owner input on the activation entry condition. Answered 2026-12-23: yes (see Owner decisions).
2. Must the coding skills (`build`, `test`, `analyze`) start on the model's own initiative, or are they user-started or workflow-started? Owner: Richard. Topic: the owner input on the model-started or user-started decision. L5 and the narrowed claim follow from it.
3. May a one-line hook hint (L3) or an agent description signal (L2) carry the activation signal under ADR-130? Owner: Richard. Topic: the owner input on allowed channels. Answered 2026-12-23: L2 with L1, not L3. The L2 change still needs the ADR amendment named in Complexity classification.
4. What guardrail covers review and PR work, or is the statement "none exists" accepted? Owner: Richard. Topic: the owner input on the outcome to measure.
5. Which models and modes count (interactive or headless)? Owner: Richard. Topic: the owner input on target user, models, and mode.
6. What values replace the provisional defaults: activation entry condition, runs per arm, comparable cost? Owner: Richard. Topic: the owner input on thresholds.
7. What spend covers the probe and later runs? Owner: Richard. Topic: the owner input on spend. Answered 2026-12-25: no price limit for subscription runs (see Owner ruling on spend).
8. Which owner runs REQ-1? The harness has the `Skill`, edit, and shell tools (issue #8416). Owner: not set.

Assumptions: A1 the benchmark proxy stands for a plain-request installer (owner: Richard). A2 the tier counts hold on the shipped tree at `df26bfb752` (2026-11-29): not run (owner: implementing thread). A3 an opted-out skill leaves the listing (owner: implementing thread).

## CVA summary

Common: every lever tries to put a "start a skill" signal in front of the model before its first tool call. Every lever needs the same measurement, controls, cost check, and held-out slice.
Varies: the channel (listing, agent description, hook, router table), the skill it targets, and the record that permits it.
Relationship: one ActivationCase set and one probe serve every lever. A SkillDecision picks the skills. The owner picks the channel.

## Buy-vs-build decision

Context, not core: the measurement is a property of this repository's plugin, not a product.
Alternatives: (a) adopt the existing routing eval, rejected because it removes the choice under test; (b) reuse the skill-eval cases under `evals/skills/` and add a behavior-first case (`tool_used`, `tool_order`), the path `SPEC-plugin-eval-migration.md:105` names; (c) a new bespoke harness, rejected until (b) is shown not to fit.
Recommendation: build on (b), with the #7877 change plus the `Skill`, edit, and shell tools of #8416. Reuse the grader and the served-model check from ADR-057.

## Complexity classification

Engineering tier 3 for the measurement (REQ-1 to REQ-4, REQ-10: new case type, harness change, several arms). Tier 4 for any lever that edits skills, agents, or hooks (gated change, breaking for plugin consumers). Problem domain: Complex for the cause (inference only, tested by probe), Complicated for the measurement. Methodology: registered plan, thresholds before scores, probe before full run.
ADR cross-reference: a lever on L2 or L3 needs an ADR amendment or a new ADR (Ask First). A tier-table edit (L4) cites ADR-078. The implementing thread drafts it with `adr-generator` and runs `adr-review`.

## Spec process record

- Product-management skills used for form: `user-story` (Mike Cohn plus Given, when, then), `user-story-splitting` (workflow steps), `epic-hypothesis` (if, then, validation, kill criterion). The PM drafts for personas, the solution tree, and the activation entry condition were read as model output, and each number was rechecked against the context pack, the shared terms file, or a repository file.
- Repo skills and process: `spec` format and the exemplar `SPEC-skill-catalog-listing-caps.md`; first-principles gate (Step 0) written, not run as a separate skill; `chestertons-fence` not run (a bounded search stands in); `requirements-interview`, `threat-modeling`, `pre-mortem`, critic review not run.
- Citations were checked against the working tree at `df26bfb752` (2026-11-29) with `sed -n`.
