# PRD: Net improvement of the project-toolkit plugin over the base model

Status: Draft, 2026-11-29. Owner: Richard.
Scope: the `project-toolkit` plugin shipped from `src/claude/` (104 skills, 29 agents, 2 hooks at `26bcb3c068`, 2026-11-29). This PRD covers the program that must show, with a paired evaluation, that the plugin gives a net improvement over the base model.
Evidence of record: `evals/reports/swe-bench-verified-toolkit-ab-2026-11-29.md`. Every measured number in this PRD comes from that report.
Related: Refs #7914. Specs of this program: `.project-toolkit/specs/SPEC-skill-activation-on-plain-tasks.md`, `.project-toolkit/specs/SPEC-plugin-passive-context-cost.md`, `.project-toolkit/specs/SPEC-paired-ab-eval-gate.md`. Availability is owned by `.project-toolkit/specs/SPEC-skill-catalog-listing-caps.md` (issues #7779, #7801, epic #1944). Records that bear on it: `.project-toolkit/architecture/ADR-057-prompt-behavioral-evaluation.md`, `.project-toolkit/architecture/ADR-064-commands-to-skills-migration.md`, `.project-toolkit/architecture/ADR-072-jtbd-plugin-architecture.md`, `.project-toolkit/architecture/ADR-078-autoplan-orchestrator-router-boundary.md`, `.project-toolkit/architecture/ADR-127-workflow-skills-are-script-drivers.md`, `.project-toolkit/architecture/ADR-129-always-on-core-rule-admitted-by-eval.md`, `.project-toolkit/architecture/ADR-130-plugin-skills-carry-always-on-preamble.md`, `.project-toolkit/specs/SPEC-plugin-eval-migration.md`. Open issues: #7885, #8416, #7646, #7502.

## Direction of record

Richard ruled on 2026-11-29:
"your three verdicts (availability 67 of 104 as shipped, activation zero in 330 runs, effectiveness parity at about 2x cost) set the repo goal. The fix is not done until the paired re-eval proves a NET improvement over the base model. Once the catalog shrink lands (all descriptions listing) and activation is fixed (skills firing in runs), rerun the eval: base model vs toolkit, same tasks, same model, one variable changed, multiple runs per arm, failed runs counted, medians and spread for pass rate and tokens per task. Pass bar: higher pass rate at comparable cost, or equal pass rate at materially lower cost. Parity at 2x cost is a fail and gets reported as one."

The direction sets the goal, the two entry conditions (catalog shrink landed, activation fixed), the shape of the test (paired, same tasks, same model, one variable, several runs per arm, failed runs counted, medians and spread), the two metrics (pass rate and tokens per task), and the pass bar in words. It does not set the runs per arm, the task slices, the model, the effort level, a number for "comparable cost", "materially lower", "higher" or "equal" pass rate, or a number for "skills firing". It does not say whether "materially lower" is measured against the base arm or against today's toolkit. It does not say how a timeout is counted when ADR-057 differs. This PRD proposes a provisional default for each open value and marks it "provisional default, owner sets". The proposals are the drafting thread's, not the owner's. Section "Owner inputs" lists every value only the owner can set.

## Executive summary

The shipped toolkit fails the owner's bar today: on 40 sampled instances it resolved 34 of 40 against 34 of 40 for the base arm at 2.02 times the median tokens per task. The model started no skill in 330 of 330 runs on claude-sonnet-5-5, and 37 of 104 skill descriptions do not reach the model (`26bcb3c068`, 2026-11-29). This program builds the three pieces that sit between that result and a pass: activation on plain tasks, a lower passive context cost, and a paired evaluation gate that can fail. The catalog thread owns availability. The program ends only when the paired re-evaluation passes the bar, and that re-evaluation has not been run.

## Problem statement

A person who installs the `project-toolkit` plugin and types a plain task prompt needs a better result than the base model, or the same result at materially lower cost. Today that person pays about double for a resolved count that matches the base arm.

Baseline against the owner's bar, one variable changed (SWE-bench Verified, claude-sonnet-5-5, high effort, Claude Code 2.1.332, toolkit tree at `2bec8b73e2`, 2026-11-28). Only one arm changes a single variable, the 40-instance arm "toolkit as shipped":

| Measure | Base arm | Toolkit arm (as shipped) | Source date |
|---|---|---|---|
| Resolved, 40 sampled instances | 34 of 40 | 34 of 40 | 2026-11-28 |
| Median tokens per task | 86,930 | 175,410 | 2026-11-28 |
| Cost ratio R | 1 | 2.02 | 2026-11-28 |

The verdict is a fail: parity at about 2x cost. Further measured facts, all in the evidence of record:

- Activation: 330 runs served only by claude-sonnet-5-5 with the toolkit loaded made 0 Skill calls and 0 Agent calls, in every configuration (2026-11-28). 285 of them had a plain task prompt, and `autoplan` fired in 0 of them.
- Availability: 67 of 104 descriptions reach the model, and 37 skills are listed by name only, among them `review`, `test`, `spec`, `ship` and `push-pr` (`26bcb3c068`, 2026-11-29).
- Toolkit with rules copied in (45 hard instances, 2026-11-28): 29 to 33 of 45 resolved against 32 and 30 of 45 for two base runs, median tokens per task 392,044 to 517,634 (2.06x to 2.72x). These arms had rule files copied in by hand, so they are not a one-variable comparison. Two base runs disagree on 4 instances and differ by 2 net. On the 42 instances where every run stayed on the requested model, a toolkit arm differs from a base run by -3 to +3 net. With one run per toolkit arm, the data do not separate an effect from run-to-run spread and show no consistent direction.
- Fired skills: when skills did fire, on another model in a window when the gateway returned 429 for Sonnet, runs took a median of 17 to 33 turns against 4 to 7 for the base arm on the same instances and did not resolve more tasks. Model, time window and skills all differ, so the skills are not isolated (2026-11-28).
- Rules: a plugin install delivers no rule files, so a session that calls no skill gets no rules (`.project-toolkit/architecture/ADR-130-plugin-skills-carry-always-on-preamble.md:251`: "A session that calls no skill gets no rules.").
- Channels that reach a plugin user before the first skill call at `26bcb3c068` (2026-11-29): the skill listing, the `description:` lines of 29 agents, and the two shipped hooks (`UserPromptSubmit`, `Stop`).

Reading: the plugin adds text to every turn, the model never starts a skill on a plain task, so the added text changes cost and not the work. The cause of non-activation is inferred, not shown (Assumption A9).

## Target users and proto-personas

No installed-population data exists. `.project-toolkit/architecture/ADR-072-jtbd-plugin-architecture.md:132` says "The installed population is therefore unknown", and `.project-toolkit/architecture/ADR-045-framework-extraction-via-plugin-marketplace.md:20` gives "~400 users" as a target, not a measurement. Each persona below is a hypothesis. Demographics and quotes are not set because no evidence for them exists. Role labels replace names on purpose.

| Persona (hypothesis) | Job | Evidence that exists | Evidence that is missing |
|---|---|---|---|
| A. Maintainer-operator | Review a change, answer review threads, push and open a PR with the gates run | One user, 404 sessions, 30 days: `Skill` tool calls by the model, `review` 120, `full-send` 107, `push-pr` 87, `ship` 69, `pr-comment-responder` 63, `autoplan` 35, `build` 1, `test` 2, `analyze` 0. `.project-toolkit/architecture/ADR-129-always-on-core-rule-admitted-by-eval.md:149` records the stance "unmeasured text does not enter the always-on set". | Whether the user prompt named the skill before the model called it, and which model served the call. Any second maintainer who works this way. |
| B. Plugin installer on a plain task | Fix a bug or make a change so the tests pass, without naming a skill | The benchmark is a proxy: 285 of 330 runs used a plain task prompt (2026-11-28). `.project-toolkit/architecture/ADR-130-plugin-skills-carry-always-on-preamble.md:29` records that the owner ruled out every fix that needs the user to act. | Any installer. Interactive use, other models and multi-turn sessions were not run. Model and mode of the real population are not known. |
| C. Eval-gating contributor | Show that a change to a skill, rule or description is not worse than baseline, at a stated sample size and spend | Records state the rules this person works under: `.project-toolkit/architecture/ADR-127-workflow-skills-are-script-drivers.md:142` ("gated change"), `.project-toolkit/architecture/ADR-057-prompt-behavioral-evaluation.md:431` ("are not compared" across a changed model or `claudeVersion`). | Any contributor other than the maintainer. The runner scripts for the benchmark are not in the repository, so a contributor cannot rerun the arms. |

Persona B carries the owner's bar. Persona A needs a guardrail or a plain statement that none exists. Persona C needs a gate that can fail.

## Strategic context

Why now: on 2026-11-29 the owner set the closure goal for the toolkit, and three measured verdicts (availability, activation, effectiveness at cost) failed it. The catalog thread has already started on availability.

Repository records that already decide part of this:

- `.project-toolkit/specs/SPEC-skill-catalog-listing-caps.md:118` ("I see a description for every shipped skill") and `:144` (REQ-6, measure the Claude Code listing budget): the availability workstream. Cited, not restated.
- `.project-toolkit/architecture/ADR-064-commands-to-skills-migration.md:320` ("does not need to reopen this ADR"): a per-skill change of model invocation needs no ADR reopen. No shipped skill sets `disable-model-invocation: true`.
- `.project-toolkit/architecture/ADR-078-autoplan-orchestrator-router-boundary.md:46` ("implicitly on any concrete request"): `autoplan` is meant to fire on a plain request. `:268` sets "End-to-end delivery quality" as its metric, measured by fixtures that score a plan, not delivered code.
- `.project-toolkit/architecture/ADR-129-always-on-core-rule-admitted-by-eval.md:189` ("It does not shorten skill descriptions"): a description change is a separate change with its own eval.
- `.project-toolkit/architecture/ADR-130-plugin-skills-carry-always-on-preamble.md:30` ("All plugin context must arrive through a skill"): constrains every activation channel. `:49` ("skills, not hooks") bears on a hook channel.
- `.project-toolkit/architecture/ADR-057-prompt-behavioral-evaluation.md:426` ("unscored and reduces n"), the noise-floor and monthly spend decisions in the same ADR: the nearest eval rules. They do not govern this gate on their own (section "Success metrics").
- `.project-toolkit/specs/SPEC-plugin-eval-migration.md:107` ("Do not rewrite the prompts to force a tool call"): an activation test may not force a call.
- `.project-toolkit/architecture/ADR-127-workflow-skills-are-script-drivers.md:142` ("gated change"): a skill rewrite needs its own eval.
- `.project-toolkit/architecture/ADR-072-jtbd-plugin-architecture.md:132`: no installed-population measurement exists.

## Solution overview

Four workstreams. Three are owned by this program. Availability is owned elsewhere.

| Workstream | Goal | Owning spec | Condition it feeds |
|---|---|---|---|
| 1. Availability | Every shipped skill lists with its description | `.project-toolkit/specs/SPEC-skill-catalog-listing-caps.md` (catalog thread; cite only) | Entry condition 1 of the re-evaluation |
| 2. Activation on plain tasks | The model starts a skill by itself on a plain task prompt, at a cost the bar accepts | `.project-toolkit/specs/SPEC-skill-activation-on-plain-tasks.md` | Entry condition 2 of the re-evaluation |
| 3. Passive context cost | Cut text that rides on every turn and buys no measured behavior, so R can reach the cost bound | `.project-toolkit/specs/SPEC-plugin-passive-context-cost.md` | Exit condition of Next: R inside the owner's bound |
| 4. Paired evaluation gate | A paired base-arm against toolkit-arm test that can fail, with a held-out slice and thresholds written before any score | `.project-toolkit/specs/SPEC-paired-ab-eval-gate.md` | The stage gate itself |

Terms. Base arm: Claude Code with no plugin. Toolkit arm: the same Claude Code with the plugin installed and nothing else changed. Plain task prompt: a prompt that states the task and names no skill. Activation: a `Skill` tool call that the model starts itself on a plain task prompt before its first edit. Tokens per task: input + output + cache creation + cache read tokens of one run. No repository record defines this metric, so this program defines it. Cost ratio R: median tokens per task of the toolkit arm divided by that of the base arm on the same tasks. Pass rate: resolved tasks divided by all tasks in the slice, for one run, and a failed run counts as not resolved.

Key risk: activation alone can raise cost. On another model, runs where skills fired took a median of 17 to 33 turns against 4 to 7 for the base arm on the same instances and did not resolve more tasks (2026-11-28). The confound is named: model, time window and skills all differ, and there is no base arm on that model, so this does not show what a fired skill does on Sonnet. Every toolkit arm already costs 2.02x or more before any skill fires. A forced-fire probe on Sonnet (a skill started by name against no skill start, same instances, same window) is the cheapest test of this risk, and the activation spec owns it. The probe never counts toward the activation result, because it forces the call.

## Success metrics

Primary metric pair (owner: "medians and spread for pass rate and tokens per task"):

| Metric | Definition | Statistic |
|---|---|---|
| Pass rate | Resolved tasks divided by all tasks in the slice, per run. A failed run stays in the denominator. | Median of the runs per arm; spread is the minimum and maximum |
| Tokens per task | Per run, the median over tasks of input + output + cache creation + cache read tokens. Cost ratio R is the toolkit arm over the base arm. | Median of the runs per arm; spread is the minimum and maximum |

Pass bar, in the owner's words: "higher pass rate at comparable cost, or equal pass rate at materially lower cost. Parity at 2x cost is a fail and gets reported as one."

Decision table (every threshold is a provisional default, owner sets):

| Pass-rate outcome | R at most 0.80 (materially lower) | R above 0.80, at most 1.25 (comparable) | R above 1.25, below 1.75 | R at least 1.75 |
|---|---|---|---|---|
| Higher: toolkit median above base median and run ranges do not overlap (provisional default, owner sets) | Pass | Pass | Fail: gain at non-comparable cost | Fail: gain at about 2x cost |
| Equal: observed medians identical (provisional default, owner sets) | Pass | Fail: no net improvement | Fail: no net improvement at higher cost | Fail: parity at about 2x cost, reported under that name |
| Lower: base median above toolkit median and ranges do not overlap (provisional default, owner sets) | Fail | Fail | Fail | Fail |
| Uncertain: medians differ and ranges overlap | Inconclusive | Inconclusive | Fail: no demonstrated gain | Fail: no demonstrated gain at about 2x cost |

The thresholds are R at most 1.25 for "comparable cost" and R at most 0.80 for "materially lower cost" (both provisional default, owner sets), 3 runs per arm (provisional default, owner sets), claude-sonnet-5-5 at high effort (provisional default, owner sets). The 1.75 edge that names a fail "about 2x" is the gate spec's proposal (provisional default, owner sets); it changes the name of a fail and not the verdict. `.project-toolkit/specs/SPEC-paired-ab-eval-gate.md` owns this table, and this PRD repeats it. Two cells are not settled by the owner's words: "higher" at R between 1.25 and 1.75, and "equal" at R between 0.80 and 1.25. The table grades both as Fail. The owner may reclassify them. Both entry conditions must be met before any verdict applies. A result that has an invalid cell after the allowed reruns is Inconclusive and gets no verdict.

Reading of the bar, not an owner decision: "one variable changed" means the toolkit arm is the plugin installed and nothing else. "Skills firing" means model-initiated activation on the same plain task prompts in both arms. "Materially lower" means lower than the base arm.

Secondary metrics (reported, no threshold unless the owner sets one):

- Activation rate: toolkit-arm runs served only by claude-sonnet-5-5 with at least one model-started `Skill` call before the first edit, divided by toolkit-arm runs served only by that model. Entry condition: at least 80 percent (provisional default, owner sets). A skill call by another model does not count.
- Turns per task, and cached context read per turn: both explain tokens per task.
- Listing coverage: skills with a description in the listing over skill entries, with listing characters. Defined by `.project-toolkit/specs/SPEC-skill-catalog-listing-caps.md`.

Guardrail metrics (cap not set, owner sets): failed-run share per arm, and the share of runs with any turn served by a model other than the requested one. A run with a foreign-model turn is invalid and leaves the median.

How this gate relates to ADR-057. The noise floor at `.project-toolkit/architecture/ADR-057-prompt-behavioral-evaluation.md:437` binds the keep decision of a hillclimb, not this gate. This gate borrows the formula only to state its detectable effect size. Three differences are owner inputs: ADR-057 leaves a timeout "unscored and reduces n" (`:426`) while the owner counts failed runs; ADR-057 uses the mean of per-case fractions while the owner asks for medians and spread; the plugin eval migration spec uses mean `costUsd` while the owner names tokens per task. ADR-057 also bars comparing runs across a changed `claudeVersion` (`.project-toolkit/architecture/ADR-057-prompt-behavioral-evaluation.md:431`), so the 2026-11-28 numbers are not the baseline for the re-evaluation. Both arms run again, interleaved, in one window.

Counter-metric for review and PR work. The bar scores bug fixes only, and the skills that run in home use are review and PR skills. What exists, searched in `evals/skills/review`, `evals/skills/push-pr`, `evals/skills/ship`, `evals/skills/pr-comment-responder`, `evals/code-review-catch-rate`, `evals/third-party-review-gap`, `evals/oneshot-vs-shipped`, `evals/durable-outcome-live`, `evals/comment-actionability` and `scripts/eval/eval-e2e-delivery.py` at `df26bfb752` (2026-11-29):

- 29 cases for the four skills (review 8, push-pr 4, ship 12, pr-comment-responder 5, `df26bfb752`, 2026-11-29). All 29 `prompt.md` files set `allowed_tools: ["Skill", "Read", "Glob", "Grep"]`, so the model has read-only tools and the case grades a stated-intent answer, not delivered work.
- `evals/code-review-catch-rate/README.md:39`: baseline "3/32 (9%, CI 3% to 24%)". The reviewer sees only a diff and a commit subject (`:21`), so it tests the agent text, not the plugin loaded in a session. At 32 entries the interval cannot show a small loss.
- `scripts/eval/eval-e2e-delivery.py` scores a plan, not delivered code (`.project-toolkit/architecture/ADR-078-autoplan-orchestrator-router-boundary.md:268` names it as the delivery metric).

What does not exist, in the paths searched above: an eval that scores the plugin's review, push or PR work as delivered work in a real tool session. Issue #7877 ("let the skill harness run arms with tools and a fixture workspace") touched the gap with read-only tools. Issue #8416 covers the edit and shell tools. Until a counter-metric runs, a pass on this bar is a pass on bug-fix tasks only, and the report must say so in its first paragraph. Whether a guardrail is required for a pass is an owner input.

## User stories and epic hypotheses

### Epic hypotheses

Epic 1, activation on plain tasks (spec: `.project-toolkit/specs/SPEC-skill-activation-on-plain-tasks.md`).
- If we deliver one model-readable activation signal through a channel the records allow, for a plugin installer on a plain task with edit tools and the plugin installed and nothing else, then the model will start a skill by itself at a cost the bar accepts.
- Validated if, in one stage-1 pass on a fixed list of instance ids (no calendar date set): activation in at least 80 percent of clean toolkit runs (provisional default, owner sets), R at most 1.25 for fired runs (provisional default, owner sets), and a resolved count not lower than the control.
- Kill: activation under the threshold on every channel the owner allows, or fired runs outside the cost bound with no gain in resolved count. Then stop, report a fail against the bar, and put the user-invoked path to the owner.

Epic 2, passive context cost (spec: `.project-toolkit/specs/SPEC-plugin-passive-context-cost.md`).
- If we measure where the passive context goes and cut the parts that buy no measured behavior, for the same installer before any skill fires, then median tokens per task on the toolkit arm will fall from R = 2.02 toward the owner's cost bound.
- Validated if one channel (listing, agent descriptions, hooks) accounts for most of the added cache creation ("most" not set, owner sets), and R on a cut tree is at most 1.25, or at most 0.80 with equal pass rate (both provisional default, owner sets).
- Kill: the removable share is too small to reach the bound. Then report the passive floor to the owner, who decides whether the bound moves, whether fewer parts ship by default, or whether the bar is out of reach. One run per arm shows a direction, not spread.

Epic 3, paired evaluation gate (spec: `.project-toolkit/specs/SPEC-paired-ab-eval-gate.md`).
- If we build a paired harness with interleaved arms, a held-out slice, a served-model check per message, failed runs counted and thresholds written before any score, for the owner who must decide on net improvement, then we will get a verdict that separates a real gain or loss from run-to-run spread.
- Validated if two sets of base-arm runs on the held-out slice have overlapping ranges and comparable cost, a deliberately worse arm (everything loaded, 3.22x on the 40 sampled instances, 2026-11-28) reads "fail" on cost, and the report states the detectable effect size. Two base runs already disagree on 4 of 45 instances.
- Kill: the base-against-base spread is too wide to detect the effect the owner cares about at an affordable run count. Then do not run the full evaluation, and report the detectable effect to the owner.

### User stories

Persona labels match the table above. Each scenario has one When and one Then. No story needed splitting.

**User Story 1: Plain-task activation**
- **Summary:** Start a relevant skill on a plain task so the plugin earns its context cost
- **As a** plugin installer on a plain task (Persona B)
- **I want to** type a task that names no skill and have the model start a relevant skill itself
- **so that** the text the plugin adds to every turn changes the work
- Scenario: model starts a skill on a plain task prompt
  - **Given** the toolkit arm with the plugin installed and nothing else changed
  - **and Given** a plain task prompt with edit tools available
  - **and Given** every turn served by claude-sonnet-5-5
  - **When** the run finishes
  - **Then** the transcript holds at least one model-started `Skill` call before the first edit in at least 80 percent of runs (provisional default, owner sets)

**User Story 2: Cost bound on a fired run**
- **Summary:** Keep a fired skill inside the cost bound
- **As a** plugin installer on a plain task (Persona B)
- **I want to** have a run that fires a skill cost no more than the cost bound
- **so that** a skill that fires does not turn parity into a 2x cost fail
- Scenario: fired runs stay inside the bound
  - **Given** a toolkit arm in which activation reached the entry threshold
  - **and Given** the same plain task prompts in the base arm, interleaved in one window
  - **When** R is computed from the medians of the runs
  - **Then** R is at most 1.25 (provisional default, owner sets)

**User Story 3: Lower passive cost**
- **Summary:** Show which channel adds the passive cost
- **As a** plugin installer on a plain task (Persona B)
- **I want to** see the plugin's passive context cost split by channel
- **so that** the cuts target text that buys no behavior
- Scenario: one channel is named as the largest
  - **Given** one run per arm: base, listing only, agents only, hooks only, all three
  - **and Given** the same 40-instance slice and one Claude Code version
  - **When** cache creation tokens and turns are tabulated
  - **Then** the table names the channel with the largest added cache creation

**User Story 4: Guarded review and PR work**
- **Summary:** State what protects review and PR work
- **As a** maintainer-operator (Persona A)
- **I want to** know whether the net-improvement result covers review and PR work
- **so that** I do not read a bug-fix pass as a pass for `review` or `push-pr`
- Scenario: the report states its scope
  - **Given** a report of the paired re-evaluation
  - **and Given** no counter-metric for review and PR work has run
  - **When** I read the first paragraph
  - **Then** it says the result covers bug-fix tasks only

**User Story 5: A gate that can fail**
- **Summary:** Prove the gate fails a known-bad arm
- **As an** eval-gating contributor (Persona C)
- **I want to** run base against base and base against a known-bad arm
- **so that** I know unchanged arms meet the reproducibility control and costly arms fail
- Scenario: controls give the expected verdicts
  - **Given** the paired harness with thresholds written before any score
  - **and Given** a held-out slice of instances not used to develop any fix
  - **When** I run the base arm against itself
  - **Then** their pass-rate ranges overlap and their cost ratio is comparable

**User Story 6: Failed runs counted**
- **Summary:** Count failed and foreign-model runs by rule
- **As an** eval-gating contributor (Persona C)
- **I want to** have every failed, timed-out and foreign-model run counted by a written rule
- **so that** a result cannot be argued after the fact
- Scenario: a foreign-model run is invalid, not dropped
  - **Given** a run with a turn served by a model other than the requested one
  - **and Given** the served model read from each message in the transcript
  - **When** the report is built
  - **Then** the run is listed in a separate invalid-run table and its cell is run again

## Roadmap

No calendar dates. Each stage has entry and exit criteria.

State at `26bcb3c068` (2026-11-29): the paired re-evaluation has not been run. Both entry conditions are not met. Availability: 67 of 104 descriptions list (measured at `26bcb3c068`, 2026-11-29). Activation: 0 Skill calls in 330 runs on the tree at `2bec8b73e2` (2026-11-28); not measured at `26bcb3c068`.

| Stage | Items | Entry criteria | Exit criteria |
|---|---|---|---|
| Now: make the test able to fail, test the key risk | Paired harness with base-against-base and known-bad controls and a served-model check; held-out slice defined; passive-cost decomposition; forced-fire probe and activation stage 1; thresholds registered | Owner has set or accepted the values in the owner inputs on cost thresholds, pass-rate thresholds, runs per arm and spend | Base against base has overlapping ranges and comparable cost and the known-bad arm reads "fail"; the decomposition names the channels that add cache creation; the probe result is recorded with the serving-model count; the activation share is recorded. If the activation kill criterion fires, go to the owner |
| Next: ship what the evidence supports | Passive cuts the decomposition supports (with the catalog thread); the activation channel that passed stage 1; a lighter path for a fired skill only if the probe shows a turn cost; the rules preamble follow-up for the 19 skills that do not yet carry it (`26bcb3c068`, 2026-11-29) | Now exit criteria met. Each skill rewrite that meets the gated-change definition in ADR-127 decision 7 carries its own eval | Activation on the held-out slice meets the owner's "skills fire" value; R is inside the owner's bound or the owner has restated the bound |
| Stage gate: paired re-evaluation | Base arm against toolkit arm, interleaved, runs per arm as set, held-out slice included, failed runs counted, medians and spread | Both entry conditions met: catalog shrink landed (all descriptions list) and activation fixed (skills firing in runs) | Verdict from the decision table: Pass, Fail (named), or Inconclusive. A fail is reported as a fail |
| Later | Other models and interactive sessions; a counter-metric for review and PR work or a statement that none exists; the user-invoked path for coding skills if epic 1 dies; a measure of the installed population | Stage gate verdict recorded | Not set; the owner sets scope |

## Out of scope

- Any requirement of `.project-toolkit/specs/SPEC-skill-catalog-listing-caps.md`. This program cites it and changes none of it.
- Raising the host listing budget with an environment variable, copying rules or templates into a user's home, and a `SessionStart` hook for rules. `.project-toolkit/architecture/ADR-130-plugin-skills-carry-always-on-preamble.md:30` ("All plugin context must arrive through a skill") rules out a fix that needs a user step.
- Rewriting eval prompts so the model calls a skill (`.project-toolkit/specs/SPEC-plugin-eval-migration.md:107`).
- Adding text to the always-on set without an eval (`.project-toolkit/architecture/ADR-129-always-on-core-rule-admitted-by-eval.md:149`).
- Editing any ADR. An ADR-057 amendment is the owner's decision.
- Other models, other effort levels and interactive sessions, until the Later stage.
- Claims about review, push or PR quality, until a counter-metric exists.

## Dependencies and risks

| Dependency or risk | Owner | Effect on this program |
|---|---|---|
| Catalog shrink and description diet land (spec above, issues #7779, #7801, epic #1944) | Catalog thread | Entry condition 1. It also changes the passive-cost baseline. |
| Issue #7885: plugin rules never load for plugin installs, tracks agents too | Not assigned | Next: the preamble follow-up for the 19 skills that do not yet carry it (`26bcb3c068`, 2026-11-29) |
| Issue #8416: the skill harness offers `Skill`, edit, and shell tools in a confined workspace. Issue #7877 added `Read`, `Glob`, `Grep`, and the fixture workspace | Harness built; no eval uses these tools yet | Now: activation case and paired harness |
| Issue #7646: record the transport block in every claude-cli runner | Not assigned | Now: the served-model record |
| Issue #7502: activation scenarios for uncovered rules and skills | Not assigned | Next: activation as a standing check |
| Runner scripts for the benchmark are not in the repository | Owner | A contributor cannot rerun the arms until they move in |
| Fired skills raise cost (17 to 33 turns against 4 to 7, confounded) | Eval owner, not assigned | Activation alone can turn a pass into a fail |
| Activation cannot be fixed within the channel rules | Owner | The user-invoked path becomes the decision |
| Spend above the monthly line in ADR-057 | Owner | The re-evaluation does not start until the spend input is answered |
| Detectable effect size larger than the gain the plugin gives | Eval owner, not assigned | An Inconclusive result, not a verdict |

## Owner inputs

This is the single list of decisions only the owner can make. The three specs refer to each by topic name. "Rec." is the drafting thread's recommendation, a reading and not a decision.

| ID | Topic | Question and options | Rec. and reason | Blocked until answered |
|---|---|---|---|---|
| OI-1 | Cost thresholds | What R sets "comparable", "materially lower" and the "about 2x" label? Options: 1.25, 0.80 and 1.75; other values | 1.25, 0.80 and 1.75. They give a bar that 2.02x clearly fails and that is testable at the proposed runs. | Decision table, stage gate, epic 2 kill rule |
| OI-2 | Reading of "materially lower" | Lower than the base arm, or lower than today's toolkit? | Base arm. It is the plain reading of "net improvement over the base model". | Rule 2 of the bar, the decision table |
| OI-3 | Pass-rate thresholds and rule | Values for "higher" and "equal"; range rule (the owner's "medians and spread") or the ADR-057 floor; a non-inferiority margin for "equal" or none | Range rule for gains/losses and identical medians for equal measured performance. Overlap with unequal medians is not equality; decide whether to require a non-inferiority confidence bound as well. | Decision table, detectable effect statement |
| OI-4 | Runs per arm and pins | Runs per arm, model, effort level, Claude Code version, context window | 3 runs, claude-sonnet-5-5, high effort. One version and window, recorded in every run, because ADR-057 bars comparison across `claudeVersion`. | Harness build, spend estimate |
| OI-5 | Decision unit and held-out slice | One held-out slice gates, or each slice gates, or the pooled set; who builds the held-out slice | One fresh held-out slice gates; the two used slices report as diagnostics. A fix tuned on the used slices cannot also gate on them. | Stage gate, harness build |
| OI-6 | "Skills fire" value | The activation rate that counts as "activation fixed" | 80 percent of clean toolkit runs. | Entry condition 2, epic 1 |
| OI-7 | Failed-run rule versus ADR-057 | Count failed and timed-out runs as not resolved (the owner direction) or reduce n (ADR-057:426); invalid-run cap, reruns allowed, run extension for an Inconclusive result; whether an ADR-057 amendment is wanted | Follow the owner direction for this gate. Foreign-model runs are invalid and rerun. Cap and extension: decide before the first run. | Harness rules, report format |
| OI-8 | Cost unit | Tokens per task, dollars, or both | Tokens per task as the verdict unit, with dollars reported next to it, because cache reads dominate the token sum and the two ratios differ. | Decision table |
| OI-9 | Evaluation spend | Does the "$50 per month, reassess" line cover this evaluation: raise it, grant a one-time exception, reduce the slice, or rule it out of scope | Grant a one-time exception sized after the harness controls give a per-run price. The $260 exception in `.project-toolkit/architecture/ADR-057-prompt-behavioral-evaluation.md:447` covers migration passes only. | Start of the stage gate |
| OI-10 | Review and PR guardrail | Is a guardrail required for a pass; if yes, which and what loss breaches it; or state that none exists | State that none exists now and label a pass as bug-fix only. Build a guardrail in the Later stage on the fixture-workspace work (#7877) and the edit and shell tools (#8416). | Scope sentence of the report |
| OI-11 | Hook channel | May the shipped `UserPromptSubmit` hook carry a one-line activation hint? | Decide after the description channel is tried. ADR-130 records a preference for skills over hooks for rules, not for a one-line hint. | Activation channels beyond descriptions |
| OI-12 | Passive-context budget | A budget in tokens per turn or as R at equal outcome | R at most 1.25, the same as OI-1, so there is one cost bound. | Epic 2 kill rule |
| OI-13 | Model-invocation opt-outs | Which skills may set `disable-model-invocation: true` (with the catalog thread) | None until the decomposition shows the gain; home use shows the top skills are model-initiated. | Opt-out items in Next |
| OI-14 | User-invoked path | If activation cannot be fixed, may coding skills become user-invoked, and is that an ADR-078 change | Decide only if the epic 1 kill rule fires. It changes the claim at ADR-078:46. | Later stage |
| OI-15 | Eval assets and owners | Move the runner scripts and the benchmark evidence into the repository; name owners for the harness, the activation probe and the decomposition | Move them in with the harness work, so a contributor can rerun the arms. | Harness build, reruns by others |
| OI-16 | Target installer | Which models, interactive or headless, alone or in an organizational rollout | Sonnet-class, headless, as measured, until a population measure exists. | Scope of Later stage |

## Assumptions

Each assumption has an owner and a test.

1. A1. A plain bug-fix task is a fair stand-in for what an installer types. Owner: Richard. Test: an installer interview or a usage sample (none exists).
2. A2. The benchmark's Sonnet, headless, single-prompt setup predicts what a real installer sees. Owner: Richard. Test: an interactive run on the held-out slice, Later stage.
3. A3. The 40-instance "toolkit as shipped" arm stands for a plain install. Owner: drafting thread. Test: the paired re-evaluation itself; the 45-instance slice has no such arm.
4. A4. The cost rise is passive context on every turn, not extra work. Evidence: median turns 7 to 9 on the Sonnet arms of the 45-instance slice (2026-11-28). Test: the passive-cost decomposition.
5. A5. The spread of 4 of 45 instances between two base runs (2026-11-28) holds on every slice and with skills firing. Test: a second base run on the 40-instance slice and a third on the 45-instance slice, before any toolkit run.
6. A6. Runs are independent, so spread falls as runs per arm rise. Test: the base-against-base control.
7. A7. Interleaved arms keep every turn on the requested model. One window failed on 2026-11-28. Test: count foreign-model turns in a smoke run.
8. A8. A fresh held-out slice of easier instances leaves enough headroom for a "higher" result. The base arm resolved 34 of 40 (2026-11-28). Test: size the slice and check the detectable effect before the run.
9. A9. Non-activation is the model's choice and not a harness effect. Owner: drafting thread. Test: the forced-fire probe and an oracle prompt that names a skill.
10. A10. One user's 404 sessions show which skills matter. Owner: Richard. Test: log whether the user prompt named the skill before the model called it, and which model served the call (open points for the drafting thread, not owner inputs).
11. A11. The host drops an opted-out skill from the listing. Not verified. Owner: catalog thread. Test: one listing read.
12. A12. The listing cap of about 30,000 characters holds on later Claude Code versions and with other plugins. Owner: catalog thread (REQ-6). Test: the listing check before each run.

## Product-management process record

| Skill | Applied | What it produced |
|---|---|---|
| problem-statement | Yes | The problem statement and the one-variable baseline |
| proto-persona | Yes | Three personas, each a hypothesis with evidence that exists and missing |
| jobs-to-be-done | Yes | Jobs the benchmark measures and does not measure; the problem statement and risk register retain the key pains |
| derisk-measurement-advisor | Yes | Risk register: spread from one base pair, cost bar reach, benchmark scope, serving model |
| launch-metrics | Yes (parts) | Metric set, definitions, sources and baselines; the 30, 90 and 180-day reviews do not apply |
| assumption-mapping | Yes | The assumption inventory in Assumptions, with owners and tests |
| opportunity-solution-tree | Yes | Five candidate opportunities and the key risk, folded into Solution overview |
| epic-hypothesis | Yes | The three epic hypotheses |
| prioritization-advisor | Yes | ICE chosen for framing because Reach is unknown; the retained order follows dependencies, with no numerical ICE scores |
| roadmap-planning | Yes | Now, Next, Later and the stage gate, with dependencies |
| prd-development | Yes | This document |
| user-story | Yes | Six stories in the Mike Cohn plus Gherkin format |
| user-story-splitting | Yes (check) | Each story was checked for a second When or Then; none needed splitting |

Skill families not applied, because they do not fit an open-source developer tool with no price and no market launch: market sizing (TAM, SAM, SOM), pricing and packaging, competitive analysis, go-to-market and positioning, end-of-life, and career and role skills.

prd-development self-assessment:
- From evidence: the problem statement, the baseline, the metric definitions, the dependencies and the record citations.
- From assumption: personas B and C behavior, the provisional defaults, the stories' thresholds and the epic kill rules.
- Not set: every owner input value and any installer quote.
