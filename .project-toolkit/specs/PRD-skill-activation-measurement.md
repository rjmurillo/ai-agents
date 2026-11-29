# PRD: Skill routing measurement under real listing budgets

| Field | Value |
|---|---|
| Status | Draft |
| Created | 2026-11-29 |
| Author | Richard Murillo, drafted with AI assistance |
| Tracking Issue | None filed. Related: #7779, #7801, #7887, epic #1944 |
| Parent | `PRD-skill-discovery-and-activation.md` (same directory) |
| Extends | `SPEC-skill-catalog-listing-caps.md` REQ-5, REQ-6, REQ-7, REQ-10 |
| Epics | E1 shared-budget probe, E2 host budget evidence, E3 routing eval, E4 visibility diagnostic |

Labels: VERIFIED, REPORTED, INFERRED, ASSUMPTION. Gap tags: `ASSUMPTION:` and `OPEN QUESTION:`. Repo counts anchor to `df26bfb752` (2026-11-29) or the date given.

## 1. Executive summary

This PRD extends routing evaluation to real caps, shared and cold-start listings, several-skill and dictated queries, and no-match queries. The parent PRD defines the interface requirements. #7914 owns plain-task activation, delivered outcomes and cost. Routing cannot substitute for those measurements.

## 2. Problem statement

The owner and skill authors need a gate based on the listing that a user actually sees. The report of 2026-11-26 tests 340 single-skill queries with stub bodies at a lifted 80,000-character cap. The default-cap Sonnet run stopped at 202 of 680 rows (340 queries by two arms). It gives no completed default-cap comparison. No voice or several-skill baseline is claimed.

At `2bec8b73e2` (2026-11-28), the SWE-bench report for #7914 records zero Skill calls in 330 Sonnet-only toolkit runs. This does not contradict the stub routing result: the tasks and the instruments differ.

## 3. Target users and personas

One person was heard. Other roles are derived, and no interviews are invented.
- **Owner-operator who dictates (primary).** Voice and typed requests, several skills per request, no wish to learn skill names (R-A to R-D). Also the skill author who needs a gate verdict per change.
- **Plugin consumer (secondary).** ASSUMPTION: needs described skills beside other plugins, with no history.
- **Unattended agent session (secondary).** ASSUMPTION: needs activation from task text alone.
## 4. Strategic context

The owner requires activation from natural language and gate evidence before edits ship. The catalog spec owns listing availability. PR #7912 records a 200-character per-description cap and the Claude Code listing budget, initially report-only. #7914 owns task-level evaluation.

## 5. Solution overview

| Instrument | Result |
|---|---|
| Shared-budget probe | Listing share and visibility class by host |
| Frozen routing query sets | Correct, wrong, no-call and set-match rates |
| Visibility diagnostic | Whether an expected skill was absent, name-only, described or invoked |

Use a repeatable pool of other skills as a shared-listing control. Compare with aggregate observations from real sessions without recording private skill lists.

## 6. Success metrics

Primary: expected-set activation rate per host, model and condition (see parent PRD). Guardrails: each merge uses the applicable registered gates, each run records cost and the serving model, and no private prompt or other user's skill listing enters the repo. The diagnostic reports unknown when evidence does not establish a class.

## 7. User stories and requirements

**Epic hypothesis.** Realistic routing conditions and expected-set labels expose regressions that single-skill, lifted-cap queries miss. Measure the result before and after each candidate change.

### E1 Shared-budget probe

**M-01. Share of the real listing.** As the owner, I want the share of listing chars this repo's skills get, so caps come from measurement.
- Given the last 400 parsed Copilot sessions (2026-11-29), when the probe runs, then it prints chars and entries by location class per session, with a kept-description flag per entry.
- Given the output, when read, then it states how many of this repo's entries kept a description per host. Fill order is not name order (833 of 2,160 project-only sessions were name-sorted, 2026-11-28).

**M-02. Real default caps.** Per SPEC REQ-5, plus the following conditions.
- Given Claude Code (formula 8,000 chars for a 200,000-token window, REPORTED bundle reading 2.1.332, 2026-11-28; 30,000 live on the owner's machine), when the eval runs, then each cap is one labeled arm.
- Given Copilot (15,000 INFERRED, 30,000 DISPUTED, 2026-11-28), when the eval runs, then the arm uses the cap the owner chose and states it.
- Given a default-cap run, when it ends, then all planned rows (680 in the Sonnet two-arm run, 2026-11-26) exist, with correct rate split by described and name-only skills, per model.

**M-03. A listing shared with other skills.** As a plugin consumer, I want routing measured with other skills present.
- Given the debug line of 2026-11-28 (334 skills, 133,113 chars, 30,000 budget), when a shared listing is built, then the report counts this repo's skills that kept a description and that went name-only.
- ASSUMPTION: one machine (2026-11-29) stands in for consumers.

**M-04. Cold start.** As a plugin consumer on day one, I want routing measured with zero usage history.
- Given Claude Code over budget and zero history, when the listing is built, then the report names which of this repo's skills keep a description.
- Given one query set run cold and once warm, when compared, then the per-model correct-rate gap is reported. It gates nothing until G7 goes live.

### E2 Host budget evidence

**M-05. Record and check budget assumptions.** PR #7912 records Claude Code 2.1.332's measured budget and entry cost. This contributes to SPEC REQ-6. Check it against new host versions, other installed skill sources and the actual window. Distinguish report-only from enforced limits. The catalog workstream owns the implementation. Codex needs a measured design point.

### E3 Routing eval

**M-06. Cost record per run.** Per SPEC REQ-10, plus routing condition and served-model attribution.
- Given any run, when it ends, then the report holds requested and served models (serving-model attribution merged in #7916), query count, cap setting, token totals from the gateway log, and wall time, plus host version, arm, and the `listed` count.
- Given a missing field, when scored, then the run is unscoreable. Raw prompt text never enters the repo.

**M-07. Multi-skill requests.** As the owner, I want one request to activate several composing skills (R-C).
- Given queries with a labeled expected set, when scored, then a query is correct only if every expected skill is invoked and none outside the set.
- Given the record keeps only the first `Skill` call (`evals/skill-description-routing/README.md`), when the arm runs, then it records every `Skill` call in the turn. This harness change is a named dependency of G5 (section 9). Record the full trace for the composition arm.
- For a fold, register the expected parent skill set and the expected capabilities before scoring. A parent Skill call proves routing only. Run the real parent body on the composition fixture and grade each expected capability using an observable behavior or artifact fixed before scoring. C-06 passes only if both workflow and autonomy behavior occur; a stub or missing behavior evidence cannot pass the composition test. Report routing set-match and capability evidence separately.

**M-08. Dictation-noise variants.** As the owner who dictates, I want each dictated-style query paired with its typed form (R-B).
- Given a transform fixed before the run (lowercase, no slashes or punctuation, hyphens to spaces, a table of skill-name mis-hearings), when variants run, then correct and wrong rates are reported per model against the typed pair.
- Given a synthetic set, when reported, then it says synthetic noise clears only punctuation and name mangling. ASSUMPTION: the owner supplies real dictated prompts. None exist.

**M-09. No-match queries.** As the owner, I want a request that needs no skill to invoke none, so activation gains are not false activations.
- Given queries labeled "no skill expected", when scored, then false-activation rate is reported per model. ASSUMPTION: the 340-query set has none (2026-11-26).

**M-10. A Copilot CLI arm.** Per SPEC REQ-7, plus actual visibility classes.
- Given headless mode, when the arm runs, then the actual listing is recorded by visibility class. A first-entry stop rule is INFERRED, not established by the probe.
- The documented BYOK probe in `scripts/eval/README.md` ran `copilot -p` on Copilot CLI 1.0.89 (2026-09-24). Headless execution exists. OPEN QUESTION: whether the routing arm can obtain the actual listing and complete invocation trace. If it cannot, record why and mark the host row NOT RUN, never passed.

M-11 to M-13 (task outcomes, task cost and plain-task activation) belong to #7914. No separate gates or stories are defined here.

### E4 Visibility switch and diagnostic

**M-14. Visibility switch.** As the owner, I want a switch that restores full descriptions, to tell a listing cut from a model choice.
- Given a lifted-cap diagnostic eval, record the observed listing and whether every description shows. This is a test condition, not a host budget change or a shipped override.

**M-15. "Why did this skill not activate".** As the owner, I want to know whether a skill had a visible description in a session.
- Given a Claude debug log or Copilot session log, when I run it for one skill, then it prints one class: absent, name-only, described but not chosen, or invoked.
- Given "described but not chosen", when printed, then it names any selected skill, host and budget in effect. Do not infer why the model selected a skill or expose the private request.
- Given sampled non-activations, count unknown classifications separately. No unsupported cause is assigned.

**M-16. Gates register before scores.** As the owner, I want gates committed before any score exists.
- Given a registered gate file and its commit, when `score.py` runs, then it records that commit and prints no verdict if the file changed after the results file was created.

## 8. Proposed gates for registration before any score is read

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

**Rules.**
- Only G1 to G4 are existing routing gates. Report per host and model where supported. An unavailable host is NOT RUN.
- G5 to G8 are proposed, not in force. Their 0.03 margin reuses G1 and G2 and SPEC open question 4. The owner must accept the margins and absolute targets before the gates apply.
- The first run of each new query set establishes a baseline, not a pass verdict. Record repeat baseline spread.
- G5 applies to a change that affects multi-skill selection or composition; G6 to dictated selection; G7 to listing-affecting changes at default caps; G8 to changes that affect trigger scope. Include all applicable gates in a fold or description edit once those gates are registered and baselined.
- A gate changed after a score is read is void. Report the run as exploratory. Register a new gate before the next run.
- A skill that fails G4 keeps its base description, as the eval README states.
- These routing gates are not ADR-057's acceptance gate. Until the owner resolves applicability, a shipped change subject to both must pass both. #7914 owns the paired outcome gate.

## 9. Out of scope, dependencies, risks

**Out of scope.**
- Choosing additional folds, and the router, packs, and compact-entry epics (E5, E6, E8). This PRD measures routing only. It builds none.
- Which skills ship to Copilot, and any raised host budget (R-I). The owner decides.
- The CutList (E7). This PRD supplies its gate.

**Dependencies.**
- SPEC REQ-5 to REQ-10, and the gate from PR #7887.
- The harness in `evals/skill-description-routing/` (`route_cli.py`, `score.py`, `queries.json`).
- G5 depends on recording every Skill call, not only the first, in `route_cli.py` (M-07). A folded-capability composition pass also needs the real-body behavioral fixture in M-07; set-match alone cannot pass it.
- Gateway log read access for token totals. The eval README limits a run to two workers on a shared subscription.
- Real dictated samples from the owner, and Copilot listing and invocation evidence in the headless arm (availability of that evidence is unknown).
- The task benchmark and its evidence are owned by #7914, not a dependency for routing baselines.

**Risks.**
- **Anti-pattern: tuning descriptions to the eval's own queries.** Mitigation: freeze the query set before any edit, keep query authors blind to candidate text as the README does, and hold out a sample the description author never sees.
- **Anti-pattern: treating synthetic dictation as real speech.** Mitigation: label results synthetic.
- **Anti-pattern: moving a gate after a score.** Mitigation: M-16 and the void rule.
- Eval spend grows without a stop. Mitigation: M-06 and an owner stop per phase.
- Closed-source Copilot may leave cases unexplained. REPORTED: the 1.0.115 runtime holds `COPILOT_DYNAMIC_RETRIEVAL_SKILLS` and `COPILOT_EMBEDDING_ONLY_SKILLS`, behavior unread.

## 10. Open questions

- OPEN QUESTION: Which cap does the owner choose for the first scored run per host? Copilot is 15,000 INFERRED or 30,000 DISPUTED (2026-11-28).
- OPEN QUESTION: Does the documented Copilot headless path expose the listing and full invocation evidence the routing arm needs?
- OPEN QUESTION: Will the owner supply real dictated prompts, and how many?
- OPEN QUESTION: Does the owner accept the proposed margins in section 8, and what eval spend stop applies per phase?
- OPEN QUESTION: Do these gates or ADR-057, Acceptance Gate criterion 1 govern a shipped description change (section 8)?

## Self-assessment

- **Strongest section:** 8. Each new gate has a scope, query set, margin, and reason, and every invented number is labeled.
- **Weakest section:** 3. One voice. Two roles are derived.
- **Top assumptions to validate:** stub routing predicts real routing; synthetic dictation resembles real dictation; the harness can record several `Skill` calls.
- **Recommended next step:** the owner reviews the proposed margins, then baseline runs for the multi-skill and dictated sets are scheduled. Recommendation only.
