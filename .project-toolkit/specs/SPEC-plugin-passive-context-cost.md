# Bound the passive context cost of the project-toolkit plugin

Status: Draft, 2026-11-29. Owner: Richard.
Scope: the context the `project-toolkit` plugin adds to a Claude Code session before any skill is called: skill listing, agent descriptions, hook output, tool definitions, plugin system text. The cost of a fired skill is measured apart (REQ-6).
Evidence of record: `evals/reports/swe-bench-verified-toolkit-ab-2026-11-29.md`.
Related: Refs #7914. `.project-toolkit/specs/PRD-toolkit-net-improvement-over-base-model.md`, `.project-toolkit/specs/SPEC-skill-catalog-listing-caps.md`, `.project-toolkit/specs/SPEC-skill-activation-on-plain-tasks.md`, `.project-toolkit/specs/SPEC-paired-ab-eval-gate.md`.

## Direction of record

The owner wrote on 2026-11-29: "Pass bar: higher pass rate at comparable cost, or equal pass rate at materially lower cost. Parity at 2x cost is a fail and gets reported as one."

Earlier standing rules still hold: no broad compression without evals; evals are the gate.

## Problem

One variable changed: the plugin installed, nothing else. On 40 sampled tasks, claude-sonnet-5-5, Claude Code 2.1.332, headless, one run per arm, source `src/claude` at 2bec8b73e2 (2026-11-28):

| Measured | Base arm | Toolkit arm | Ratio |
|---|---|---|---|
| Resolved, of 40 | 34 | 34 | 1.00 |
| Median tokens per task | 86,930 | 175,410 | 2.02 (R) |
| Median cache creation tokens per run | 10,020 | 23,036 | 2.30 |
| Mean cache read per turn | about 17k | about 28k | about 1.65 |
| Median turns | 4 | 5.5 | 1.38 |

Every row is from 2bec8b73e2 (2026-11-28). The per-turn and turn rows are rounded means and medians from the evidence report. Cost is not measured on `df26bfb752 (2026-11-29)`.

On the 45 hard tasks the toolkit arms had rule files copied in by hand. They are "toolkit with rules copied in", not one-variable arms. Mean cache read per turn there was 23k tokens for the base arm and 46k to 55k with toolkit and rules, and median turns stayed at 7 to 9.

MEASURED: no skill fired in the 40-task toolkit arm, and the resolved count is equal. INFERRED, by the evidence report: the added cost is passive context carried on every turn, not extra work. This spec weakens that on the 40 tasks: median turns rose from 4 to 5.5, and 1.375 alone is above 1.25. Passive context per turn and turn count both contribute. The split is not measured.

NOT KNOWN: which component carries how many tokens. Candidates are the skill listing, the 29 agent descriptions, tool definitions, hook output, and plugin system text. No measurement of that split exists in this repository. The 13,016-token gap in median cache creation (23,036 minus 10,020) is a per-run figure, not the size of the passive block: a prefix that an earlier run cached arrives as cache read, so creation alone can under-read. Attribution is the first requirement (REQ-1).

Sizes in this checkout at `df26bfb752 (2026-11-29)`, each with its command:

| Item | Size | Command |
|---|---|---|
| `description:` lines of the 29 agents in `src/claude/agents/` at `df26bfb752` (2026-11-29) | 9,932 bytes | `grep -h '^description:' src/claude/agents/*.md \| wc -c` |
| Always-on preamble partial | 2,985 bytes | `wc -c templates/skills/partials/always-on-preamble.mustache` |
| Shipped skills carrying the preamble | 85 of 104 | `grep -l -F "**Always-on rules.** Follow these" src/claude/skills/*/SKILL.md \| wc -l` |
| Description chars, `src/claude/skills` | 31,660 chars | `uv run python scripts/skill_description_budget.py --budget-file scripts/skill_description_budget.json` |
| ListingChars, `src/claude/skills` (Copilot entry formula) | 42,822 chars | same command |

The 42,822 figure uses the Copilot entry cost of 93 characters of markup per skill. It is not the Claude Code listing. The preamble rendered size is not measured. The agent figure counts the key and newline of each line.

## Step 0 First Principles

### Q1 Demand Reality

Richard, owner, 2026-11-29: "Parity at 2x cost is a fail and gets reported as one." The toolkit arm measures R = 2.02 on equal resolved count. That is the failure the owner named.

### Q2 Status Quo

1. A user installs the plugin and starts a Claude Code session on a plain task.
2. Before any skill is called, the host loads the skill listing, the agent descriptions, and the hook registrations.
3. Each turn re-reads that context from cache. The report measures the median task at 2.02 times base tokens.
4. The model resolves the same number of tasks. The user pays about twice for the same result.
5. No budget, no per-component measurement, and no gate on this cost exist.

Reframing: considered. Cost per resolved task is the same as R when resolved counts are equal (34 and 34). This spec uses R because the owner's bar names cost and pass rate apart.

### Q3 Desperate Specificity

The 40-task toolkit arm of the A/B run. Median 175,410 tokens against 86,930, and no skill fired in any run.

### Q4 Narrowest Wedge

One ablation table of first-turn tokens and per-turn cache read per component on the 40 tasks. About 4 arms, one run each. This gives a direction, not a claim (REQ-1).

### Q5 Observation

The report rows above (2bec8b73e2, 2026-11-28). The routing eval measured the listing cap on 2026-11-26: with the cap lifted, shorter descriptions saved 4,694 first-turn tokens in that workspace (`evals/reports/skill-description-routing-2026-11-26.md:164`). Under the default cap the same change saved about no tokens (`evals/reports/skill-description-routing-2026-11-26.md:162`), because the listing fills to the cap either way.

### Q6 Future-fit

At 10 times the skills or agents, passive cost scales with the catalog unless a gate binds the total. A gate on total passive tokens per turn survives catalog growth. A gate on description characters alone does not (see Prior Art).

## Prior Art and Constraints

Search on 2026-11-29: `grep -r -l -i -E "passive context|passive cost|first-turn"` over `.project-toolkit/specs`, `.project-toolkit/analysis`, `.project-toolkit/architecture`. The search lists file names only; no hit was opened except the records in the table below. The records below do not measure the per-component split of plugin passive tokens.

| Record | Decision |
|---|---|
| `.project-toolkit/specs/SPEC-skill-catalog-listing-caps.md` | Owns listing size, fewer skills, and shorter descriptions. This spec cites it and changes none of its requirements. |
| `.project-toolkit/architecture/ADR-129-always-on-core-rule-admitted-by-eval.md:149` | "Outside a named exception, unmeasured text does not enter the always-on set on". REQ-1 is the measurement that rule asks for. |
| `.project-toolkit/architecture/ADR-129-always-on-core-rule-admitted-by-eval.md:189` | "It does not shorten skill descriptions." A description change needs its own eval. |
| `.project-toolkit/architecture/ADR-130-plugin-skills-carry-always-on-preamble.md:251` | "A session that calls no skill gets no rules." The preamble is a fired-skill cost, not passive cost. |
| `.project-toolkit/architecture/ADR-130-plugin-skills-carry-always-on-preamble.md:105` | "The partial is at most 3,000 bytes." The partial held 2,985 bytes. Its cost is loaded when a skill is called. |
| `.project-toolkit/architecture/ADR-064-commands-to-skills-migration.md:309` | "all 21 converted skills are" model-invocable. A per-skill revisit needs no ADR reopen. No shipped skill sets `disable-model-invocation: true` at `df26bfb752 (2026-11-29)`. |
| `evals/reports/skill-description-routing-2026-11-26.md` | Description ratchet origin. Under the default cap it saved about no tokens. |
| `.serena/memories/decisions/decision-always-loaded-files-added-one-accepted-task-at-nearly-double-the-cost.md` | Historical control ablation, 2026-09-28: 10 of 15 accepted with files, 9 of 15 without; $0.244 vs $0.129 per accepted run. One run gap, no noise bound. Not evidence for the current plugin. |
| `.project-toolkit/architecture/ADR-057-prompt-behavioral-evaluation.md` | Noise floor for a hillclimb keep decision. It does not yet govern this gate (see Integrations). |

Existing checks, and what each covers at `b79eebd5f4` (2026-11-29):

| Check | Covers | Does not cover |
|---|---|---|
| `scripts/skill_description_budget.py` with `scripts/skill_description_budget.json` | Description chars and ListingChars (Copilot formula) per skill tree; per-description cap and measured Claude Code listing fit (report or enforce) | Agent descriptions, hooks, tool definitions, measured tokens |
| `scripts/validation/passive_context_budget.py` | Token budgets for repository `AGENTS.md`, `CLAUDE.md`, `.claude/CLAUDE.md` | Anything the plugin ships |
| `scripts/validation/instruction_budget.py` | Per-language always-on instruction bytes, including skills whose description declares unconditional loading | Plugin listing, agent descriptions, hook output, tool definitions |
| `scripts/validation/instruction_bytes.py`, `scripts/validation/skill_size.py` | Authored instruction bytes per fixture; `SKILL.md` size | Plugin passive tokens before a skill call |

Search scope for the table: file headers of the listed scripts and the workflow names in `.github/workflows/`. A claim that no other check covers agents or hooks is limited to that scope.

## User stories

1. As a plugin user, I pay at most the owner's cost bound for the same resolved tasks, so that installing the plugin does not double my bill.
2. As the owner, I get a per-component table of passive tokens, so that I choose which cut to approve on evidence.
3. As a maintainer, a gate fails when a change raises passive context above the bound, so that the cost does not creep back.
4. As an evaluator, the cost of a fired skill is reported apart from passive cost, so that a skill that helps is not charged to the listing.

## Ontology

| Name | Meaning |
|---|---|
| Passive context | Tokens the plugin adds to a turn when no skill has been called |
| Component | One source of passive context: skill listing, agent descriptions, tool definitions, hook output, plugin system text |
| Ablation arm | A toolkit arm with exactly one Component removed |
| Tokens per task | Input + output + cache creation + cache read of one run |
| Cost ratio R | Median tokens per task, Toolkit arm over Base arm, same tasks |
| Allowance A | (R_max minus 1) times the Base arm median tokens per task |
| Fired-skill cost | Tokens a called skill adds: its body, the preamble, extra turns |

Decision rule: a Component cut merges only with an ablation table that shows the saving and a routing or pass-rate check that shows no harm (ADR-129:189).

## Requirements

REQ-1. Attribute. Measure the added passive context per Component by ablation on the 40 tasks. Arms: Base, Toolkit, and one arm per removed Component. Per arm record first-turn input, cache creation, cache read, per-turn cache read, turns, CLI version, served model, cap setting, and the checkout the run started in. Method: REQ-2.
REQ-2. Method. A second person must be able to repeat REQ-1. Run outside the repository that publishes the plugin: `hooks.json` says "the dispatcher exits immediately" inside a publishing checkout, so a run there drops hook cost. Remove one Component per arm by file change (listing: name-only or empty skills tree; agents: empty agents directory; hooks: empty hooks file). Run each arm in a fresh cache. Report cache creation and cache read separately, never creation alone.
REQ-3. Budget. State the per-turn and per-task bound that follows from the pass bar. Formula and values are in "Budget arithmetic". Every threshold is "provisional default, owner sets".
REQ-4. Gate. Add a check that fails a change that raises measured passive tokens per turn above the bound. It runs on pull requests that touch `src/claude/skills`, `src/claude/agents`, `src/claude/hooks`, or the plugin manifest. It reads the REQ-1 table, not description characters. The candidate measurement matches the candidate plugin tree hash, host version, task slice and registered method. A missing or stale candidate measurement leaves the gate unproved and blocks the change.
REQ-5. Relation to existing gates. The new check does not replace `skill_description_budget.py`. That ratchet bounds characters per tree. It does not bound tokens per turn: under the default cap the listing fills to the cap either way (`evals/reports/skill-description-routing-2026-11-26.md:162`). Both run.
REQ-6. Fired-skill cost. Measure the cost of a fired skill apart from passive cost: body size, the 2,985-byte preamble, extra turns, and the tokens of the turns after the call. ADR-130 loads rules only on a skill call, so this cost is zero in a run with no call and is not charged to the passive bound.
REQ-7. Levers. Evaluate each lever in "Candidate levers" with the REQ-1 method. Choose none here unless a record already chooses it.
REQ-8. Opt-out measurement. Before any lever relies on it, measure whether a skill opted out of model invocation drops its description from context on each supported host. Record host and version.
REQ-9. No-harm check. Every cut that merges carries a routing or pass-rate check at the cut's size. A cost cut that lowers activation or pass rate does not merge.
REQ-10. Report. Each REQ-1 run records models, task count, runs per arm, token totals by part, and cost in tokens. Dollars appear only from the evidence report or a sourced table.

## Budget arithmetic

Inputs, from the table in Problem: base median tokens per task M_base = 86,930 on 40 tasks (2bec8b73e2, 2026-11-28). Bound R_max = 1.25 (provisional default, owner sets).

Per-task allowance: A = (R_max minus 1) times M_base = 0.25 times 86,930 = 21,732 tokens (rounded down) above the Base arm median.

Today's added tokens: 175,410 minus 86,930 = 88,480. To meet R_max the plugin must remove 88,480 minus 21,732 = 66,748 tokens per median task, about 75 percent of the added cost.

Per-turn bound. Model a run as T turns each reading context C. Then tokens per task are about T times C, and

R is about (T_toolkit / T_base) times (1 plus P / C_base)

where P is passive tokens added per turn and C_base is the Base arm context per turn. INFERRED from rounded means: C_base is about 17,000 tokens. With equal turns, R at most 1.25 needs P at most 0.25 times 17,000 = 4,250 tokens per turn (provisional default, owner sets). Measured P is about 28,000 minus 17,000 = 11,000, about 2.6 times that bound. Turns also rose: 5.5 divided by 4 is 1.375, above 1.25 by itself, so the bound needs both terms to move. The product of the two ratios (1.65 times 1.375 = 2.27) is above the measured 2.02. The gap is the mean-against-median mismatch: INFERRED, not measured.

Skill fires and adds turns. A fired skill is charged to REQ-6, not to P. Each extra turn costs about C_base plus P. With P at zero, the allowance A covers about 21,732 / 17,000 = 1.3 extra base-size turns. The count of extra turns the allowance covers is

N_extra = floor((A minus T_base times P) / (C_base plus P))

Here T_base times P covers existing turns; the divisor covers passive context on each extra turn exactly once. A negative numerator means the passive cost on existing turns already exceeds the allowance. Every token of P above zero removes allowance from fired-skill turns. Runs with a skill firing on another model took a median of 17 to 33 turns against 4 to 7 for the base arm on the same instances (evidence report, 2026-11-28). That is not Sonnet and not isolated. If skills fire often, R_max of 1.25 may need a different bound for runs with a call. Owner input: the bound for runs with a call.

## Acceptance criteria

1. WHEN REQ-1 completes THEN the report SHALL give, for each Component, first-turn tokens and per-turn cache read, with creation and read reported apart.
2. WHEN a second person follows REQ-2 on the same checkout and tasks THEN the per-Component first-turn token counts SHALL agree within the A/A spread recorded in the same report.
3. WHEN the per-Component table exists THEN this spec SHALL state each Component's share of the added tokens, or state that the table is a direction because each arm ran once.
4. WHEN the owner sets R_max THEN the spec SHALL record A = (R_max minus 1) times M_base and the per-turn bound P_max, each with the M_base commit and date.
5. WHEN a change raises measured passive tokens per turn above P_max, or the candidate lacks current evidence matching its tree hash and registration, THEN the REQ-4 check SHALL exit non-zero.
6. WHEN a change touches only files outside `src/claude/skills`, `src/claude/agents`, `src/claude/hooks`, and the manifest THEN the REQ-4 check SHALL not run.
7. WHEN `skill_description_budget.py` and the REQ-4 check disagree THEN both results SHALL be reported and neither SHALL waive the other.
8. WHEN a skill is called in a run THEN the report SHALL list its body, preamble, and extra-turn tokens apart from the passive tokens.
9. WHEN a session calls no skill THEN the preamble tokens SHALL be zero in that run's report.
10. WHEN a lever depends on opting a skill out of model invocation THEN REQ-8 SHALL have recorded the host, version, and whether the description left context.
11. WHEN a cut merges THEN a routing or pass-rate check at the registered sample size SHALL show no harm detected, and the report SHALL say it shows no harm detected at that size.
12. WHEN a report gives a cost THEN it SHALL state whether the unit is tokens or dollars.

## Data model

- Component: identity is (name, commit). Invariant: one measured token count per host version.
- AblationArm: identity is (Component removed, commit, host version). Invariant: one Component differs from the Toolkit arm.
- PassiveTable: identity is its report path. Fields: candidate plugin tree hash, host version, registration identity, per-arm first-turn input, cache creation, cache read, per-turn cache read, turns, served model.
- Bound: identity is (R_max, M_base commit). Invariant: carries "provisional default, owner sets" until the owner sets it.

## Integrations

- Claude Code CLI, headless. Failure mode: the served model differs from the requested model; discard and rerun, as the evidence report does.
- Hub log (`hub-logs` skill): read-only token totals. Never copy raw prompt text into the repo.
- Existing workflow `.github/workflows/skill-passive-compliance.yml`: runs the description ratchet. The REQ-4 check is a separate step or workflow; it does not edit the ratchet file.
- ADR-057 noise floor: its 2026-11-28 amendment says the floor binds a hillclimb keep decision. This gate does not claim it already governs here. The relation of the floor to this gate is an owner input (see Open questions).
- Where REQ-4 runs: not set. The measurement needs live model runs, which a pull request check may not run each time. Option: store the baseline and the candidate PassiveTable, checked by a script and refreshed by a manual run. Never use a past table as evidence for a candidate with a different plugin tree hash. Owner: implementing thread.

## Failure modes

- Cost is cut and activation or pass rate falls. Mitigation: REQ-9 and criterion 11. A cut that fails its check does not merge.
- A cut helps one host and not another. The listing budget differs by host (`.project-toolkit/specs/SPEC-skill-catalog-listing-caps.md`). Mitigation: REQ-1 records host and version; a gate value is per host.
- Cache pricing changes the dollar ratio while the token ratio stays. This spec gates on tokens per task, because the owner's bar and the evidence report use it, and because tokens do not move with a price list. Dollars are a second ratio and may differ: cache read and cache creation tokens are priced apart. Owner input: whether the bar is read in tokens or dollars.
- One run per arm hides spread. Mitigation: REQ-1 reports a direction until an A/A pair sets the spread.
- The 2bec8b73e2 source differs from `df26bfb752`. The always-on rules were cut after the measured tree (ADR-129). Mitigation: REQ-1 re-measures on the current tree.
- Ablation by file removal may change the host's behavior beyond context size. Mitigation: record the first-turn tokens, and note any behavior difference.
- A hook run inside the publishing checkout exits at once and hides hook cost. Mitigation: REQ-2 runs outside it.

## Security

No new secret or input surface. A change that removes a hook or an agent that guards behavior (for example a security agent) needs the security agent's review before the cut merges. Eval transcripts hold prompts: counts only outside the owner's machines.

## Observability

Proof metric: median tokens per task, Toolkit arm over Base arm, on the 40 tasks. Baseline 2.02 at 2bec8b73e2 (2026-11-28). Target: R_max, provisional default 1.25, owner sets.
Secondary: first-turn tokens per Component, per-turn cache read, median turns.

## Candidate levers

None is chosen here. Each lever lists the record that permits or limits it.

| Lever | Record | Constraint |
|---|---|---|
| Fewer skills in the listing, shorter descriptions | `.project-toolkit/specs/SPEC-skill-catalog-listing-caps.md` owns it | Cited, not restated. More listed descriptions help availability and raise passive cost: the "everything loaded" arm cost more than the toolkit arm in the evidence report. |
| Fewer or shorter agent descriptions | No record read for agents | 29 agents, 9,932 bytes at `df26bfb752 (2026-11-29)`. Which agents ship by default is an owner input. |
| Skill bodies and the preamble | ADR-130 | Loaded on a skill call, so a fired-skill lever (REQ-6), not a passive one. |
| Opt skills out of model invocation (`disable-model-invocation`) | `.project-toolkit/architecture/ADR-064-commands-to-skills-migration.md:309` records "all 21 converted skills are" model-invocable and permits a per-skill revisit | The host may drop the description from context. That is a host behavior and must be measured first (REQ-8). A skill opted out loses model activation. |
| Name-only listing entries (`skillOverrides`) | Catalog spec cites the docs | Helps Claude Code users who set it. A plugin cannot set a consumer's settings. |
| Hook output and registration | `src/claude/hooks/hooks.json` | Two hooks register: `UserPromptSubmit` and `Stop`. Their added tokens are not measured. |

## Out of scope

- Changing the catalog cut or listing gate. See `.project-toolkit/specs/SPEC-skill-catalog-listing-caps.md`.
- Skill activation. See `.project-toolkit/specs/SPEC-skill-activation-on-plain-tasks.md`.
- The paired A/B gate and its run counts. See `.project-toolkit/specs/SPEC-paired-ab-eval-gate.md`.
- Host-side caching or pricing, which this repository does not control.
- Claude Code built-in skills, which take part of the host listing and cannot be changed here.

## Later stage

- A gate per host other than Claude Code. Owner: Richard. Measure after Claude Code.
- Re-measure on a catalog cut once the catalog spec lands. Owner: implementing thread.
- Dollar-based gate, if the owner sets the bar in dollars. Owner: Richard.

## Open questions

The owner answers these. Each is listed under "Owner inputs" in `PRD-toolkit-net-improvement-over-base-model.md`, by topic.

1. Cost thresholds: R_max (provisional default 1.25) and the bound for runs where a skill fires. Owner: Richard.
2. Tokens or dollars as the unit of the bar. Owner: Richard.
3. Whether "materially lower cost" means lower than the Base arm or lower than today's toolkit. Owner: Richard.
4. Which agents ship by default. Owner: Richard.
5. The ADR-057 difference on timeouts and the noise floor for this gate (an ADR-057 amendment is the owner's decision). Owner: Richard.
6. Where REQ-4 runs, given its need for live runs. Owner: implementing thread.

## CVA summary

Common: every Component adds tokens to every turn, and every cut needs the same ablation and no-harm check.
Varies: the Component, the host listing rule, and whether the cost is passive or fired.
Relationship: one PassiveTable serves every lever. The bound is set once and checked per Component.

## Buy-vs-build decision

Context, not core: the catalog size is a property of this repository.
Alternatives: (a) rely on host caching, rejected because the measured ratio already includes it; (b) a consumer setting, rejected because this repository cannot set a consumer's environment; (c) extend the existing ratchet to tokens, rejected because the ratchet counts characters and cannot see agents or hooks.
Recommendation: build. The ablation arms and the check live in this repository.

## Complexity classification

Engineering tier 3: measurement plus one gate, no breaking change by itself. Problem domain: Complicated (measurable by ablation). Methodology: registered arms, thresholds set before scores.
ADR cross-reference: an ADR is required when the gate becomes enforcing, because it adds a rules gate. The implementing thread drafts it with `adr-generator` and runs `adr-review`.

## Spec process record

- Step 0: passed on 2026-11-29. Q1 carries the owner's quote; Q3 and Q5 carry measured rows.
- Step 0.5: one bounded search ran on 2026-11-29 (Prior Art). Hindsight was not searched.
- PM skills used in the program discovery and drafting; this spec uses the formats from: `user-story`, `user-story-splitting`, `epic-hypothesis`. The Mike Cohn story format shaped the user stories. The if/then hypothesis shape shaped the Problem and Observability sections.
- Repo skills and records that shaped the spec: `spec` format (exemplar `.project-toolkit/specs/SPEC-skill-catalog-listing-caps.md`), `cva-analysis` (CVA summary), `buy-vs-build-framework`.
- Not run: `requirements-interview`, `threat-modeling`, `slo-designer`, `pre-mortem`, critic review. The implementing thread runs a critic pass before `/plan`.
