# PRD: Natural-language, voice, and multi-skill activation

| Field | Value |
|---|---|
| Status | Draft |
| Created | 2026-11-29 |
| Author | Richard Murillo, drafted with AI assistance |
| Tracking Issue | None filed. Related: #7779, #7801, #7887, epic #1944 |
| Parent | `PRD-skill-discovery-and-activation.md` |
| Related | `SPEC-skill-catalog-listing-caps.md`, `PRD-skill-activation-measurement.md` |

Evidence labels: VERIFIED (observed), REPORTED (stated by another session, not re-verified), INFERRED (derived), ASSUMPTION (no evidence yet). Tree anchor: `df26bfb752` (2026-11-29). Gap tags `ASSUMPTION:` and `OPEN QUESTION:` appear inline.

## 1. Executive summary

We are defining the required behavior for `project-toolkit` so that a person states a need in plain words, typed or dictated, and the right skill or skills activate. The person does not know skill names. One sentence can activate several independent skills, for example "autoplan full send \<TASK TO BE DONE\>". The owner rejected a design that hid skills behind explicit names, because it broke all three of these cases.

`SPEC-skill-catalog-listing-caps.md` covers the listing budget (can the model see the skill). This PRD covers what that spec does not: natural language, voice, and several skills in one request. It states observable behavior and the tests any mechanism must pass. It does not choose an architecture. The owner endorsed the gstack pattern and suitable folds on 2026-11-29. The parent records that direction.

Success is measured on the activation rung of the four-rung ladder (availability, activation, effectiveness, efficiency). No dictated or multi-skill baseline exists today (`Not measured`). Targets are `THRESHOLD: owner sets` or come from the gates in `PRD-skill-activation-measurement.md`.

## 2. Problem statement

### Who has this problem

The owner-operator, who dictates requests into the prompt window, and by implication any plugin consumer or unattended session that gives no skill name. Only the owner was heard. No other user was interviewed. ASSUMPTION: consumers and unattended runs share the need.

### What the problem is

Hosts show the model a listing of skills and the model picks. Past the budget, skills lose their description and appear by name only. A design that answers this by hiding skills makes the user type exact names. Typing names fails for three reasons: a person cannot name several skills at once in that syntax, dictation produces no slashes and may mangle names, and a new user does not know the names.

### Why it hurts

- A request in plain words may run with no skill at all. Tokens are spent either way (owner-reported 400M tokens an hour, 2026-11-25).
- Only one of two needed skills may fire.
- An unattended session has no person to retype a name. A missed activation is silent.

### Evidence

- Owner statements, section 3 (VERIFIED as quotes).
- The evidence for #7914 shows zero Skill calls across 330 Sonnet-only toolkit runs at `2bec8b73e2` (2026-11-28). Prior counts mixed serving models. This PRD concerns routing and composition, not the paired task outcome.
- REPORTED (2026-11-28): 63 of 104 skills had zero model-initiated calls between 2026-11-15 and 2026-11-28. Slash-invoked calls are not counted, so this is a lower bound.
- VERIFIED: the routing eval of record (`evals/reports/skill-description-routing-2026-11-26.md`) used single-skill queries only. Its correct rate was 0.947 (`claude-sonnet-5-5`) and 0.962 (`claude-opus-5-5`) after shortening, with the cap lifted to 80,000. The cited routing eval includes neither dictated nor multi-skill queries.

## 3. Target users and the owner's words

### Personas (roles, no names)

- P1 Owner-operator who dictates. Evidence: the quotes below. Source of the requirements, so not an independent check.
- P2 Plugin consumer in another repo. ASSUMPTION: needs match P1. Has no usage history in the first session.
- P3 Unattended agent session. ASSUMPTION: a recurring use. No human corrects a wrong pick.
- P4 Skill author. Needs to know where trigger phrases live.

### Verbatim quotes that establish the requirements

- 2026-11-28, on a design that hid most skills and required invoking them by name: "that seems... like a choice. so I can't say \"autoplan full send \<TASK TO BE DONE\>\" because I'd need to invoke the skill? but I can't invoke multiple skills this way"
- 2026-11-28, same design: "also doesn't work if I'm voice dictating into the prompt window"
- 2026-11-28, closing the point: "maybe a bad example, autoplan and full-send skills, but the issue is the same. so your design is rejected."
- 2026-11-28, goal statement: "success looks like each harness is under their respective budgets, effectiveness is measured, and skills activate as expected to achieve the outcomes."
- 2026-11-25, on cost: "Efficiency is everything. Can't compromise effectiveness on tasks. No sacred cows."
- 2026-11-28, first open direction: "you are going to need to reduce the total number of skills. for example, autoplan and full send may need to merge."
- 2026-11-28, second open direction, immediately after: "or, we keep things separated, and we use tricks like gstack does"
- 2026-11-29, on engineering skill activation and the pattern: "they should fire on their own." and "we can use gstack's pattern and load-time injection for claude"

### Requirements this PRD owns

- R-A: natural language is the interface; no mandatory slash command or exact name.
- R-B: voice dictation is first-class; the text has no slashes and may mangle names.
- R-C: one request can activate several independent skills that compose.
- R-D: a user need not know internal skill names.

Constraints from other requirements: R-E (each host under its own budget), R-F (evals gate any change), R-G (passive cost matters), R-I (the owner alone decides which skills ship to Copilot and any budget raise).

## 4. Strategic context

- Goal: the owner's goal statement above. This PRD serves the "skills activate as expected" clause.
- Market sizing and competitor analysis are skipped on purpose. This is an open-source developer tool with one known owner-user. The brief forbids sizing, pricing, and competitor-sales content. A technique seen in a public repo (gstack) is evidence about mechanisms, not a competitor comparison.
- Why now:
  - The owner rejected the hidden-skill design on 2026-11-28, so the requirement is explicit and no spec covers it.
  - The listing gate merged in #7887. #7912 records the 200-character cap and the Claude Code budget. Routing at real caps and composition remain unmeasured in the cited routing eval.
  - The catalog workstream owns the folds and description cuts. This PRD gives those changes interface tests.
- Hosts differ. Claude Code can add context on every prompt through a `UserPromptSubmit` hook. Copilot config-file prompt-submit hooks cannot add context (output dropped). Copilot's `sessionStart` hook can add context once per session. All three are VERIFIED from docs.

### Budget facts that bound the options

- Shipped catalog at `b79eebd5f4` (2026-11-29): 103 Copilot skills at 42,419 modeled listing chars, and 104 Claude skills at 35,334 modeled plugin listing chars. Claude Code room for the plugin is 20,863 under #7912.
- Copilot budget: about 15,000 chars (VERIFIED lower bound, INFERRED upper bound). Upstream sources disagree between 15,000 and 30,000.
- Claude Code live budget on the owner's machine: 30,000 chars, shared with 334 skills from all sources (133,113 chars, 2026-11-28).
- Over budget on Copilot, a skill is listed by name only. On Claude Code, usage score ranks skills, so a new user and a rarely used skill lose first.

## 5. Solution overview (solution-neutral)

### Required behavior

1. A person states a need in plain words. The text may come from speech-to-text.
2. The model selects zero, one, or several skills based on the meaning of the request.
3. Every selected skill loads and acts in the same request. One activation does not block another.
4. A skill the host lists by name only can still be selected when the request matches its job.
5. An explicit name or slash still works. It is an extra path, never the only one.
6. The behavior is the same on Claude Code, Codex and Copilot CLI, or the gap is recorded.

### Request flow

User text (typed or dictated) -> host listing and any added context reach the model -> model selects skills -> selected skill bodies load -> work proceeds. A mechanism may act at the listing step, at the added-context step, or at the selection step. This PRD does not say which.

### Candidate mechanisms from the opportunity solution tree

The parent PRD holds the measured budget model and candidate sizes. Candidate mechanisms must pass the interface tests in section 7. None of these options has a measured voice or multi-skill routing score in the cited eval.

| Mechanism | Interface concern | Evidence needed |
|---|---|---|
| Compact descriptions with full bodies | Keep meaning at the point of selection | Routing gates |
| Fold capabilities into references | A plain request still reaches the right parent and behavior | Expected capability and composition tests |
| Root router | The model must select the router without an exact name, and can reach several independent skills | Composition tests |
| Load-time context injection | Works after a skill loads; does not explain initial activation | Host-specific probe and #7914 activation test |
| Host hook that adds context | Conflicts with ADR-130 if used for plugin instructions | Owner decision and architecture review before any implementation |
| Name-only entry or optional pack | May repeat the rejected design | Availability and no-name test for all moved capabilities |

### Direction of record

The owner endorsed suitable folds and the gstack pattern on 2026-11-29. See the parent PRD. The useful pattern is compact descriptions, skill bodies and helper scripts, and load-time injection for Claude Code. A default that requires typed names for most skills does not meet R-A through R-D. The owner also stated that all skills can be user-invoked. Explicit invocation remains supported.

## 6. Requirements as user stories

All criteria describe observable behavior. "Skill invoked" means the host's normal skill path ran for that skill. Rates and margins are `THRESHOLD: owner sets` or come from the gates in `PRD-skill-activation-measurement.md`.

**C-01. Plain request, no skill name.** As an owner-operator, I want a plain request to run the right skill, so that I never learn skill names.
- Given a query with no slash and no skill name, when the model answers, then the expected skill is invoked with no extra user step.
- Given the 121 paraphrase queries in the routing eval, when they run at the default cap, then the correct rate per model is reported on its own. Target: THRESHOLD: owner sets.

**C-02. Dictated request with no slash.** As an owner-operator, I want transcribed speech with no punctuation or slash to route like the typed request.
- Given a dictated-style transcript and its typed equivalent, when both run, then the same skill is invoked for both.
- Given a set of such pairs, then the dictated correct rate is within THRESHOLD: owner sets of the typed rate.

**C-03. Mangled or split skill name.** As an owner-operator, I want a mis-heard name to still reach the skill whose job matches.
- Given a transcript where a skill name is split ("auto plan") or mangled, when the model selects, then the skill whose job matches the request is invoked. Rate: THRESHOLD: owner sets.
- Given the same transcript, then no unrelated skill is invoked in its place.

**C-04. Homophone.** As an owner-operator, I want a homophone for a skill word to route the same way.
- Given a transcript that replaces a trigger word with a homophone, when it runs, then the expected skill is invoked. Rate: THRESHOLD: owner sets.
- ASSUMPTION: the real mis-hearings come from the owner's own dictation. None is recorded yet.

**C-05. Two independent skills, one sentence.** As an owner-operator, I want two independent skills from one sentence.
- Given a sentence that needs skill X and skill Y, when the turn runs, then both are invoked in the same request.
- Given that sentence, then the query scores correct only if every expected skill is invoked and none outside the set is.
- Given two skills whose descriptions both match, then neither activation blocks the other.

**C-06. Workflow skill plus autonomy mode.** As an owner-operator, I want "autoplan full send \<TASK\>" to activate the workflow and the autonomy mode.
- Given that sentence typed, and the same words dictated with no slashes, when it runs, then the workflow behavior and the autonomy behavior both occur in the same request.
- Given a design that folds the pair into one skill, then the autonomy behavior still occurs. Folding does not remove the behavior.

**C-07. Three skills in one request.** As an owner-operator, I want three skills from one request.
- Given a request that needs skills X, Y, and Z, when it runs, then all three are invoked and none outside the set.
- Given a three-skill set, then the eval reports correct rate for sets of one, two, and three on separate lines.

**C-08. Only one of two needs has a matching skill.** As an owner-operator, I want the model to use the skill that exists and not invent a match for the other.
- Given a request with two needs and a skill for only one, when it runs, then the matching skill is invoked.
- Given that request, then no skill is invoked for the unmatched need, and the answer says that part has no skill.

**C-09. Explicit name still works.** As a user who knows a name, I want to use it.
- Given a request that names a skill, with or without a slash, when it runs, then that skill is invoked.
- Given an explicit name plus a plain-language second need, then both are honored.

**C-10. Skill listed by name only.** As a plugin consumer, I want a skill with no visible description to run when my request matches its job.
- Given a skill the host lists by name only, when a request matches its job, then it is invoked at a rate reported separately from described skills, per model and host. Rate: THRESHOLD: owner sets.
- The report of 2026-11-26 covers 121 skill stubs (and 121 paraphrase queries, a separate count). Its default-cap after arm shows 71 of 121 stub descriptions, so 50 stubs lack descriptions.

**C-11. First session, no usage history.** As a new plugin consumer, I want skills to activate in my first session.
- Given a fresh install with no usage history on Claude Code, when the first plain request arrives, then the matching skill is invoked at a rate within THRESHOLD: owner sets of the established-install rate.
- ASSUMPTION: consumers beyond the owner exist.

**C-12. Unattended session, no human to correct.** As an unattended session, I want to pick correctly with no one to retype a name.
- Given a task text with no slash and no human present, when the session runs, then the expected skills are invoked without a prompt for input.
- Given a wrong pick, then the run records which skill was invoked, so a reviewer can see the miss. A missed activation is not silent.

**C-13. Same behavior across hosts or a recorded gap.** As a plugin consumer, I want the same activation on Claude Code, Codex and Copilot CLI.
- Given the same query set on each supported host at each host's real cap, when results are compared, then each query shows the same invoked skills, or the difference is listed as a host gap with its cause.
- Given a mechanism that works on one host only, then the gap is named (for example, per-prompt hook on Claude Code only) and tracked as an open item.

## 7. Non-negotiable tests for any proposed mechanism

These three tests sank the rejected design. A design review applies them to every mechanism, including the owner's two directions.

- [ ] **Test 1, no names (R-A, R-D).** A plain request with no skill name and no slash reaches the right skill. No step needs the user to know an internal name.
  - [ ] Every skill the design routes to stays model-invocable. A hidden skill that needs a typed name fails.
  - [ ] A first-time user with no history passes.
- [ ] **Test 2, dictation (R-B).** A transcript with no slashes, a split name, a mangled name, or a homophone reaches the right skill.
  - [ ] Nothing in the path needs punctuation or exact spelling.
  - [ ] The mis-hearing aliases live somewhere stated, and their cost is counted against the budget.
- [ ] **Test 3, several skills (R-C).** One sentence activates several independent skills in the same request.
  - [ ] The user does not name skills one by one.
  - [ ] One activation does not exclude another.
  - [ ] A design that folds a pair still lets other independent pairs and triples compose.

A mechanism that fails any box does not go forward. An unknown box stays unknown until a threshold is registered and the relevant eval runs. A fold maps expected skills to expected capabilities before the run, so merging two skills cannot earn a pass merely by renaming the target. See the measurement PRD.

## 8. Success metrics

Rung: activation. Gates G1 to G4 (pre-registered): G1 per-model correct-rate delta at least -0.03; G2 wrong-rate delta at most +0.03; G3 sign test; G4 per skill, at most 1 fewer correct run summed over both models.

| Metric | Baseline | Target |
|---|---|---|
| Correct rate, single-skill queries, all descriptions shown | 0.947 (`claude-sonnet-5-5`), 0.962 (`claude-opus-5-5`), 340 queries, 2026-11-26 | Hold G1 to G4 |
| Correct rate at the default cap | Not measured (run stopped at 202 of 680 rows, 2026-11-26). See `PRD-skill-activation-measurement.md` | THRESHOLD: owner sets |
| Correct rate on dictated queries | Not measured. See `PRD-skill-activation-measurement.md` | THRESHOLD: owner sets |
| Correct rate on multi-skill queries (all expected, none extra) | Not measured. See `PRD-skill-activation-measurement.md` | THRESHOLD: owner sets |
| Correct rate on name-only skills | Not measured | THRESHOLD: owner sets |
| Plain-task activation and delivered outcomes | #7914 | #7914 owns the gate |
| Host parity | Not measured (Copilot not run) | Defer to `PRD-skill-activation-measurement.md` |

Guardrails: each host stays within the listing budget (R-E); edits pass applicable eval gates (R-F); effectiveness and cost satisfy the owner bar in #7914 (R-G).

## 9. Out of scope, dependencies, and risks

### Out of scope

- The listing budget, the gate, the CutList, and description shortening. `SPEC-skill-catalog-listing-caps.md` owns them.
- Measurement design and eval tooling. `PRD-skill-activation-measurement.md` owns it.
- Changing the approved fold scope, deciding which skills ship to Copilot, and raising any host budget. The owner decides (R-I).
- Host-specific implementation, including Codex. The parent records the host priority.
- Market sizing, pricing, and competitor comparison.
- Resolve-rate and cost-per-task outcomes (effectiveness and efficiency rungs).

### Dependencies

- A dictated-request corpus, collected from the owner's own dictation. None exists today.
- Expected-skill and expected-capability labels for multi-skill queries.
- A default-cap eval and a Copilot arm (REQ-5 and REQ-7 of `SPEC-skill-catalog-listing-caps.md`).
- The catalog workstream's approved fold mapping and the program activation spec in #7914.

### Risks

| Risk | Effect | Mitigation |
|---|---|---|
| Anti-pattern: stuff voice aliases and trigger prose into every description | Breaks the listing budget and the gate | Keep aliases in one place and count their cost |
| Anti-pattern: adopt a gstack-style default of a few auto-invoked skills with the rest typed | Violates R-A, R-B, R-D | Reject at design review (section 7) |
| Anti-pattern: hide skills to save chars | Repeats the rejected design | Test 1 box on model-invocable |
| Shorter descriptions drop the trigger clause | The model skips the skill (reported gstack regression on "review my changes" (2026-11-27)) | Gate every edit on G1 to G4 |
| Per-prompt hook text varies by prompt | The 91% cached-input share (owner, 2026-11-25) may fall | Measure cached-input share before and after |
| Synthetic dictation does not match real dictation | Wrong evidence | Owner records a small real set |
| Mechanism works on one host only | Parity gap | Record it (C-13) |

## 10. Open questions

- OPEN QUESTION: What does speech-to-text actually produce for the owner's skill names? No sample exists.
- OPEN QUESTION: What is the true Copilot budget, 15,000 or 30,000?
- OPEN QUESTION: Do `COPILOT_DYNAMIC_RETRIEVAL_SKILLS` and `COPILOT_EMBEDDING_ONLY_SKILLS` change selection? Behavior is unread.
- OPEN QUESTION: Which skill pairs and triples co-occur in real requests? The evidence has no pair data.
- OPEN QUESTION: Does text added at Copilot session start count against the listing budget?
- OPEN QUESTION: What share of requests are dictated, and what share are unattended? (ASSUMPTION: both recur.)
- OPEN QUESTION: What numeric thresholds does the owner set for the rows marked `THRESHOLD: owner sets`?

## Self-assessment

- Strongest section: section 7. It turns the owner's three reasons into a checklist a review can apply.
- Weakest section: section 8. Only one baseline exists for this capability, and it covers single-skill queries with the cap lifted. Dictated, multi-skill, default-cap, and host-parity baselines are `Not measured`.
- Top assumptions to validate: a real dictation sample resembles the synthetic set; consumers beyond the owner exist; the Copilot budget is 15,000.
- Evidence limits: one customer voice. The task-activation evidence belongs to #7914.
- Recommendation (a recommendation, not a decision): register and run the dictated and multi-skill sets against the baseline and any approved candidate at the real cap.
