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

We are defining the required behavior for `project-toolkit` so that a person states a need in plain words, typed or dictated, and the right skill or skills activate. The person does not know skill names. One sentence can activate several independent skills, for example "autoplan full send <TASK TO BE DONE>". The owner rejected a design that hid skills behind explicit names, because it broke all three of these cases.

`SPEC-skill-catalog-listing-caps.md` covers the listing budget (can the model see the skill). This PRD covers what that spec does not: natural language, voice, and several skills in one request. It states observable behavior and the tests any mechanism must pass. It does not choose an architecture. The owner has two open structural directions and has not chosen.

Success is measured on the activation rung of the four-rung ladder (availability, activation, effectiveness, efficiency). No dictated or multi-skill baseline exists today (`Not measured`). Targets are `THRESHOLD: owner sets` or come from the gates in `PRD-skill-activation-measurement.md`.

## 2. Problem statement

### Who has this problem

The owner-operator, who dictates requests into the prompt window, and by implication any plugin consumer or unattended session that gives no skill name. Only the owner was heard. No other user was interviewed. ASSUMPTION: consumers and unattended runs share the need.

### What the problem is

Hosts show the model a listing of skills and the model picks. Past the budget, skills lose their description and appear by name only. A design that answers this by hiding skills makes the user type exact names. Typing names fails for three reasons: a person cannot name several skills at once in that syntax, dictation produces no slashes and may mangle names, and a new user does not know the names.

### Why it hurts

- A request in plain words may run with no skill at all. Tokens are spent either way (400M tokens an hour, 2026-11-25).
- Only one of two needed skills may fire.
- An unattended session has no person to retype a name. A missed activation is silent.

### Evidence

- Owner statements, section 3 (VERIFIED as quotes).
- REPORTED, not re-verified (a separate session on 2026-11-28; no committed record in this repository as of 2026-11-29): on 45 SWE-bench-style tasks, a skill activated on 1 of 45 tasks with 67 of 104 descriptions visible and 2 of 45 with 104 of 104 visible. Whether those tasks needed a skill is not labeled.
- REPORTED (2026-11-28): 63 of 104 skills had zero model-initiated calls between 2026-11-15 and 2026-11-28. Slash-invoked calls are not counted, so this is a lower bound.
- VERIFIED: the routing eval of record (`evals/reports/skill-description-routing-2026-11-26.md`) used single-skill queries only. Its correct rate was 0.947 (`claude-sonnet-5-5`) and 0.962 (`claude-opus-5-5`) after shortening, with the cap lifted to 80,000. No dictated query and no multi-skill query has been measured.

## 3. Target users and the owner's words

### Personas (roles, no names)

- P1 Owner-operator who dictates. Evidence: the quotes below. Source of the requirements, so not an independent check.
- P2 Plugin consumer in another repo. ASSUMPTION: needs match P1. Has no usage history in the first session.
- P3 Unattended agent session. ASSUMPTION: a recurring use. No human corrects a wrong pick.
- P4 Skill author. Needs to know where trigger phrases live.

### Verbatim quotes that establish the requirements

- 2026-11-28, on a design that hid most skills and required invoking them by name: "that seems... like a choice. so I can't say \"autoplan full send <TASK TO BE DONE>\" because I'd need to invoke the skill? but I can't invoke multiple skills this way"
- 2026-11-28, same design: "also doesn't work if I'm voice dictating into the prompt window"
- 2026-11-28, closing the point: "maybe a bad example, autoplan and full-send skills, but the issue is the same. so your design is rejected."
- 2026-11-28, goal statement: "success looks like each harness is under their respective budgets, effectiveness is measured, and skills activate as expected to achieve the outcomes."
- 2026-11-25, on cost: "Efficiency is everything. Can't compromise effectiveness on tasks. No sacred cows."
- 2026-11-28, first open direction: "you are going to need to reduce the total number of skills. for example, autoplan and full send may need to merge."
- 2026-11-28, second open direction, immediately after: "or, we keep things separated, and we use tricks like gstack does"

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
  - The listing gate merged on 2026-11-29 (PR #7887). Availability is measured. Activation is not.
  - A separate session owns the CutList (target about 66 to 70 skills, REPORTED 2026-11-28). Structure decisions will land soon. This PRD gives them a test to pass.
- Hosts differ. Claude Code can add context on every prompt through a `UserPromptSubmit` hook. Copilot config-file prompt-submit hooks cannot add context (output dropped). Copilot's `sessionStart` hook can add context once per session. All three are VERIFIED from docs.

### Budget facts that bound the options

- Shipped catalog at `df26bfb752` (2026-11-29): 103 Copilot skills at 42,419 listing chars, and 104 Claude skills at 33,669 listing chars (bare names).
- Copilot budget: about 15,000 chars (VERIFIED lower bound, INFERRED upper bound). Upstream sources disagree between 15,000 and 30,000.
- Claude Code live budget on the owner's machine: 30,000 chars, shared with 334 skills from all sources (133,113 chars, 2026-11-28).
- Over budget on Copilot, a skill is listed by name only. On Claude Code, usage score ranks skills, so a new user and a rarely used skill lose first.

## 5. Solution overview (solution-neutral)

### Required behavior

1. A person states a need in plain words. The text may come from speech-to-text.
2. The model selects zero, one, or several skills based on the meaning of the request.
3. Every selected skill loads and acts in the same turn. One activation does not block another.
4. A skill the host lists by name only can still be selected when the request matches its job.
5. An explicit name or slash still works. It is an extra path, never the only one.
6. The behavior is the same on Claude Code and Copilot CLI, or the gap is recorded.

### Request flow

User text (typed or dictated) -> host listing and any added context reach the model -> model selects skills -> selected skill bodies load -> work proceeds. A mechanism may act at the listing step, at the added-context step, or at the selection step. This PRD does not say which.

### Candidate mechanisms from the opportunity solution tree

Source: the opportunity solution tree in `.project-toolkit/analysis/skill-discovery-activation-discovery-2026-11-29.md`, which holds all 17 solutions. This table keeps the rows that bear on the three tests. The structural options, their budget arithmetic, and the owner decision briefs live in the parent PRD. Fit figures are INFERRED and are "this repo alone". Arithmetic basis: a Copilot entry costs 93 chars of markup plus a 15-char name plus the description; a Claude Code entry costs about 19.3 chars plus the description (bare names, `df26bfb752`, 2026-11-29). "Unknown" means no evidence yet. The table scores each mechanism alone. Combined effects are unmeasured. No row is ranked and none is chosen.

| Mechanism | Works without skill names | Works when dictated | Several skills in one request | Copilot listing cost at 15,000 | Claude Code listing cost at 30,000 | Riskiest assumption |
|---|---|---|---|---|---|---|
| Status quo (control) | Unknown (cap lifted in the only eval) | Unknown | Unknown | 42,419 chars at df26bfb752 (2026-11-29), over | 33,669 chars at df26bfb752 (2026-11-29), over | Default-cap routing matches lifted-cap routing |
| Fold into lifecycle skills (direction 1) | Unknown | Unknown | Unknown: autonomy becomes a reference | 13 skills at 1,024 chars: 14,716 (fits), INFERRED, df26bfb752 (2026-11-29) | 13 skills: 13,563 (fits), INFERRED | A model finds a folded capability from about 130 description chars |
| Keep separate, compact entries (direction 2) | Unknown: trigger clause kept | Unknown: aliases need a home | Unknown: no structural block | 103 skills at 260 bytes: 36,359 (over), df26bfb752 (2026-11-29); 42 skills: 14,826 (fits), INFERRED | 104 skills: 27,487 (fits), INFERRED | Lead sentence plus trigger clause holds the gates |
| Root router skill (routing rules, voice aliases) | Unknown: only if invoked first and routed skills stay model-invocable | Unknown | Unknown: a router can name several skills | Adds 353 to 1,132 chars (one entry) | Adds 264 to 1,043 chars (one entry) | The model invokes the router first |
| Claude Code per-prompt hook | Unknown | Unknown: sees raw dictated text | Unknown | Not applicable | 0 listing chars; per-prompt tokens unknown (ASSUMPTION) | Hints pay for per-prompt tokens without cutting the cached-input share |
| Copilot session-start hook | Unknown: static, cannot see the prompt (INFERRED) | Unknown: aliases in static text | Unknown | 0 listing chars; budget effect unknown | Not applicable | Static text changes later routing |
| Composition modes (autonomy as a mode of a workflow skill) | Unknown: mode words need a home | Unknown | Unknown: workflow plus autonomy only | Saves about 412.5 per mode, less the added clause | Saves about 323.7 per mode, less the clause | The model applies a mode word to the skill it picked |
| Merge co-occurring pairs | Unknown | Unknown | Unknown: the pair is no longer two skills | Saves about 412.5 per merge, less growth | Saves about 323.7 per merge, less growth | Co-occurring pairs are the real pattern (no pair data) |
| Read Copilot retrieval flags (`COPILOT_DYNAMIC_RETRIEVAL_SKILLS`, `COPILOT_EMBEDDING_ONLY_SKILLS`) | Unknown (ASSUMPTION: may improve) | Unknown | Unknown | Unknown: the cap may not bind (ASSUMPTION) | Not applicable | Flags change selection (REPORTED strings, behavior unread) |
| REJECTED: hide most skills, route through a few entry skills, invoke by name | Fails: needs exact names | Fails: dictation cannot produce the syntax | Fails: a user cannot name several skills | Not measured | Not measured | Not applicable |

Owner's three reasons for rejecting the last row: (1) hidden skills need explicit invocation by name, which breaks R-A and R-D; (2) a user cannot name several skills in one request, which breaks R-C; (3) dictation cannot produce the syntax, which breaks R-B.

### Open directions (not chosen)

- Direction 1: fold most skills into lifecycle skills (spec, plan, build, test, review, ship, and a future land skill) and their references.
- Direction 2: keep skills separate and use compact catalog entries and a router, as gstack does.
- The owner has not chosen. Both must pass the tests in section 7. A fold of autoplan and full-send into one skill turns the owner's example into a one-skill request, so a fold must still allow two skills in one request for other pairs.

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
- Given a sentence that needs skill X and skill Y, when the turn runs, then both are invoked in the same turn.
- Given that sentence, then the query scores correct only if every expected skill is invoked and none outside the set is.
- Given two skills whose descriptions both match, then neither activation blocks the other.

**C-06. Workflow skill plus autonomy mode.** As an owner-operator, I want "autoplan full send <TASK>" to activate the workflow and the autonomy mode.
- Given that sentence typed, and the same words dictated with no slashes, when it runs, then the workflow behavior and the autonomy behavior both occur in the same turn.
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
- Given the 2026-11-26 report, where 71 of 121 descriptions showed after the diet, then 50 skills were name-only (arithmetic from that report).

**C-11. First session, no usage history.** As a new plugin consumer, I want skills to activate in my first session.
- Given a fresh install with no usage history on Claude Code, when the first plain request arrives, then the matching skill is invoked at a rate within THRESHOLD: owner sets of the established-install rate.
- ASSUMPTION: consumers beyond the owner exist.

**C-12. Unattended session, no human to correct.** As an unattended session, I want to pick correctly with no one to retype a name.
- Given a task text with no slash and no human present, when the session runs, then the expected skills are invoked without a prompt for input.
- Given a wrong pick, then the run records which skill was invoked, so a reviewer can see the miss. A missed activation is not silent.

**C-13. Same behavior on both hosts or a recorded gap.** As a plugin consumer, I want the same activation on Claude Code and Copilot CLI.
- Given the same query set on both hosts at each host's real cap, when results are compared, then each query shows the same invoked skills, or the difference is listed as a host gap with its cause.
- Given a mechanism that works on one host only, then the gap is named (for example, per-prompt hook on Claude Code only) and tracked as an open item.

## 7. Non-negotiable tests for any proposed mechanism

These three tests sank the rejected design. A design review applies them to every mechanism, including the owner's two directions.

- [ ] **Test 1, no names (R-A, R-D).** A plain request with no skill name and no slash reaches the right skill. No step needs the user to know an internal name.
  - [ ] Every skill the design routes to stays model-invocable. A hidden skill that needs a typed name fails.
  - [ ] A first-time user with no history passes.
- [ ] **Test 2, dictation (R-B).** A transcript with no slashes, a split name, a mangled name, or a homophone reaches the right skill.
  - [ ] Nothing in the path needs punctuation or exact spelling.
  - [ ] The mis-hearing aliases live somewhere stated, and their cost is counted against the budget.
- [ ] **Test 3, several skills (R-C).** One sentence activates several independent skills in the same turn.
  - [ ] The user does not name skills one by one.
  - [ ] One activation does not exclude another.
  - [ ] A design that folds a pair still lets other independent pairs and triples compose.

A mechanism that fails any box does not go forward. An unknown box needs an eval from `PRD-skill-activation-measurement.md` before the mechanism is judged.

## 8. Success metrics

Rung: activation. Gates G1 to G4 (pre-registered): G1 per-model correct-rate delta at least -0.03; G2 wrong-rate delta at most +0.03; G3 sign test; G4 per skill, at most 1 fewer correct run summed over both models.

| Metric | Baseline | Target |
|---|---|---|
| Correct rate, single-skill queries, all descriptions shown | 0.947 (`claude-sonnet-5-5`), 0.962 (`claude-opus-5-5`), 340 queries, 2026-11-26 | Hold G1 to G4 |
| Correct rate at the default cap | Not measured (run stopped at 202 of 680 rows, 2026-11-26). See `PRD-skill-activation-measurement.md` | THRESHOLD: owner sets |
| Correct rate on dictated queries | Not measured. See `PRD-skill-activation-measurement.md` | THRESHOLD: owner sets |
| Correct rate on multi-skill queries (all expected, none extra) | Not measured. See `PRD-skill-activation-measurement.md` | THRESHOLD: owner sets |
| Correct rate on name-only skills | Not measured | THRESHOLD: owner sets |
| Share of tasks where a skill activates | 1 of 45 (67 of 104 shown) and 2 of 45 (104 of 104 shown), REPORTED 2026-11-28 | THRESHOLD: owner sets |
| Host parity | Not measured (Copilot not run) | Defer to `PRD-skill-activation-measurement.md` |

Guardrails: listing chars stay at or under each host budget (R-E; today 42,419 and 33,669 at `df26bfb752` (2026-11-29)); effectiveness does not drop (R-F); passive and per-prompt token cost is recorded (R-G).

## 9. Out of scope, dependencies, and risks

### Out of scope

- The listing budget, the gate, the CutList, and description shortening. `SPEC-skill-catalog-listing-caps.md` owns them.
- Measurement design and eval tooling. `PRD-skill-activation-measurement.md` owns it.
- Choosing between direction 1 and direction 2, deciding which skills ship to Copilot, and raising any host budget. The owner decides (R-I).
- Hosts other than Claude Code and Copilot CLI. No data exists (ASSUMPTION: unmeasured).
- Market sizing, pricing, and competitor comparison.
- Resolve-rate and cost-per-task outcomes (effectiveness and efficiency rungs).

### Dependencies

- A dictated-request corpus, collected from the owner's own dictation. None exists today.
- Expected-skill labels for multi-skill queries and for the 45-task set (2026-11-28).
- A default-cap eval and a Copilot arm (REQ-5 and REQ-7 of `SPEC-skill-catalog-listing-caps.md`).
- The owner's structural decision (R-H) before a mechanism is built.

### Risks

| Risk | Effect | Mitigation |
|---|---|---|
| Anti-pattern: stuff voice aliases and trigger prose into every description | Breaks the listing budget and the gate | Keep aliases in one place and count their cost |
| Anti-pattern: adopt a gstack-style default of a few auto-invoked skills with the rest typed | Violates R-A, R-B, R-D | Reject at design review (section 7) |
| Anti-pattern: hide skills to save chars | Repeats the rejected design | Test 1 box on model-invocable |
| Shorter descriptions drop the trigger clause | The model skips the skill (gstack regression on "review my changes") | Gate every edit on G1 to G4 |
| Per-prompt hook text varies by prompt | The 91% cached-input share (owner, 2026-11-25) may fall | Measure cached-input share before and after |
| Synthetic dictation does not match real dictation | Wrong evidence | Owner records a small real set |
| Mechanism works on one host only | Parity gap | Record it (C-13) |

## 10. Open questions

- OPEN QUESTION: Which direction does the owner choose (R-H), or a mix?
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
- Evidence limits: one customer voice. The activation counts (1 of 45, 2 of 45, 2026-11-28) are REPORTED and not re-verified.
- Recommendation (a recommendation, not a decision): before choosing a direction, run the measurement PRD's dictated and multi-skill query sets against the status quo and both directions at the real cap. The owner decides after that.
