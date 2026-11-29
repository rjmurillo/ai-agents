# Skill discovery and activation under host listing budgets: discovery analysis

Date: 2026-11-29
Tree: `df26bfb752`
Method: product-management discovery frameworks applied to one evidence brief. No user interviews beyond the owner's recorded words.

Labels: VERIFIED (observed in a session), REPORTED (stated by another session, not re-verified), INFERRED (derived, not observed), ASSUMPTION (no evidence yet). Figures computed here from measured numbers are INFERRED. Each count carries `df26bfb752 (2026-11-29)` or its own ISO date on the same line.

This file is the evidence companion of three PRDs. The PRDs carry the acceptance criteria; the local discovery IDs below are not requirement IDs. The parent PRD reconciles the later decisions and #7914 owns the outcome program.

## 1. Summary

The problem has four rungs: availability, activation, effectiveness and efficiency. This discovery work focuses on the interface and routing conditions. Owner statements on 2026-11-28 establish natural language, voice dictation and several skills per request as requirements. A later direction on 2026-11-29 selects suitable folds and the gstack pattern. The parent PRD records the direction, and #7914 owns the paired outcome gate.

## 2. Problem framing

| Altitude | Evidence | Implication |
|---|---|---|
| Availability | Copilot modeled full listing: 42,419 chars for 103 skills at `b79eebd5f4` (2026-11-29). Claude Code: 67 of 104 descriptions actually delivered at `26bcb3c068` (2026-11-29), in evidence for #7914. | Measure the full shared listing and available room. |
| Activation | The 340-query stub routing eval (2026-11-26) returned 0.947 and 0.962 after shortening. #7914 reports zero Skill calls in 330 Sonnet-only toolkit runs at `2bec8b73e2` (2026-11-28). | Routing and task activation need separate evidence. All descriptions were visible in 192 of those runs (2026-11-28); none made a Skill call. |
| Outcome per token | #7914 records 34 of 40 resolved in both the bare and shipped-plugin arms, with median tokens per task 86,930 and 175,410 (2026-11-28, `2bec8b73e2`). | Parity at twice the cost fails the owner's bar. |

The scope here is the gap between availability and routing for dictated and composing requests. A separate task-level outcome gate would duplicate #7914.

## 3. Roles and jobs

Four proto-personas by role. Only the first has direct evidence.

| Role | Evidenced | ASSUMPTION | Job |
|---|---|---|---|
| P1 Owner-operator who dictates | Owner quotes (2026-11-25, 2026-11-28). The owner wrote the requirements, so this role is the source, not an independent check. Claude budget 30,000 with 334 competing skills (2026-11-28). Copilot, last 400 sessions: 6,819 `user`, 2,071 `project`, 253 `plugin` entries (2026-11-29). | Several sessions at once. A meaningful share dictated. Repeatable garbling of names. | When I dictate, the right skills activate without my naming them, alone or together, and I can prove a catalog change kept routing, activation, and outcomes. |
| P2 Plugin consumer in another repo | The plugin ships to both hosts. New users lose descriptions first on Claude Code (REPORTED bundle reading, 2.1.332, 2026-11-28). User skills listed before plugin skills in most sampled Copilot sessions (VERIFIED for the sample, 2026-11-29). General fill order and crowd-out are INFERRED. | Consumers exist and have not read skill names. | On my first request after install, I get help without learning names, and my own skills do not crowd the plugin out. |
| P3 Unattended agent session | R-A and R-C imply it. #7914 records the real-task execution gap. | A recurring share of use. A launcher can add hints. | With no human to ask, the listing gives enough signal to pick skills alone, at a token cost below the work saved. |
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

The selected fold and compact-entry direction must preserve S2 behavior even if the implementation changes.

## 5. Assumption map and probes

Importance is how badly the product fails if the claim is false. IDs are local to this document.

| ID | Assumption | Label | Importance | Evidence strength | Test order |
|---|---|---|---|---|---|
| A1 | A visible description makes the model invoke the skill. | Disproved as a sufficient condition by #7914 (2026-11-28) | High | Weak | 3 |
| A2 | A shorter description routes as well. 0.953 to 0.947 and 0.962 to 0.962 (2026-11-26). Showing all 103 Copilot skills at 15,000 needs a mean near 38 chars against 304.5 (`df26bfb752` 2026-11-29). | VERIFIED in the tested range, ASSUMPTION beyond | High | Moderate inside, None outside | Later |
| A3 | A model can pick two independent skills from one request. | ASSUMPTION | High | None | 1 |
| A4 | Speech-to-text noise does not break routing. | ASSUMPTION | High | None | 2 |
| A5 | Copilot fill order is predictable. Only 833 of 2,160 project-only sessions were name-sorted (2026-11-28). | ASSUMPTION, VERIFIED counter-evidence | Medium | Weak | Not yet |
| A6 | A Copilot `sessionStart` hook can carry routing hints within budget. | INFERRED from docs | Medium-High | Weak | 4 |
| A7 | This repo gets a meaningful share of a budget others also use. | VERIFIED on one machine (2026-11-28, 2026-11-29), ASSUMPTION elsewhere | High | Moderate on one machine | Monitor |
| A8 | Fewer, larger skills route better than many small ones. | ASSUMPTION | High | None | Not yet |
| A9 | Stub routing accuracy predicts task outcomes. | ASSUMPTION | High | Weak | Later |
| A10 | The 340 eval queries represent real requests (2026-11-26). | ASSUMPTION | High | Weak | 5 |
| A11 | Natural language as a supported interface is required (R-A, R-D). A reported gstack default (2026-11-27) requires typed names for most skills. That part conflicts with the owner requirements. | VERIFIED as the owner's words (2026-11-28), ASSUMPTION for others | High for the owner, unknown for others | Moderate for the owner, None elsewhere | Monitor |
| A12 | The Claude Code listing budget stays at 30,000 for consumers. The formula gives 8,000 chars for a 200,000-token window (bundle 2.1.332, 2026-11-28). | VERIFIED for one machine on 2026-11-28, INFERRED for others | Medium-High | Moderate | Measurement, not a probe |
| A13 | The Copilot budget is about 15,000 chars. Largest observed full-entry total under one counting convention: 14,915 over 9,390 sessions (2026-11-28); with different newline and markup counting, up to 14,943 (2026-11-29). Upstream sources say 15,000 or 30,000. | INFERRED | High | Moderate (lower bound solid, upper bound open) | Measurement, not a probe |
| A14 | A gstack-style trigger clause ("Use for: a, b.") keeps routing at a short length. | INFERRED | Medium | Weak | Park, or fold into the compact-entry epic |

Probes. These historical discovery proposals are exploratory, not approved gates. Criteria need owner acceptance and registration before any scored run. No probe changes shipped files, host budgets, or the Copilot set (R-I). None has been run. Scoring reuses G1 (correct-rate delta at least -0.03) and G2 (wrong-rate delta at most +0.03) from the eval of record (2026-11-26).

| Probe | Tests | Threshold set before running | Cost |
|---|---|---|---|
| 1 Multi-skill | A3 | 30 two-skill queries, no names, all descriptions shown. Pass: both skills in at least 0.80 on each model. Fail: below 0.60 on either. Between: widen to 60. | 60 initial calls, 120 in the widened arm, about 2 hours initial |
| 2 Speech-to-text noise | A4 | 120-query sample, fixed noise transform. Pass: both deltas inside G1 and G2. Fail: correct-rate delta of -0.08 or worse. A pass clears only mangling and punctuation. | 240 to 480 calls, about 1 hour |
| 3 Description drives invocation | A1 | Step 1: split the 202 stopped-run rows (2026-11-26) by described or name-only target. Those rows are not committed; `evals/skill-description-routing/results/` holds only the two full-visibility files (2026-11-29). Step 2 if inconclusive: 120 queries, name-only against full. Pass: at least +0.10 on each model. Fail: below +0.03 on either. | Step 1: 0 calls, about 1 hour. Step 2: 480 calls |
| 4 Session-start hook | A6 | Scratch config, 1,500-char dummy hint (test parameter, not a budget proposal), 10 sessions. Pass: hint present in 10 of 10 and entries unchanged in 10 of 10. Fail: hint absent in 3 or more, or any full entry lost. | 20 calls, about 2 hours |
| 5 Eval versus real prompts | A10 | Sample 100 first prompts from the owner's logs without filtering on Skill calls. Stratify on observed invocation and no invocation, including no-match requests. Label expected skills or capabilities independently of observed calls before scoring. Report the two strata separately and use their sampling weights for the aggregate. Pass: correct at least 0.85 and under 20% in a form the eval lacks. Fail: 0.75 or lower, or 40% or more in a missing form. Prompts stay in scratch. | 200 calls, about 3 hours |

All five reuse the routing harness in `evals/skill-description-routing/`, its `queries.json` and `results/`, and local Copilot session logs (probe 4 also the gate from PR #7887). Run order by cost: probe 3 step 1, 4, 1, 5, 2. The workstream must estimate spend and register criteria before running. No new benchmark runs are needed for this discovery record. Not yet: A8, A9, A5, A2 beyond the tested range. Budget values (A12, A13) are measurements, not probes; see the assumption map and parent PRD. A11 and A14 have no probe here.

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

The parent PRD owns the arithmetic using the measured entry overhead and budget recorded in #7912. The earlier bare-name Claude estimate is not a plugin listing cost. In the measured plugin model, full listing requires 35,334 chars for 104 skills at `b79eebd5f4` (2026-11-29), and the plugin has 20,863 after the recorded reserve.

Candidate mechanisms are a fold into lifecycle skills, compact independent entries, a router, composition modes, name-only entries, optional packs, and host-specific context channels. The composition PRD maps the mechanisms to no-name, dictation and multiple-skill tests. Any mechanism that requires a user step fails the first test. A hook for plugin instructions conflicts with ADR-130; it is not an approved activation channel. The owner chose the gstack pattern, not every default behavior of that project. All voice and multi-skill scores are unknown until registered tests run.

## 7. Story map and release slices

- Baseline under actual caps: shared room, listing evidence and routing visibility classes (M-01 to M-05).
- Compose, dictate, diagnose: expected-capability labels, several-call traces, no-match queries and visibility diagnostics (C-01 to C-13, M-06 to M-10, M-14 to M-16).
- Deliver outcome and cost: #7914, on a paired base-versus-toolkit benchmark. This is not a second eval workstream.

## 8. Priorities and dependencies

The catalog workstream owns the approved folds and cap enforcement. The next independent research step here is the proposed shared-listing and routing baseline, with absolute targets registered before the first scored candidates. A routing gate does not substitute for the paired outcome gate. The parent PRD orders the epics and records the workstream boundary.

## 9. Decisions reserved for the owner

The later direction selects suitable folds and short entries; it does not select a smaller Copilot ship set or raise a budget. At 15,000 chars the current Copilot tree would need a mean description of 38.3 chars (`b79eebd5f4`, 2026-11-29) even without competing skills. A smaller ship set risks lost functionality. Raising the budget adds passive cost. The parent PRD retains both decisions for the owner.

## 10. Limits of this discovery work

- One voice. Every desirability claim rests on the owner's words. No consumer, unattended-run operator, or other maintainer was interviewed. Roles P2 to P4 are inferred from how the product ships.
- REPORTED items were not re-verified: the usage counts (2026-11-15 to 2026-11-28, lower bounds).
- Voice and multi-skill solution scores are unknown.
- The eval of record (2026-11-26) ran one run per query, on stub bodies, single-skill only, with no Copilot run. Its default-cap run stopped at 202 of 680 rows.
- No probe has been run. Discovery thresholds and effort figures are estimates, not accepted gates.
- Copilot is closed source. Its budget has observed lower bounds (14,915, 2026-11-28; up to 14,943 under the counting convention of 2026-11-29) and no verified upper bound. Name-order counts are approximations.
- Token impact of any epic is unmeasured. Only listing chars are. Only two hosts were measured.
