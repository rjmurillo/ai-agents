# Skill discovery and activation under host listing budgets: discovery analysis

Date: 2026-11-29
Tree: `df26bfb752`
Method: product-management discovery frameworks applied to one evidence brief. No user interviews beyond the owner's recorded words.

Labels: VERIFIED (observed in a session), REPORTED (stated by another session, not re-verified), INFERRED (derived, not observed), ASSUMPTION (no evidence yet). Figures computed here from measured numbers are INFERRED. Each count carries `df26bfb752 (2026-11-29)` or its own ISO date on the same line.

This file is the evidence companion of three PRDs. The PRDs carry the acceptance criteria.

## 1. Summary

At `df26bfb752` (2026-11-29) the shipped Copilot tree lists 103 skills in 42,419 chars against a budget of about 15,000 (INFERRED). The shipped Claude tree lists 104 skills in 33,669 bare-name chars against 30,000 on the owner's machine. Fit is only part of the problem: a reported agent run activated a skill on 2 of 45 tasks with all 104 descriptions visible (REPORTED, 2026-11-28). The owner requires natural language, voice dictation, several skills per request, and measured effectiveness (R-A to R-G). Two structural directions stay open (R-H). This analysis recommends framing the problem as activation from plain requests, with availability as a hard constraint and outcome per token as the success measure. It scores 17 solutions, orders eight epics, and reserves three decisions for the owner.

## 2. Problem framing

Three candidate statements, low to high altitude. The only customer voice is the owner's.

| Altitude | Statement | Evidence | Would falsify it |
|---|---|---|---|
| 1. Availability | The host drops descriptions past its budget, so the model cannot choose a skill it cannot see. | Copilot: 103 skills, 42,419 chars at 93 markup (VERIFIED, `df26bfb752` 2026-11-29). Claude Code: 334 skills, 133,113 chars against 30,000 (VERIFIED, 2026-11-28). | With 104 of 104 descriptions visible, activation was 2 of 45 against 1 of 45 with 67 visible (REPORTED, 2026-11-28). Counter: routing was 0.953 and 0.962 with all descriptions shown (2026-11-26). |
| 2. Activation from natural language | A user who speaks or types a plain request cannot rely on the right skill or skills firing. | Routing eval: 340 queries, 121 skills, stub bodies, single-skill only (2026-11-26). REPORTED: 63 of 104 skills had zero model-initiated calls and the top 10 made 87.9% of calls (2026-11-15 to 2026-11-28, lower bounds). | A labeled realistic set, voice-style and multi-skill queries included, routes at the single-skill rate. Or the 45 tasks needed no skill. Or voice-style noise does not lower routing. |
| 3. Outcome per token | The owner pays quota on several subscriptions and cannot show which skills raise the outcome. | 91% cached input and about 400M tokens an hour (owner, 2026-11-25). Bare runs $4.81 and $5.08, toolkit runs $10.14 and $10.46 (REPORTED, 2026-11-28). Resolve-rate grading incomplete. | The listing is a small share of spend because it is cached. Or graded runs show the toolkit lifts resolve rate enough to pay for itself. Or they show no lift, which makes the problem larger than discovery. |

Recommendation (label: recommendation, the owner decides): adopt statement 2, with statement 1 as a hard constraint and statement 3 as the success measure. One sentence: a user who speaks or types a plain request, without knowing skill names, cannot rely on the right skills activating, because the host shows only part of the catalog inside a shared budget and the repo has no measure of whether skills fire on realistic requests.

Reasons. Statement 1 is covered by `.project-toolkit/specs/SPEC-skill-catalog-listing-caps.md` (PR #7871) and PR #7887 (merged 2026-11-29). Statement 3 lacks evidence. Statement 2 sits where R-A to R-D live and the spec is silent. It rests on one reported run, not re-verified. If the 45 tasks needed no skill, statements 1 and 3 rank higher. It does not choose between the two structural directions.

## 3. Roles and jobs

Four proto-personas by role. Only the first has direct evidence.

| Role | Evidenced | ASSUMPTION | Job |
|---|---|---|---|
| P1 Owner-operator who dictates | Owner quotes (2026-11-25, 2026-11-28). The owner wrote the requirements, so this role is the source, not an independent check. Claude budget 30,000 with 334 competing skills (2026-11-28). Copilot, last 400 sessions: 6,819 `user`, 2,071 `project`, 253 `plugin` entries (2026-11-29). | Several sessions at once. A meaningful share dictated. Repeatable garbling of names. | When I dictate, the right skills activate without my naming them, alone or together, and I can prove a catalog change kept routing, activation, and outcomes. |
| P2 Plugin consumer in another repo | The plugin ships to both hosts. New users lose descriptions first on Claude Code (VERIFIED, bundle 2.1.332, 2026-11-28). User skills list before plugin skills on Copilot (VERIFIED, 2026-11-29). | Consumers exist and have not read skill names. | On my first request after install, I get help without learning names, and my own skills do not crowd the plugin out. |
| P3 Unattended agent session | R-A and R-C imply it. REPORTED activation 1 of 45 and 2 of 45 (2026-11-28). The brief names no real run. | A recurring share of use. A launcher can add hints. | With no human to ask, the listing gives enough signal to pick skills alone, at a token cost below the work saved. |
| P4 Skill author or maintainer | Gate from PR #7887 (2026-11-29), REQ-2, REQ-4, REQ-8, REQ-9, gates G1 to G4. Shipped Claude tree: 104 skills, mean description 304.4 chars (`df26bfb752` 2026-11-29). | Other maintainers exist. | I know my description budget before I write, a gate shows if routing got worse, and the owner decides Copilot shipping. |

Label rule for owner statements. A quote is VERIFIED as recorded text: the owner wrote those words on that date. The claim that the need holds for anyone other than the owner is ASSUMPTION, because one person is the only source.

## 4. Request scenarios

Intended skills need owner confirmation (ASSUMPTION).

| Scenario | Request | Role | Requirements |
|---|---|---|---|
| S1 | Dictated, no names: "spec out a retry for the upload client then plan the work". `plan`, `review`, `ship`, `spec`, `test` are name-only at 15,000 in the name-order model (INFERRED, `df26bfb752` 2026-11-29). | P1 | R-A, R-B, R-D |
| S2 | Two skills: "autoplan and full send this: add a retry to the upload client". The owner raised a merge of the two, then called it a bad example with the same issue (2026-11-28). | P1 | R-C, R-A, R-B |
| S3 | New consumer on Copilot: "look over my changes and tell me if they are ready to merge". Risk: gstack saw `/review` skipped when the when-to-use clause was absent. Plugin entries were 253 of 9,143 seen (INFERRED, 2026-11-29). | P2 | R-D, R-A, R-E, R-F |
| S4 | Unattended: "Full send: build the change, test it, review it and ship it." Failure: the run stops after build because later skills were name-only. | P3 | R-A, R-C, R-F, R-G |
| S5 | Maintainer: "add a new skill for X and get it through the budget gate; ship it to Copilot too". The agent stops before touching the Copilot tree. | P4 | R-E, R-F, R-I |

R-H is a constraint on S2: no scenario picks a direction.

## 5. Assumption map and probes

Importance is how badly the product fails if the claim is false. IDs are local to this document.

| ID | Assumption | Label | Importance | Evidence strength | Test order |
|---|---|---|---|---|---|
| A1 | A visible description makes the model invoke the skill. | INFERRED, with REPORTED counter-signal (2026-11-28) | High | Weak | 3 |
| A2 | A shorter description routes as well. 0.953 to 0.947 and 0.962 to 0.962 (2026-11-26). Showing all 103 Copilot skills at 15,000 needs a mean near 38 chars against 304.5 (`df26bfb752` 2026-11-29). | VERIFIED in the tested range, ASSUMPTION beyond | High | Moderate inside, None outside | Later |
| A3 | A model can pick two independent skills from one request. | ASSUMPTION | High | None | 1 |
| A4 | Speech-to-text noise does not break routing. | ASSUMPTION | High | None | 2 |
| A5 | Copilot fill order is predictable. Only 833 of 2,160 project-only sessions were name-sorted (2026-11-28). | ASSUMPTION, VERIFIED counter-evidence | Medium | Weak | Not yet |
| A6 | A Copilot `sessionStart` hook can carry routing hints within budget. | INFERRED from docs | Medium-High | Weak | 5 |
| A7 | This repo gets a meaningful share of a budget others also use. | VERIFIED on one machine (2026-11-28, 2026-11-29), ASSUMPTION elsewhere | High | Moderate on one machine | Monitor |
| A8 | Fewer, larger skills route better than many small ones. | ASSUMPTION | High | None | Not yet |
| A9 | Stub routing accuracy predicts task outcomes. | ASSUMPTION | High | Weak | Later |
| A10 | The 340 eval queries represent real requests (2026-11-26). | ASSUMPTION | High | Weak | 4 |
| A11 | Natural language as the only interface is wanted (R-A, R-D). gstack defaults to four auto-invoked skills with the rest typed, so another builder chose the opposite. | VERIFIED as the owner's words (2026-11-28), ASSUMPTION for others | High for the owner, unknown for others | Moderate for the owner, None elsewhere | Monitor |
| A12 | The Claude Code listing budget stays at 30,000 for consumers. The formula gives 8,000 chars for a 200,000-token window (bundle 2.1.332, 2026-11-28). | VERIFIED for one machine on 2026-11-28, INFERRED for others | Medium-High | Moderate | Measurement, not a probe |
| A13 | The Copilot budget is about 15,000 chars. Largest full-entry total seen: 14,915 over 9,390 sessions (2026-11-28). Upstream sources say 15,000 or 30,000. | INFERRED | High | Moderate (lower bound solid, upper bound open) | Measurement, not a probe |
| A14 | A gstack-style trigger clause ("Use for: a, b.") keeps routing at a short length. | INFERRED | Medium | Weak | Park, or fold into the compact-entry epic |

Probes. Criteria are fixed before any run. No probe changes shipped files, host budgets, or the Copilot set (R-I). None has been run. Scoring reuses G1 (correct-rate delta at least -0.03) and G2 (wrong-rate delta at most +0.03) from the eval of record (2026-11-26).

| Probe | Tests | Threshold set before running | Cost |
|---|---|---|---|
| 1 Multi-skill | A3 | 30 two-skill queries, no names, all descriptions shown. Pass: both skills in at least 0.80 on each model. Fail: below 0.60 on either. Between: widen to 60. | 60 calls, about 2 hours |
| 2 Speech-to-text noise | A4 | 120-query sample, fixed noise transform. Pass: both deltas inside G1 and G2. Fail: correct-rate delta of -0.08 or worse. A pass clears only mangling and punctuation. | 240 to 480 calls, about 1 hour |
| 3 Description drives invocation | A1 | Step 1: split the 202 stopped-run rows (2026-11-26) by described or name-only target. Those rows are not committed; `evals/skill-description-routing/results/` holds only the two full-visibility files (2026-11-29). Step 2 if inconclusive: 120 queries, name-only against full. Pass: at least +0.10 on each model. Fail: below +0.03 on either. | Step 1: 0 calls, about 1 hour. Step 2: 480 calls |
| 4 Session-start hook | A6 | Scratch config, 1,500-char dummy hint (test parameter, not a budget proposal), 10 sessions. Pass: hint present in 10 of 10 and entries unchanged in 10 of 10. Fail: hint absent in 3 or more, or any full entry lost. | 20 calls, about 2 hours |
| 5 Eval versus real prompts | A10 | 100 first prompts that preceded a skill call, owner's logs. Pass: correct at least 0.85 and under 20% in a form the eval lacks. Fail: 0.75 or lower, or 40% or more in a missing form. Prompts stay in scratch. | 200 calls, about 3 hours |

All five reuse the routing harness in `evals/skill-description-routing/`, its `queries.json` and `results/`, and local Copilot session logs (probe 4 also the gate from PR #7887). Run order by cost: probe 3 step 1, 4, 1, 5, 2. Total about 520 to 760 calls and 9 to 11 hours, against 680 calls for one run of the eval of record (2026-11-26). Not yet: A8, A9, A5, A2 beyond the tested range. Budget values (A12, A13) are measurements, not probes, and are in section 9. A11 and A14 have no probe here.

## 6. Opportunity solution tree

Outcome (owner, 2026-11-28): "success looks like each harness is under their respective budgets, effectiveness is measured, and skills activate as expected to achieve the outcomes."

```
Outcome: under budget on each host, measured, activates as expected
+-- O1 Skills I need lose their description or drop out       S1.1 to S1.4
+-- O2 Plain or dictated requests must route without names    S2.1 to S2.3
+-- O3 One request needs several skills                       S3.1, S3.2
+-- O4 I cannot tell if a change keeps routing and outcomes   S4.1 to S4.3
+-- O5 Every session pays for skills I rarely call            S5.1 to S5.3
+-- O6 My skills compete for one budget and hosts differ      S6.1, S6.2
```

Arithmetic, INFERRED, at `df26bfb752` (2026-11-29): a Copilot entry is 93 markup plus a 15-char name plus the description, 412.5 chars at the mean of 304.5. A Claude entry adds about 19.3 chars, from (33,669 minus 31,660) divided by 104. Claude "fits" means this repo alone, ignoring the 334 competing skills.

Tests, from the rejected design: NL (no skill names, R-A, R-D), Voice (dictated, R-B), Multi (several skills, R-C). `pass` means the brief shows it holds. `fail` means it shows a break. `unknown` means no evidence. For measurement solutions, `pass` means the instrument can detect a failure of that test.

| ID | Solution | NL | Voice | Multi | Copilot at 15,000 | Claude at 30,000 | Anchor |
|---|---|---|---|---|---|---|---|
| S1.1 | Status quo | unknown | unknown | unknown | 42,419 chars, 2.83 times budget (VERIFIED). 67 of 103 name-only. | 33,669, 3,669 over (VERIFIED). About 12 of 104 lose a description (INFERRED, 3,669 over 323.7), picked by usage score, not name order. | `df26bfb752` (2026-11-29) |
| S1.2 | Fold into lifecycle skills (direction 1) | unknown | unknown | unknown | 13 skills at 1,024: 14,716 fits. 8: 9,056. 15: 16,980, over by 1,980. | 13 skills: 13,563. 8: 8,346. | `df26bfb752` (2026-11-29) |
| S1.3 | Compact entry, 260 bytes max (direction 2) | unknown | unknown | unknown | 103 skills: 36,359 over. 70: 24,710 over. 42: 14,826 fits. | 104 skills: 27,487 fits. 70: 18,501. | `df26bfb752` (2026-11-29) |
| S1.4 | Raise a budget by env var (owner-held) | pass (restores the measured state) | unknown | unknown | Needs 42,419 or more. At 30,000 (DISPUTED), 12,419 stay over. | Needs 33,669 or more, more with 133,113 chars of competition (2026-11-28). | `df26bfb752` (2026-11-29) |
| S2.1 | Root router skill | unknown | unknown | unknown | One entry: +353 at 260 bytes, +1,132 at 1,024. Moved-prose saving unmeasured. | +264 at 260 bytes, +1,043 at 1,024. | `df26bfb752` (2026-11-29) |
| S2.2 | Claude per-prompt hook | unknown | unknown | unknown | n/a | 0 listing chars. Per-prompt tokens unknown. | `df26bfb752` (2026-11-29) |
| S2.3 | Copilot session-start hook | unknown | unknown | unknown | 0 listing chars. Budget effect unknown. | n/a | `df26bfb752` (2026-11-29) |
| S3.1 | Composition modes | unknown | unknown | unknown | Saves about 412.5 per mode, less the added clause. | Saves about 323.7 per mode. | `df26bfb752` (2026-11-29) |
| S3.2 | Merge co-occurring pairs | unknown | unknown | unknown | Saves about 412.5 per merge, less growth. | Saves about 323.7 per merge. | `df26bfb752` (2026-11-29) |
| S4.1 | Default-cap eval, both hosts | pass | fail (no dictated kind) | fail (single-skill) | 0 chars | 0 chars | `df26bfb752` (2026-11-29) |
| S4.2 | Voice and multi-skill sets | pass | pass | pass | 0 chars | 0 chars | `df26bfb752` (2026-11-29) |
| S4.3 | Paired task-outcome eval | pass | fail (no dictation) | unknown | 0 chars | 0 chars | `df26bfb752` (2026-11-29) |
| S5.1 | Optional packs | fail while pack absent | fail | fail | Core of 36: 14,850 fits. Moves 67 of 103 out. | Core of about 92 fits (INFERRED, 30,000 over 323.7). Moves about 12 of 104 out. | `df26bfb752` (2026-11-29) |
| S5.2 | Name-only overrides (Claude `skillOverrides`) | unknown | unknown | unknown | No documented equivalent. | 13 skills save about 3,957, covering the 3,669 gap. | `df26bfb752` (2026-11-29) |
| S5.3 | Delete per CutList | unknown | unknown | unknown | 70 skills: 28,875 over. 66: 27,225. Mean description must be about 107 at 15,000 (REPORTED). | 70 skills: 22,659 fits. 66: 21,364. | `df26bfb752` (2026-11-29) |
| S6.1 | Per-host shipped sets | unknown | unknown | unknown | 36 skills fit (14,850). 30 leave 392 chars each, 40 leave 267. | About 92 skills fit (INFERRED, 30,000 over 323.7). | `df26bfb752` (2026-11-29) |
| S6.2 | Read Copilot retrieval flags (strings only, REPORTED) | unknown | unknown | unknown | Unknown. If retrieval replaces the listing, the cap may not bind (ASSUMPTION). | n/a | `df26bfb752` (2026-11-29) |

S1.2, S1.3, S1.4, S5.1, and S6.1 touch owner-reserved decisions. S2.1 and S5.2 pass the structure test only if routed skills stay model-invocable, else they equal the rejected design. The gstack default (four auto-invoked skills) conflicts with R-A, R-B, R-D and is out. Combined effects are unmeasured (ASSUMPTION). Most cells are `unknown`.

## 7. Story map and release slices

Backbone: state a need, host lists skills, model selects, skills run, outcome produced, maintainer measures and tunes. Needs of the consumer, unattended, and author roles are ASSUMPTION. The PRDs carry the acceptance criteria. Story IDs and titles only.

Slice 1, baseline under real caps (changes no skill or description): US-01 Activate by plain words. US-04 A skill with no visible description is still reachable. US-07 Claude Code stays under its budget. US-08 Copilot CLI stays under its budget. US-09 A budget gate for authors. US-10 Description changes pass the routing eval. US-14 A bounded wrong-skill rate. US-15 Measure activation per skill. US-19 Route under real caps. US-23 The owner keeps the Copilot skill set and budgets.

Slice 2, compose, dictate, diagnose (needs new assets): US-02 Dictated requests work. US-03 Several skills in one request. US-05 A new install has no usage history. US-06 A shared budget with other plugins and user skills. US-11 A shortened description keeps its trigger cue. US-12 Activate without a human in the loop. US-13 The same listing on every run. US-18 A debugging path when a skill fails to activate. US-20 A Copilot arm in the eval. US-21 The eval set covers multi-skill and dictated queries.

Slice 3, outcomes, cost, structure: US-16 Measure task outcomes. US-17 Cost per task. US-22 Removals and merges are clear to consumers. US-24 Compare the two structural directions on the same measures.

Why this cut. Slice 1 uses existing assets: the routing eval (2026-11-26), the gate from PR #7887 (2026-11-29), the Copilot log analysis (2026-11-28), and the Claude debug line (2026-11-28). The default-cap eval stopped at 202 of 680 rows (2026-11-26). Slice 2 needs dictated and multi-skill sets and expected-skill labels, none of which exist. Slice 3 waits on outcome grading and on the CutList, owned by a separate session on 2026-11-28.

## 8. Epics and prioritization

Disproof thresholds are this analysis's estimates (ASSUMPTION). Effort estimates, also ASSUMPTION, run from about 2 hours (E2) to about 30 hours (E3) of AI-assisted work, plus eval spend. R-F stands: evals gate every description change and cut.

| Epic | Hypothesis | Disproved if |
|---|---|---|
| E1 Shared-budget probe | Replaying real listings gives the repo's share, so caps come from measured share (at least 400 sessions, as parsed on 2026-11-29). | Entries keep full descriptions in every sampled session, or one stable number answers it. |
| E2 Claude budget and entry cost in the gate | Recording the budget source and entry cost closes REQ-6 and REQ-10. | Computed total differs from a real debug line by more than 2%. |
| E3 Activation and outcome eval ladder | Realistic listings, multi-skill, dictation noise, a Copilot arm, and outcome runs let each change be judged on activation and outcome. | Dictation variants score within 0.03 of clean ones (that arm drops). Equal resolve rate at higher cost goes to the owner as a finding. |
| E4 Debug switch and diagnostic | A switch plus classifier says if a skill was absent, name-only, or listed and not chosen. | More than 25% of 20 sampled misses land in "unknown". |
| E5 Compact entry and size cap | Lead sentence plus `Use for:` clause cuts chars without losing routing. Shipped description chars today: 31,660 and 31,364 (`df26bfb752` 2026-11-29). | Any G1, G2, or G4 failure, or no loss when the clause is removed. A 260-byte cap alone fits about 42 entries at 15,000 (INFERRED). |
| E6 Router layer | One router holds voice aliases and composition rules. Costs one slot, 7% of 15,000 (INFERRED, `df26bfb752` 2026-11-29). | Gain under +0.05, or the router is invoked in under 90% of routed prompts. No real dictation aliases exist yet. |
| E7 Catalog reduction via CutList | Merging only owner-approved cuts behind G1 to G4 moves chars toward budget. | G1 or G2 fails for survivors, or G4 fails for a survivor absorbing a cut skill. |
| E8 Optional packs | Low-use skills in packs shrink the default listing. Risk: default-off packs repeat the rejected design. | Freed chars under 3,000, or a pack skill is a test-query target. |

Framework chosen: ICE (Impact, Confidence, Ease), with a dependency pass. Confidence is a first-class input and measurement gaps are the main fact. RICE needs Reach, and Reach is one known user. Kano and Opportunity Scoring need a survey population that does not exist. Weighted scoring and MoSCoW solve stakeholder alignment, and there is one decider. Cost of Delay needs a dated deadline. Scores are inputs to the owner's judgment and cannot override the eval-gate rule.

Scale 1 to 10, ICE is Impact times Confidence times Ease.

| Epic | Impact | Confidence | Ease | ICE | Rank |
|---|---|---|---|---|---|
| E1 | 7 (INFERRED) | 8 (VERIFIED) | 8 (ASSUMPTION) | 448 | 1 |
| E2 | 5 (INFERRED) | 9 (VERIFIED) | 9 (ASSUMPTION) | 405 | 2 |
| E7 | 9 (INFERRED) | 6 (REPORTED) | 6 (ASSUMPTION) | 324 | 3 |
| E3 | 10 (INFERRED) | 7 (REPORTED) | 3 (ASSUMPTION) | 210 | 4 |
| E5 | 8 (INFERRED) | 5 (REPORTED) | 5 (ASSUMPTION) | 200 | 5 |
| E4 | 5 (INFERRED) | 5 (ASSUMPTION) | 6 (ASSUMPTION) | 150 | 6 |
| E6 | 8 (INFERRED) | 3 (ASSUMPTION) | 4 (ASSUMPTION) | 96 | 7 |
| E8 | 6 (INFERRED) | 3 (ASSUMPTION) | 4 (ASSUMPTION) | 72 | 8 |

Dependency order (recommendation, the owner decides). Wave 1: E2 and E1, measurement only. Wave 2: E3 (rungs 1 and 2 first) with E4. Wave 3: E5 and E7. Wave 4: E6. Wave 5: E8. Hard edges: E3 before any merge of E5, E6, E7, E8. E1 and E2 before the realistic-listing arm of E3. Decision 1 before E5's cap, E6, E8. Decision 2 before E7's Copilot scope and E8. If E3 slips, E5 and E7 can merge single-skill changes under the existing eval, with no claim about dictation, multi-skill, or outcomes.

Score order and dependency order differ. E7 ranks third by score but sits in wave 3. E3 ranks fourth but gates every merge after wave 1. E4 ranks sixth but runs in wave 2. E1 and E2 agree in both orders. E8 is last in both.

Reconciliation of the framework passes:
- Cost of 70 Copilot skills at `df26bfb752` (2026-11-29): 28,875 chars (70 times 412.5). The measured mean entry is 411.8 (42,419 over 103), so the entry cost includes the name. A figure of 27,825 from an earlier pass left the name out and is withdrawn.
- First work. Three passes named three first steps: the 0-call split of the stopped default-cap rows and the session-start hook probe (assumption map), the default-cap eval and activation from logs (story map), and E2 with E1 (epics). All are cheap and none changes a description. The parent PRD names one recommended first step: label the 45 reported tasks (2026-11-28) for whether a skill should have fired. That label separates "skills did not fire" from "no skill was needed", which the conflict between the routing eval and the agent run turns on.
- Default-cap eval timing. The story map puts it in slice 1. The epic order puts E3 rungs 1 and 2 in wave 2, after E1 and E2, because a budget-realistic listing needs the measured share from E1. The epic order holds for the shared-listing arm; a default-cap arm on this repo's skills alone can run in slice 1.
- Framing against ranking. Statement 2 targets activation, yet E3 is fourth and E6, the only epic aimed at R-B and R-C, is seventh by score. ICE discounts both for thin evidence and high eval cost. The dependency order, not the score, puts E3 ahead of every change.

## 9. Decisions reserved for the owner

No option is picked. Figures are INFERRED unless marked, assume a 15-char name and 93 markup, and ignore sharing with user-level skills, so real room is smaller (E1 measures it).

Decision 1. Structure direction (R-H): fold most skills into lifecycle skills and references, or keep skills separate with compact entries? It blocks E5's cap, E6, E7's target, and E8.

| Option | Cost in listing chars and skills | Anchor |
|---|---|---|
| A. Far fewer skills (owner's napkin: about 15 at 1,024) | 13 entries leave 1,045 chars each at 15,000, 20 leave 642. Most of 103 shipped skills fold into references. A dictated request must hit the right lifecycle skill first. | `df26bfb752` (2026-11-29) |
| B. Keep separate, 260-byte entries with trigger clause | About 353 per entry: about 42 entries at 15,000, about 84 at 30,000. 103 skills do not fit at 15,000. Keeps R-A and R-C most intact. | `df26bfb752` (2026-11-29) |
| C. CutList to about 66 to 70 (REPORTED), then shrink entries | 70 entries leave about 107 chars each at 15,000 (REPORTED), about 320 at 30,000. Work in flight. Does not settle A against B. | `df26bfb752` (2026-11-29) |

Decision 2. Which skills ship to Copilot (R-I). It blocks E7's Copilot scope, E8, and E3's Copilot arm.

| Option | Cost in listing chars and skills | Anchor |
|---|---|---|
| A. Ship all 103 | 42,419 chars (VERIFIED). 36 keep a description at 15,000, 72 at 30,000. Most skills show name only. | `df26bfb752` (2026-11-29) |
| B. Ship the CutList subset (about 66 to 70, REPORTED) | 28,875 chars at 70 skills (70 times 412.5, INFERRED). Descriptions average about 107 at 15,000 (REPORTED). | `df26bfb752` (2026-11-29) |
| C. Ship a small core | 30 entries leave 392 chars each, 40 leave 267 at 15,000. Most room per entry, most skills removed. | `df26bfb752` (2026-11-29) |

Decision 3. Raise a host budget (R-I). Today: Copilot about 15,000 (INFERRED, upstream says 15,000 or 30,000, env `SKILL_CHAR_BUDGET`). Claude 30,000 on the owner's machine (VERIFIED, 2026-11-28, env `SLASH_COMMAND_TOOL_CHAR_BUDGET`).

| Option | Cost in listing chars and skills | Anchor |
|---|---|---|
| A. Raise nothing | Copilot 15,000 and Claude 30,000 stay. All savings come from the catalog. | `df26bfb752` (2026-11-29) |
| B. Raise the Claude budget | Matching 133,113 chars adds 103,113 chars per session, about 25,800 tokens at 4 chars per token (ASSUMPTION on the ratio). Conflicts with R-G at 400M tokens an hour. | 2026-11-28 |
| C. Raise the Copilot budget to 30,000 | Adds 15,000 chars. 103 entries leave about 183 chars each, 72 keep descriptions. Needs a confirmed upper bound. | `df26bfb752` (2026-11-29) |

## 10. Limits of this discovery work

- One voice. Every desirability claim rests on the owner's words. No consumer, unattended-run operator, or other maintainer was interviewed. Roles P2 to P4 are inferred from how the product ships.
- REPORTED items were not re-verified: the 45-task activation counts and costs (2026-11-28) and the usage counts (2026-11-15 to 2026-11-28, lower bounds).
- Most solution scores are `unknown`. Only S1.4, S4.1 to S4.3, and S5.1 carry a pass or fail.
- The eval of record (2026-11-26) ran one run per query, on stub bodies, single-skill only, with no Copilot run. Its default-cap run stopped at 202 of 680 rows.
- No probe has been run. Thresholds, effort, and ICE inputs marked ASSUMPTION are estimates.
- Copilot is closed source. Its budget has a verified lower bound (14,915, 2026-11-28) and no verified upper bound. Name-order counts are approximations.
- Token impact of any epic is unmeasured. Only listing chars are. Only two hosts were measured.
