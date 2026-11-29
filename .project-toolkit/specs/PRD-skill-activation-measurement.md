# PRD: Skill activation measurement (the four-rung eval ladder)

| Field | Value |
|---|---|
| Status | Draft |
| Created | 2026-11-29 |
| Author | Richard Murillo, drafted with AI assistance |
| Tracking Issue | None filed. Related: #7779, #7801, #7887, epic #1944 |
| Parent | `PRD-skill-discovery-and-activation.md` (same directory) |
| Extends | `SPEC-skill-catalog-listing-caps.md` REQ-5, REQ-6, REQ-7, REQ-10 |
| Epics | E1 shared-budget probe, E2 Claude budget in the gate, E3 eval ladder, E4 visibility diagnostic |

Labels: VERIFIED, REPORTED, INFERRED, ASSUMPTION. Gap tags: `ASSUMPTION:` and `OPEN QUESTION:`. Repo counts anchor to `df26bfb752` (2026-11-29) or the date given.

## 1. Executive summary

We are building a four-rung eval ladder (availability, activation, effectiveness, efficiency) for the owner and skill authors of `project-toolkit`. Today only single-skill routing is measured, with every description shown, so no description change or cut is judged on what users see. The ladder adds real-cap, shared, and cold-start listings, multi-skill and dictated queries, a Copilot CLI arm, task outcomes, cost per successful task, and a "why did this skill not activate" diagnostic. Result: requirement R-F ("effectiveness is measured") becomes checkable, and every later cut has a pre-registered gate.

## 2. Problem statement

**Who.** The owner, Richard Murillo, maintainer and heaviest user, and the only voice on record.

**What.** The eval of record covers single-skill routing under a cap lifted to 80,000 (report of 2026-11-26). SPEC REQ-1 to REQ-10 cover availability and cost. Nothing measures activation for dictated or multi-skill requests, or task outcomes.

**Why it hurts.** At the default cap, 48 of 121 descriptions showed before the diet and 71 of 121 after. The default-cap run stopped at 202 of 680 rows (2026-11-26). The owner's success test, "skills activate as expected to achieve the outcomes" (2026-11-28), has no instrument.

**Evidence.**
- VERIFIED: 340 queries over 121 skills (98 verbatim, 121 close, 121 paraphrase), single-skill only, stub bodies, one run per query, Copilot not run (2026-11-26).
- REPORTED, a separate session on 2026-11-28: a skill activated on 1 of 45 tasks with 67 of 104 descriptions visible and 2 of 45 with 104 of 104. Grading was incomplete. Toolkit runs cost $10.14 and $10.46 against $4.81 and $5.08 bare.
- VERIFIED, last 400 parsed Copilot sessions (2026-11-29): 6,819 `user`, 2,071 `project`, 253 `plugin` entries. User entries list first in most sessions.
- VERIFIED, bundle 2.1.332 (2026-11-28): over budget, non-bundled skills rank by a usage score with a 7-day half-life. A new install loses descriptions first.
- ASSUMPTION: stub routing predicts routing with real bodies.

## 3. Target users and personas

One person was heard. Other roles are derived, and no interviews are invented.
- **Owner-operator who dictates (primary).** Voice and typed requests, several skills per request, no wish to learn skill names (R-A to R-D). Also the skill author who needs a gate verdict per change.
- **Plugin consumer (secondary).** ASSUMPTION: needs described skills beside other plugins, with no history.
- **Unattended agent session (secondary).** ASSUMPTION: needs activation from task text alone.
## 4. Strategic context

**Goal.** Owner, 2026-11-28: "success looks like each harness is under their respective budgets, effectiveness is measured, and skills activate as expected to achieve the outcomes." This PRD owns the last two clauses. Standing rule: no description change merges if it fails the eval gates.

**Market sizing and competitors: skipped.** This is an open-source developer tool with one known owner-user. Sizing would be invented.

**Why now.**
- Quota. Owner, 2026-11-25: "We're consuming 400M tokens an hour and running through quota limits on multiple subs. Efficiency is everything. Can't compromise effectiveness on tasks."
- Eval spend is approved. Owner, 2026-11-28: "We're going to blow A LOT of tokens on evals".
- Cuts are in flight in a separate session on 2026-11-28 (REPORTED target about 66 to 70 skills). They need gates that match user conditions.
- PR #7887 (merged 2026-11-29) gates listing chars but records no Claude Code budget, so SPEC REQ-6 is open.

## 5. Solution overview

A measurement ladder. It changes no skill.

| Rung | Question | Instrument | Epic |
|---|---|---|---|
| 1 Availability | Can the model see the skill at the real cap, beside others, with no history? | Shared-budget probe; budget in the gate | E1, E2 |
| 2 Activation | Does it invoke the skill for typed, dictated, multi-skill, and no-match requests? | Routing eval, new query kinds, Copilot arm | E3 |
| 3 Effectiveness | Does invoking it improve the outcome? | Paired toolkit and bare runs, real bodies | E3 |
| 4 Efficiency | What does a successful task cost? | Cost record per run | E3 |
| Debug | Why did a skill not activate? | Visibility switch and diagnostic | E4 |

**Options for the owner.**
- Shared listing: (A) replay listings captured from real sessions; (B) pad with a fixed pool of other skills; (C) both. Recommendation: C. A is realistic but covers one machine. B is repeatable.
- Outcome rung: (A) real bodies on sampled skills; (B) finish grading the existing 45 tasks (2026-11-28) first; (C) a new paired run. Recommendation: B, then A. It costs least and sets power before new spend.
- R-H (fewer skills versus catalog techniques) stays open. The ladder scores both and picks neither.

## 6. Success metrics

**Primary.** Share of description changes and cuts merged with a registered gate run that covers every rung that applies. Goal: all (standing rule; no new threshold).

**Secondary.**
- Query kinds with a baseline run: today 1 of 6 (single-skill, 2026-11-26); goal 6 of 6 (single-skill, shared-listing, cold-start, multi-skill, dictated, no-match).
- Diagnostic: each of 20 sampled non-activations gets one class, none "unknown".

**Guardrails.** Every run has a cost record (M-06). No description is edited to fit the eval's own queries. No change to which skills ship to Copilot, and no raised host budget (R-I).

## 7. User stories and requirements

**Epic hypothesis.** If we extend the routing eval into a four-rung ladder with budget-realistic listings, new query kinds, a Copilot arm, and task outcomes, then every change is judged on activation and outcome, measured by pass or fail per registered gate and a re-measured activation and resolve rate on the 45 tasks (2026-11-28).

### E1 Shared-budget probe

**M-01. Share of the real listing.** As the owner, I want the share of listing chars this repo's skills get, so caps come from measurement.
- Given the last 400 parsed Copilot sessions (2026-11-29), when the probe runs, then it prints chars and entries by location class per session, with a kept-description flag per entry.
- Given the output, when read, then it states how many of this repo's entries kept a description per host. Fill order is not name order (833 of 2,160 project-only sessions were name-sorted, 2026-11-28).

**M-02. Real default caps.** As a skill author, I want each eval run at the host default cap and at a lifted cap (SPEC REQ-5).
- Given Claude Code (formula 8,000 chars for a 200,000-token window, VERIFIED bundle 2.1.332, 2026-11-28; 30,000 live on the owner's machine), when the eval runs, then each cap is one labeled arm.
- Given Copilot (15,000 INFERRED, 30,000 DISPUTED, 2026-11-28), when the eval runs, then the arm uses the cap the owner chose and states it.
- Given a default-cap run, when it ends, then all 680 rows (340 queries by 2 models, 2026-11-26) exist, with correct rate split by described and name-only skills, per model.

**M-03. A listing shared with other skills.** As a plugin consumer, I want routing measured with other skills present.
- Given the debug line of 2026-11-28 (334 skills, 133,113 chars, 30,000 budget), when a shared listing is built, then the report counts this repo's skills that kept a description and that went name-only.
- ASSUMPTION: one machine (2026-11-29) stands in for consumers.

**M-04. Cold start.** As a plugin consumer on day one, I want routing measured with zero usage history.
- Given Claude Code over budget and zero history, when the listing is built, then the report names which of this repo's skills keep a description.
- Given one query set run cold and once warm, when compared, then the per-model correct-rate gap is reported. It gates nothing until G7 goes live.

### E2 Claude Code budget and entry cost in the gate

**M-05. Record the budget and check the entry cost.** As a skill author, I want the gate to hold the Claude Code budget and a checked entry cost, so SPEC REQ-6 closes.
- Given `scripts/skill_description_budget.py` and its JSON (no Claude Code budget recorded, 2026-11-29), when done, then they hold the budget, its source (env `SLASH_COMMAND_TOOL_CHAR_BUDGET`, fraction, or server flag), the window, and the Claude Code version, and print a Claude fit line per tree.
- Given the format `- {name}: {description}` with the plugin prefix, when the computed total for `src/claude/skills` meets one real over-budget debug line from a session that loads only this plugin, then they differ by at most 2 percent. PROPOSED DEFAULT, owner may change before the first scored run. Reason: any larger gap shows the cost model is wrong.

### E3 Activation and outcome ladder

**M-06. Cost record per run.** As the owner, I want every run to record its cost (SPEC REQ-10).
- Given any run, when it ends, then the report holds models, query count, cap setting, token totals from the gateway log, and wall time, plus host version, arm, and the `listed` count.
- Given a missing field, when scored, then the run is unscoreable. Raw prompt text never enters the repo.

**M-07. Multi-skill requests.** As the owner, I want one request to activate several composing skills (R-C).
- Given queries with a labeled expected set, when scored, then a query is correct only if every expected skill is invoked and none outside the set.
- Given the record keeps only the first `Skill` call today (`evals/skill-description-routing/README.md`), when the arm runs, then it records every `Skill` call in the turn. This harness change is a named dependency of G5 (section 9). ASSUMPTION: the change is small. `route_cli.py` was not read for this PRD.

**M-08. Dictation-noise variants.** As the owner who dictates, I want each dictated-style query paired with its typed form (R-B).
- Given a transform fixed before the run (lowercase, no slashes or punctuation, hyphens to spaces, a table of skill-name mis-hearings), when variants run, then correct and wrong rates are reported per model against the typed pair.
- Given a synthetic set, when reported, then it says synthetic noise clears only punctuation and name mangling. ASSUMPTION: the owner supplies real dictated prompts. None exist.

**M-09. No-match queries.** As the owner, I want a request that needs no skill to invoke none, so activation gains are not false activations.
- Given queries labeled "no skill expected", when scored, then false-activation rate is reported per model. ASSUMPTION: the 340-query set has none (2026-11-26).

**M-10. A Copilot CLI arm.** As a skill author, I want Copilot routing results (SPEC REQ-7).
- Given headless mode, when the arm runs, then listings follow the measured rules (fill stops at the first entry that does not fit) and skills after the stop are marked name-only.
- Given no headless mode, when the arm cannot run, then the report records why and the host row reads NOT RUN, never passed.

**M-11. Task outcomes with real bodies.** As a skill author, I want paired toolkit and bare runs graded for resolve rate.
- Given the 45 tasks (REPORTED 2026-11-28, grading incomplete), when grading ends, then resolve rate and its interval are reported per arm before any new run.
- Given sampled skills with real bodies, when the routing queries run, then results are compared with the stub result.
- Given a cut candidate, when outcomes are read, then the report gives the outcome with and without that skill's visibility.

**M-12. Cost per successful task.** As the owner, I want cost per task and per resolved task.
- Given matched runs, when reported, then both appear per arm. Reference: $4.81 and $5.08 bare, $10.14 and $10.46 toolkit (REPORTED 2026-11-28).
- Given passive listing size, when reported, then it is in chars per host. ASSUMPTION: the chars-to-token ratio is not in the evidence.

**M-13. Task activation with labels.** As a skill author, I want activation measured on tasks with an expected-skill label.
- Given labeled tasks (ASSUMPTION: no labels exist), when a headless run ends, then the record says whether the skill was described, name-only, or absent.

### E4 Visibility switch and diagnostic

**M-14. Visibility switch.** As the owner, I want a switch that restores full descriptions, to tell a listing cut from a model choice.
- Given the switch on, when a session starts, then every description shows and the state is logged. Option: reuse the host name-only override (`skillOverrides`, VERIFIED from docs, 2026-11-28). OPEN QUESTION: the mechanism per host.

**M-15. "Why did this skill not activate".** As the owner, I want to know whether a skill had a visible description in a session.
- Given a Claude debug log or Copilot session log, when I run it for one skill, then it prints one class: absent, name-only, described but not chosen, or invoked.
- Given "described but not chosen", when printed, then it names the nearest competing skill that was chosen, plus host, budget in effect, and the request as received.
- Given 20 sampled non-activations, when classified, then none is "unknown". Disproved if over 25 percent are unknown (ASSUMPTION).

**M-16. Gates register before scores.** As the owner, I want gates committed before any score exists.
- Given a registered gate file and its commit, when `score.py` runs, then it records that commit and prints no verdict if the file changed after the results file was created.

## 8. Gates registered before any score is read

G1 to G4 are unchanged and govern single-skill routing on the 340 queries (2026-11-26). The new gates are DELTA gates between a `before` arm and an `after` arm on the same query set, in the style of G1 to G4.

| Gate | Scope | Query set | Passes when |
|---|---|---|---|
| G1 | Per model | Single-skill | `after` correct rate minus `before` is -0.03 or better |
| G2 | Per model | Single-skill | `after` wrong rate minus `before` is +0.03 or lower |
| G3 | Per model | Single-skill | `before` does not win discordant pairs at p < 0.05, two-tailed sign test |
| G4 | Per skill | Single-skill | Summed over both models, `after` is correct on at most 1 fewer run |
| G5 | Per model | Multi-skill | Set-match rate delta is -0.03 or better |
| G6 | Per model | Dictated variants | Correct-rate delta is -0.03 or better |
| G7 | Per model | Default cap, cold start | Correct-rate delta is -0.03 or better |
| G8 | Per model | No-match | False-activation delta is +0.03 or lower |
| G9 | Arm pair | Paired tasks | Resolve-rate delta is -0.03 or better |
| G10 | Arm pair | Paired tasks | Cost per resolved task rises by at most 10 percent |

**Rules.**
- G1 to G4 apply per host once a Copilot arm exists. A host that cannot run is NOT RUN.
- The first run of each new query set is a baseline run. It gates nothing. Recommendation: run the `before` arm twice, so run-to-run noise is on record.
- From the second run, G5 to G10 gate every description change and cut.
- PROPOSED DEFAULT, owner may change before the first scored run: margin 0.03 in G5 to G9. Reason: it reuses the G1 and G2 margin, so one standard covers every kind. With 45 tasks (2026-11-28), one task is 0.022, so G9 allows one fewer resolved task.
- PROPOSED DEFAULT, owner may change before the first scored run: 10 percent in G10. Reason: a cut exists to save cost, so a rise fails. The bound leaves room for noise that one run per task cannot measure.
- **A gate changed after a score is read is void.** That covers margin, scope, query set, and scoring rule. The run is reported as exploratory, and a new gate is registered before the next run.
- A skill that fails G4 keeps its base description, as the eval README already says.
- G1 to G10 are this eval's own standard. They are not the acceptance gate in `.project-toolkit/architecture/ADR-057-prompt-behavioral-evaluation.md`, which allows no score drop and counts only scenarios that pass every base run (eval README). OPEN QUESTION: which standard governs a description change that ships, the 0.03 margin here or the ADR-057 no-drop rule with repeated base runs? Until the owner rules, a report states the result under both.

## 9. Out of scope, dependencies, risks

**Out of scope.**
- Choosing a structural direction (R-H), and the router, packs, and compact-entry epics (E5, E6, E8). The ladder measures them. It builds none.
- Which skills ship to Copilot, and any raised host budget (R-I). The owner decides.
- The CutList (E7). This PRD supplies its gate.

**Dependencies.**
- SPEC REQ-5 to REQ-10, and the gate from PR #7887.
- The harness in `evals/skill-description-routing/` (`route_cli.py`, `score.py`, `queries.json`).
- G5 depends on a harness change: `route_cli.py` must record every `Skill` call in a turn, not only the first (M-07).
- Gateway log read access for token totals. The eval README limits a run to two workers on a shared subscription.
- Real dictated samples from the owner, and Copilot headless mode (ASSUMPTION: unknown today).
- The 45-task run (REPORTED, a separate session on 2026-11-28) has no committed record in this repository as of 2026-11-29. M-11 and G9 depend on that run data reaching a committed report.

**Risks.**
- **Anti-pattern: tuning descriptions to the eval's own queries.** Mitigation: freeze the query set before any edit, keep query authors blind to candidate text as the README does, and hold out a sample the description author never sees.
- **Anti-pattern: treating synthetic dictation as real speech.** Mitigation: label results synthetic.
- **Anti-pattern: moving a gate after a score.** Mitigation: M-16 and the void rule.
- The 45 tasks (2026-11-28) may lack power to see a resolve-rate change (ASSUMPTION). Mitigation: report the interval first.
- Eval spend grows without a stop. Mitigation: M-06 and an owner stop per phase.
- Closed-source Copilot may leave cases unexplained. REPORTED: the 1.0.115 runtime holds `COPILOT_DYNAMIC_RETRIEVAL_SKILLS` and `COPILOT_EMBEDDING_ONLY_SKILLS`, behavior unread.

## 10. Open questions

- OPEN QUESTION: Which cap does the owner choose for the first scored run per host? Copilot is 15,000 INFERRED or 30,000 DISPUTED (2026-11-28).
- OPEN QUESTION: Can Copilot CLI run headless for the routing arm?
- OPEN QUESTION: Will the owner supply real dictated prompts, and how many?
- OPEN QUESTION: Who writes expected-skill labels for the 45 tasks (2026-11-28)?
- OPEN QUESTION: Does the owner accept the proposed margins in section 8, and what eval spend stop applies per phase?
- OPEN QUESTION: Do these gates or the ADR-057 no-drop rule govern a shipped description change (section 8)?
- OPEN QUESTION: Did the 45 tasks (2026-11-28) need a skill at all? Labels answer this before any new run (M-13).

## Self-assessment

- **Strongest section:** 8. Each new gate has a scope, query set, margin, and reason, and every invented number is labeled.
- **Weakest section:** 3. One voice. Two roles are derived.
- **Top assumptions to validate:** stub routing predicts real routing; synthetic dictation resembles real dictation; the harness can record several `Skill` calls; 45 tasks (2026-11-28) carry enough power.
- **Recommended next step:** the owner reviews the proposed margins, then baseline runs for the multi-skill and dictated sets are scheduled. Recommendation only.
