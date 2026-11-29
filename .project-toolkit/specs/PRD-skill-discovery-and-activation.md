# PRD: Skill discovery and activation under host listing budgets

| Field | Value |
|---|---|
| Status | Draft |
| Created | 2026-11-29 |
| Author | Richard Murillo, drafted with AI assistance |
| Tracking Issue | None filed. Related: #7779, #7801, #7871, #7887, epic #1944 |
| Extends | `SPEC-skill-catalog-listing-caps.md` (availability). This PRD adds activation, composition, voice, outcomes, and cost |
| Children | `PRD-natural-language-composition-and-voice.md`, `PRD-skill-activation-measurement.md` |
| Evidence companion | `.project-toolkit/analysis/skill-discovery-activation-discovery-2026-11-29.md` |

Evidence labels: VERIFIED (observed), REPORTED (stated by another session, not re-verified), INFERRED (derived), ASSUMPTION (no evidence yet). Gap tags inline: `ASSUMPTION:` and `OPEN QUESTION:`. Tree numbers are measured at `df26bfb752` (2026-11-29). Other numbers carry their own date.

## 1. Executive summary

`project-toolkit` ships about 100 skills to Claude Code and Copilot CLI. Each host shows a skill's description to the model only while the skill list fits a budget. This repo's list is about three times the Copilot budget. The existing spec covers that fit problem. It does not cover what the owner asked for on 2026-11-28: a person says what they need in plain words, typed or dictated, without knowing skill names, and the right skill or skills activate and improve the outcome at an acceptable token cost.

This PRD records the durable requirements (R-A to R-I), defines success on a four-rung ladder (availability, activation, effectiveness, efficiency), presents the structural options with their numbers, and orders eight epics. It chooses no architecture. Three decisions stay with the owner: the structure direction, which skills ship to Copilot, and any host budget raise.

## 2. Problem statement

**Who.** The owner, Richard Murillo, maintainer and heaviest user. No other user was heard. ASSUMPTION: plugin consumers and unattended agent sessions share the need.

**What.** A user who speaks or types a plain request, without knowing skill names, cannot rely on the right skill or skills activating. The host shows only part of the catalog inside a shared budget, and the repo has no measure of whether skills fire on realistic requests.

**Why it hurts.**
- A request can run with no skill, or with one of two needed skills. An unattended session has no person to retype a name.
- Every listed skill costs context in every session. The owner reports about 400M tokens an hour and quota limits on several subscriptions (2026-11-25).
- A fit-only fix can pass its gate and still fail the user. See the conflict below.

**The evidence conflict this PRD exists to resolve.**
- VERIFIED: with every description shown, single-skill routing is correct on 0.947 (`claude-sonnet-5-5`) and 0.962 (`claude-opus-5-5`) of 340 queries (`evals/reports/skill-description-routing-2026-11-26.md`).
- REPORTED, a separate session on 2026-11-28, no committed record in this repository as of 2026-11-29: on 45 agent tasks a skill activated on 1 of 45 with 67 of 104 descriptions visible, and on 2 of 45 with 104 of 104 visible.
- Both cannot describe the same thing. Either the 45 tasks needed no skill, or a model that routes well on skill-shaped queries does not reach for a skill during real work. Nobody has labeled the 45 tasks. That label is the cheapest step that separates the two readings.

**Other evidence.**
- VERIFIED at `df26bfb752` (2026-11-29): the shipped Copilot tree needs 42,419 listing chars for 103 skills against a budget of about 15,000 chars (lower bound VERIFIED, upper bound INFERRED).
- VERIFIED, 2026-11-28: the owner's Claude Code session logged `Skill listing over budget: 334 skills, 133113 chars > 30000 budget`. This repo's skills are a minority of that list.
- VERIFIED, last 400 parsed Copilot sessions (2026-11-29): 6,819 `user` entries, 2,071 `project` entries, 253 `plugin` entries. The budget is shared, and user-level skills list first in most sessions.
- REPORTED, 2026-11-15 to 2026-11-28: 63 of 104 skills had zero model-initiated calls, and the top 10 made 87.9% of calls. Slash-invoked calls are not counted, so these are lower bounds.
- No dictated query and no multi-skill query has ever been measured.

## 3. Target users and jobs

Roles, not named personas. Only the first has direct evidence.

| Role | Evidence | Job to be done |
|---|---|---|
| Owner-operator who dictates | Owner statements, 2026-11-25 and 2026-11-28 | When I dictate or type a plain request, the right skills activate without my naming them, alone or together |
| Plugin consumer in another repo | ASSUMPTION. The plugin ships to both hosts | On my first request after install, I get help without learning names, beside my own skills |
| Unattended agent session | ASSUMPTION. Implied by R-A and R-C | With no human to ask, the task text alone is enough to pick skills |
| Skill author or maintainer | The gate from PR #7887 (2026-11-29) and SPEC REQ-2, REQ-4, REQ-8 | I know my description budget before I write, and a gate tells me if a change made routing worse |

## 4. Strategic context

**Goal.** Owner, 2026-11-28: "success looks like each harness is under their respective budgets, effectiveness is measured, and skills activate as expected to achieve the outcomes."

**Market sizing and competitors: skipped.** This is an open-source developer tool with one known owner-user. Any sizing would be invented.

**Why now.**
- Cost. Owner, 2026-11-25: "We're consuming 400M tokens an hour and running through quota limits on multiple subs. Efficiency is everything. Can't compromise effectiveness on tasks. No sacred cows."
- The catalog cut is in flight in a separate session (REPORTED 2026-11-28, target about 66 to 70 skills). Its only gate is single-skill routing with the cap lifted.
- The owner rejected a hidden-skill design on 2026-11-28. The reasons are requirements no spec records.
- Eval spend is approved. Owner, 2026-11-28: "We're going to blow A LOT of tokens on evals, but we need to keep this monstrosity actually usable".

**Relation to work already on main.**

| Concern | Already covered by | Added here |
|---|---|---|
| Measure and gate listing chars | SPEC REQ-1, REQ-2, done in PR #7887 (2026-11-29) | Record the Claude Code budget and entry cost (E2) |
| Fewer skills, shorter descriptions | SPEC REQ-3, REQ-4, the CutList | A gate that reflects what users see (E3) |
| Eval at real caps, Copilot arm, cost record | SPEC REQ-5, REQ-7, REQ-10 | Shared and cold-start listings, dictated and multi-skill queries, outcomes |
| Natural language, voice, several skills | Nothing | `PRD-natural-language-composition-and-voice.md` |
| Task outcome and cost per successful task | Nothing | `PRD-skill-activation-measurement.md` |

## 5. Solution overview

### The four-rung ladder

| Rung | Question | State on 2026-11-29 |
|---|---|---|
| 1 Availability | Can the model see the skill? | Measured and gated per tree. Over budget on both hosts |
| 2 Activation | Does the model invoke it when it should? | Measured for single-skill queries with the cap lifted only |
| 3 Effectiveness | Does invoking it improve the outcome? | Not measured. Grading of the 45 tasks is incomplete (REPORTED 2026-11-28) |
| 4 Efficiency | What does a successful task cost? | Not computable until rung 3 has data |

A change that helps a lower rung and harms a higher one fails. Rung 1 is a constraint. Rungs 2 and 3 are the purpose. Rung 4 is the price.

### Durable requirements

These came from the owner and outlive any one design.

| ID | Requirement | Owner's words | Date |
|---|---|---|---|
| R-A | Natural language is the interface. No mandatory slash command or exact skill name | "so I can't say \"autoplan full send \<TASK TO BE DONE\>\" because I'd need to invoke the skill?" | 2026-11-28 |
| R-B | Voice dictation is first-class. Transcribed text has no slashes and may mangle names | "also doesn't work if I'm voice dictating into the prompt window" | 2026-11-28 |
| R-C | One request can activate several independent skills that compose | "but I can't invoke multiple skills this way" | 2026-11-28 |
| R-D | A user need not know internal skill names | "that seems... like a choice." | 2026-11-28 |
| R-E | Each host stays under its own listing budget | "each harness is under their respective budgets"; "Copilot won't load over a certain size" | 2026-11-28 |
| R-F | Effectiveness is measured, and evals gate every description change and cut | "Do not merge description changes that fail the eval gates." | 2026-11-28 |
| R-G | Passive context cost matters. Effectiveness must not drop | "Efficiency is everything. Can't compromise effectiveness on tasks. No sacred cows." | 2026-11-25 |
| R-H | Two structure directions are open. The owner has not chosen | "most things get wrapped into the autoplan, spec, plan, build, test, review, ship, and (future) land skills and their references..?" then "or, we keep things separated, and we use tricks like gstack does" | 2026-11-28 |
| R-I | The owner alone decides which skills ship to Copilot and any host budget raise | "Stop and ask the user before changing which skills ship to Copilot or before raising any host budget." | 2026-11-28 |

A design the owner rejected on 2026-11-28 hid most skills behind a few visible entry skills. It failed R-A and R-D (hidden skills need a typed name), R-C (a user cannot name several skills in one request), and R-B (dictation cannot produce the syntax). The owner's verdict: "so your design is rejected." Those three failures are now the tests in the composition PRD, section 7.

### What each host allows

| Host | Budget | Over budget | Can add context per prompt | Can add context at session start |
|---|---|---|---|---|
| Copilot CLI | About 15,000 chars (INFERRED; upstream sources say 15,000 or 30,000; env `SKILL_CHAR_BUDGET`) | Fill stops at the first entry that does not fit. The rest are names in one line. Order is not reliably name order | No. Config-file prompt-submit hook output is dropped (VERIFIED from docs) | Yes, `sessionStart` hook (VERIFIED from docs) |
| Claude Code 2.1.332 | Env `SLASH_COMMAND_TOOL_CHAR_BUDGET`, else 1 percent of the window in chars (8,000 for a 200,000-token window), or a server flag. 30,000 observed on the owner's machine (2026-11-28) | Bundled skills keep descriptions. The rest rank by a usage score with a 7-day half-life. A new user and a rarely used skill lose first | Yes, `UserPromptSubmit` hook (VERIFIED from docs) | Yes |

### Structure options, with numbers

No option is chosen. Arithmetic is INFERRED from the measured tree at `df26bfb752` (2026-11-29). A Copilot entry costs 93 chars of markup, a 15-char name, and the description: 412.5 chars at today's mean description of 304.5. A Claude Code entry costs about 19.3 chars plus the description. All figures are for this repo's skills alone. The budget is shared, so real room is smaller, and E1 measures by how much.

| Option | Copilot at 15,000 | Claude Code at 30,000 | Against the three tests | Main unknown |
|---|---|---|---|---|
| A. Today's catalog, no change | 42,419 chars for 103 skills. 36 keep a description in the name-order model | 33,669 chars for 104 skills, 3,669 over | Unknown. Never measured at a real cap | Whether name-only skills still activate |
| B. Cut to about 66 to 70 skills (in flight, REPORTED 2026-11-28) | 70 skills cost 28,875. To fit, the mean description must fall to about 107 chars | 70 skills cost about 22,659. Fits | Unknown | Whether routing holds for skills that absorb a cut skill |
| C. Fold most skills into lifecycle skills and references (direction 1) | 13 skills at 1,024 chars cost 14,716. Fits. 15 cost 16,980, over by 1,980 | 13 skills cost about 13,563. Fits | Unknown. A request must first reach the right lifecycle skill. About 130 description chars per folded capability | Whether a model finds a folded capability, and whether two folded capabilities compose |
| D. Keep skills separate with compact entries: lead sentence plus a `Use for:` clause, name plus description at most 260 bytes (direction 2) | 353 per entry. 103 skills cost 36,359, over. 42 fit. 70 cost 24,710, over | 104 skills cost about 27,487. Fits | Unknown. Keeps skills independent, so nothing blocks several per request | Whether a 260-byte entry holds the routing gates on this catalog |
| E. B plus D | 70 skills fit only if name plus description averages about 121 bytes | Fits | Unknown | Same as B and D |
| F. Ship a smaller set to Copilot only (owner-held, R-I) | 30 entries leave 392 chars each. 40 leave 267 | No change | Unknown. Copilot users lose the skills not shipped | Which skills Copilot users need |
| G. Raise a host budget (owner-held, R-I) | At 30,000 the catalog is still 12,419 over | Matching the owner's 133,113-char list adds 103,113 chars to every session | Restores the measured lifted-cap state for typed single-skill requests | True Copilot upper bound. Cost against R-G |

Three layers can add routing context without using listing room. They combine with any option above and replace none: a root router skill (one entry, 353 to 1,132 chars on Copilot), a Claude Code per-prompt hook, and a Copilot session-start hook. The composition PRD scores each against the three tests. A router or a name-only override passes only if every skill it routes to stays model-invocable. Otherwise it is the rejected design again.

To show all 103 Copilot skills with full entries at 15,000, the mean description must be about 38 chars (`df26bfb752`, 2026-11-29). No single option reaches the Copilot budget with today's skill count.

## 6. Success metrics

No target is invented. `THRESHOLD: owner sets` marks a number only the owner can give.

| Rung | Metric | Current | Goal |
|---|---|---|---|
| Primary, rung 2 | Share of plain, dictated, and multi-skill requests where the expected skill set activates, at each host's real cap | Not measured | THRESHOLD: owner sets, after the first baseline run |
| 1 | Copilot listing chars, shipped tree | 42,419 against about 15,000 (`df26bfb752`, 2026-11-29) | At or below 15,000, or a design point the owner records (SPEC acceptance 3) |
| 1 | Claude Code listing chars, shipped tree | 33,669 against 30,000 on the owner's machine (`df26bfb752`, 2026-11-29) | OPEN QUESTION: the design-point budget (SPEC open question 1) |
| 2 | Single-skill routing, all descriptions shown | 0.947 and 0.962 (2026-11-26) | Hold gates G1 to G4 |
| 2 | Share of tasks where a skill activates | 1 of 45 and 2 of 45 (REPORTED 2026-11-28) | THRESHOLD: owner sets, after the tasks are labeled |
| 3 | Resolve rate, toolkit against bare | Not measured | No drop (R-G). Margin in the measurement PRD, section 8 |
| 4 | Cost per task | $4.81 and $5.08 bare, $10.14 and $10.46 toolkit (REPORTED 2026-11-28) | Cost per resolved task reported. THRESHOLD: owner sets |

**Guardrails.** No description change or cut merges on a failed gate (R-F). No skill becomes reachable only by a typed name (R-A, R-D). No agent changes the Copilot ship set or a host budget (R-I).

## 7. Epics and requirements

**Epic hypothesis.** If we measure activation and outcomes under the conditions users have, and hold every structure option to the three tests, then the owner can choose a structure on evidence, and each later cut is judged on what users experience. We will know from a labeled activation rate and a graded resolve rate on the same tasks.

| Epic | What | Acceptance criteria live in | Changes a skill |
|---|---|---|---|
| E1 Shared-budget probe | Measure the share of each host's real listing this repo gets | Measurement PRD, M-01 to M-04 | No |
| E2 Claude Code budget in the gate | Record the budget, its source, and a checked entry cost | Measurement PRD, M-05 | No |
| E3 Activation and outcome ladder | New query kinds, a Copilot arm, task outcomes, cost per resolved task | Measurement PRD, M-06 to M-13, gates G5 to G10 | No |
| E4 Visibility switch and diagnostic | Say whether a skill was absent, name-only, described and not chosen, or invoked | Measurement PRD, M-14, M-15 | No |
| E5 Compact entry format | Lead sentence plus trigger clause, with a per-entry cap | Composition PRD tests; gates in the measurement PRD | Yes |
| E6 Router and added-context layer | Voice aliases and composition rules outside the descriptions | Composition PRD, C-01 to C-13 | Yes |
| E7 Catalog reduction | The CutList, owned by a separate session | SPEC REQ-3, REQ-8, REQ-9 | Yes |
| E8 Optional packs | Low-use skills off by default | Composition PRD tests. Default-off skills risk repeating the rejected design | Yes |

**Order (a recommendation; the owner decides).** Wave 1: E2 and E1. Wave 2: E3 rungs 1 and 2, with E4. Wave 3: E5 and E7. Wave 4: E6. Wave 5: E8. Hard edges: E3 before any merge from E5 to E8. D1 before E5's cap, E6, and E8. D2 before E7's Copilot scope and E8. If E3 slips, E5 and E7 can merge single-skill changes under the existing gates, with no claim about dictation, several skills, or outcomes.

**Recommended first step (a recommendation).** Label the 45 reported tasks for whether a skill should have fired, then recompute the activation rate. It needs no new model run. It decides whether the problem is activation or task fit.

**Requirements at this level.**

- **U-01.** Given any proposed mechanism, when it is reviewed, then the three tests in the composition PRD, section 7, are applied and recorded. A failed box stops it.
- **U-02.** Given a description change, a cut, a merge, or a new entry format, when it is proposed for merge, then a gate run registered before scoring exists for every rung that applies.
- **U-03.** Given a claim about activation, when it is written, then it names the host, the cap in effect, and whether the listing was shared with other skills.
- **U-04.** Given a change to the Copilot ship set or a host budget, when an agent reaches it, then the agent stops and the owner decides.
- **U-05.** Given a removal, when it merges, then SPEC REQ-8 and REQ-9 hold, and a change to `security-review`, `security-scan`, `security-detection`, or `threat-modeling` has the security review the SPEC requires.

## 8. Out of scope

- Choosing a structure direction, the Copilot ship set, or a budget raise. The owner decides (section 10).
- The content of the CutList. A separate session owns it.
- Editing any skill description, template, or generated mirror in this change. This PRD ships documents only.
- Budgets for consumers' machines, and hosts other than Claude Code and Copilot CLI. No data exists.
- Agents, rules, and hooks as budget consumers. The SPEC excludes them.
- Market sizing, pricing, and competitor comparison.

## 9. Dependencies and risks

**Dependencies.**
- `SPEC-skill-catalog-listing-caps.md` REQ-3 to REQ-10, and the ADR it requires before the first removal merges.
- The routing harness in `evals/skill-description-routing/` and gates G1 to G4.
- The 45-task run data, held by a separate session and not committed as of 2026-11-29.
- Real dictated samples from the owner. None exists.
- A way to run Copilot CLI headless. ASSUMPTION: unknown today.

**Risks.**
- **Anti-pattern: optimize the fit number alone.** A catalog can fit 15,000 and still not activate. Mitigation: the ladder, and U-02.
- **Anti-pattern: hide skills to save chars.** It repeats the rejected design. Mitigation: U-01.
- **Anti-pattern: choose a structure before measuring.** Every option's score against the three tests is unknown. Mitigation: E3 before E5 to E8.
- **Anti-pattern: tune descriptions to the eval's own queries.** Mitigation: frozen and held-out query sets (measurement PRD).
- REPORTED numbers drive the framing and are not re-verified. Mitigation: label them, and make the first step re-measure them.
- One voice. Every desirability claim rests on the owner's words. Mitigation: labeled ASSUMPTION per role.
- Copilot is closed source. REPORTED: runtime 1.0.115 holds `COPILOT_DYNAMIC_RETRIEVAL_SKILLS` and `COPILOT_EMBEDDING_ONLY_SKILLS`, behavior unread. If retrieval replaces the listing, the Copilot budget may stop binding.
- A borrowed default can break the requirements. gstack (read 2026-11-27) lets the model auto-invoke four core skills and asks the user to type the rest. That conflicts with R-A, R-B, and R-D.

## 10. Open questions and owner decisions

### Decisions reserved for the owner

**D1. Structure direction (R-H).** Blocks E5's cap, E6, E7's target count, and E8.

| Option | For | Against |
|---|---|---|
| Fold into lifecycle skills (C) | Fits both hosts at 13 skills with full 1,024-char descriptions. Fewest entries to maintain and to eval | A request must hit the right lifecycle skill first. Two folded capabilities may not compose. No evidence a model finds a capability from about 130 chars |
| Separate with compact entries (D) | Skills stay independent, so several can fire. Trigger clause kept by design | 103 skills do not fit Copilot at 15,000. Needs a cut or a per-host set as well. No run on this catalog |
| Cut first, then decide (B, in flight) | Work already approved. Lowers cost under either direction | 70 skills alone do not fit Copilot. Does not settle C against D |

Evidence that would inform it: E1 share; E3 results for C and D at real caps on the multi-skill and dictated sets.

**D2. Which skills ship to Copilot (R-I).** Blocks E7's Copilot scope, E8, and the Copilot arm of E3.

| Option | For | Against |
|---|---|---|
| Ship all 103 | No consumer loses a skill | 67 of 103 are name-only at 15,000 in the name-order model (`df26bfb752`, 2026-11-29) |
| Ship the cut subset | One catalog for both hosts | Still over 15,000 unless descriptions average about 107 chars |
| Ship a small core | Most room per entry: 30 entries leave 392 chars each | Copilot users lose the most skills. Two catalogs to maintain |

**D3. Raise a host budget (R-I).**

| Option | For | Against |
|---|---|---|
| Raise nothing | Matches R-E and R-G. All savings come from the catalog | The catalog must shrink to fit |
| Raise the Claude Code budget | One env var on the owner's machines | Adds passive context to every session. Does nothing for consumers |
| Raise the Copilot budget to 30,000 | 72 of 103 keep a description in the name-order model (`df26bfb752`, 2026-11-29) | Upper bound unconfirmed. Consumers set the variable, not this repo. Still 12,419 over |

### Open questions

- OPEN QUESTION: Did the 45 tasks (2026-11-28) need a skill? Nobody has labeled them.
- OPEN QUESTION: What is the true Copilot budget, 15,000 or 30,000?
- OPEN QUESTION: What set the 30,000 Claude Code budget on the owner's machine: the env var, or a server flag? The formula gives 8,000 for a 200,000-token window. This bears on SPEC open question 1 and REQ-6.
- OPEN QUESTION: What does speech-to-text produce for this repo's skill names? No sample exists.
- OPEN QUESTION: Which skills co-occur in one request? No pair data exists.
- OPEN QUESTION: Do the gates here or the ADR-057 no-drop rule govern a shipped description change?
- OPEN QUESTION: Do the repo-local `ai-agents-*` skills stay in the dogfood listing? (SPEC open question 2.)

## Self-assessment

- **Strongest section:** 5. The requirements carry the owner's dated words, and each option carries its arithmetic.
- **Weakest section:** 6. Only one metric has a verified baseline. The primary metric has none.
- **Top assumptions to validate:** the 45 tasks needed a skill; a model can pick two skills from one sentence; dictation noise changes routing; users other than the owner exist.
- **Recommended next step:** label the 45 tasks, then run wave 1 (E2 and E1). A recommendation only.

## Findings flagged, not fixed in this change

- `scripts/skill_description_budget.json` records no Claude Code budget or entry cost (2026-11-29). E2 covers it.
- `.project-toolkit/analysis/copilot-cli-skill-char-budget-2026-11-28.md` uses one markup size per entry. The location word varies: `user` 4 chars, `plugin` 6, `project` 7 (VERIFIED 2026-11-29). The shared-budget probe (E1) must count by location.
- `.project-toolkit/specs/README.md` sends PRDs to `.project-toolkit/planning/`. Existing PRDs sit beside it in `.project-toolkit/specs/`. This PRD follows the practice.
- Named follow-up: a candidate set of shorter descriptions, run before and after through `evals/skill-description-routing/` under the gates in the measurement PRD, section 8. No candidate text exists yet. It does not merge on a failed gate.
