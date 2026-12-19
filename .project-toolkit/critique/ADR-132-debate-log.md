<!-- # taste-lint: ignore file-size, append-only review record; two rounds are cited by number from ADR-132 and the pull request, and splitting breaks those references. -->
# ADR Debate Log: ADR-132 Workflow-Value Paired Eval With a Deterministic Gate, an Advisory Judge, and a Frozen Protocol

## Summary

- **Rounds**: 2 of 10
- **Prior debate log**: none
- **Outcome**: consensus in round 2 (2026-12-18). Round 1 gave no consensus on the text that kept the judge inside acceptance: one seat blocked it. The plan orchestrator ruled for the advisory text. In round 2 all six seats gave Disagree-and-Commit, each with corrections, and on the merged text three seats give Accept and three give Disagree-and-Commit. No seat blocks.
- **Final Status**: accepted, set by this review at the consensus of round 2. The owner did not act on the record: the review set the status, and a plan orchestrator, which is an agent, gave the ruling between the texts.
- **Claims ledger**: `.project-toolkit/critique/ADR-132-claims-ledger.md` (74 rows, 2 of them removed claims, and the results of the four `adr-generator` gates, 2026-12-18)
- **ADR**: `.project-toolkit/architecture/ADR-132-workflow-value-paired-eval.md`
- **Panel**: full panel of six seats. The record governs a harness that executes model-chosen commands and whose result informs a release.

## Phase 0: Related Work (searched 2026-12-18)

| # | Title | Status | Relevance |
|---|-------|--------|-----------|
| PR 8146 | feat(evals): add a paired workflow-value harness for Claude Code and Codex | open | The implementing change. It holds the harness and two scored runs. |
| 1855 | gates: replace LLM-as-judge with externally-grounded signals in ai-pr-quality-gate and ai-spec-validation | closed | Frame: an LLM that grades LLM output is one closed loop. |
| 3445 | eval: rule adapter is single-shot against an LLM judge with no noise reduction | closed | Judge noise on the rule path of ADR-087. |
| 2788 | enhancement(eval): one-shot-vs-shipped benchmark, judge-graded | closed | A judge with ground truth that a human merged. |
| 7927 | eval: paired behavior gate for the Continuous Evolution ethos | open | A paired eval of one rule with a different harness. |
| 5456 | v0.7.0 subtraction epic | closed | Says "non-inferior on deterministic acceptance and residual defects". |

No open pull request other than 8146 implements this record. No duplicate proposal exists.

## Round 1 Summary

### Seats and models

| Seat | Agent | Model |
|------|-------|-------|
| architect | `architect` | opus |
| critic | `critic` | sonnet |
| independent-thinker | `independent-thinker` | opus |
| security | `security` | opus |
| analyst | `analyst` | sonnet |
| high-level-advisor | `high-level-advisor` | sonnet |

Each seat received the record, the ledger, and the Phase 0 table. No seat received a preferred outcome.

### Position of each seat on the judge term (Phase 1)

| Seat | Position | Core reason |
|------|----------|-------------|
| architect | Other: advisory sidecar now, AND term for each rubric item after that item passes a repeatability gate | The judge does not separate arms. No condition measures judge repeatability. |
| critic | Other: checks-only gated verdict, with the judge as a separate guardrail test printed beside it | Rule 3 forbids the code at HEAD. Judge noise is not measured. |
| independent-thinker | Advisory only for now, with a promotion path | Every judge rejection is shared across arms. Calibration tests no near miss. The judge and one arm share a model family. |
| security | AND term | The checks-only number accepts every run. The deliverable is the only input that the run controls, so add an injection case and meet rule 3.5 first. |
| analyst | Advisory only at this stage | Removal of the judge changes no verdict. Rules 3.3 to 3.5 do not hold in code. |
| high-level-advisor | AND term, with conditions | Checks only is degenerate. Runs 1 and 2 are not release evidence under this record. |

No seat supports the drafted text without change.

### Consensus points

1. The scope gap is real: ADR-058 lines 104 to 106 leave freeform output open. A second record is the right form. (6 of 6)
2. The Implementation Notes are candid about the unmet rules. (6 of 6)
3. Rule 3 forbids a judge inside acceptance for a harness that lacks a condition, and the harness at `909ba15c44` (2026-12-18) lacks rule 3.5 and part of rule 3.4. The record needs a statement on runs 1 and 2 and on the time before the rules are met. (critic, analyst, high-level-advisor)
4. The calibration negative is weak: the wrong case is the reference of another fixture (`wv_calibrate.py` lines 41 to 43). (architect, critic, independent-thinker, analyst)
5. The A/A control bounds run noise. It does not bound judge bias that follows the style of an arm. (critic, independent-thinker, analyst, security, high-level-advisor)
6. "0 of 25 verdict cells" mixes 15 verdict cells with 10 control cells. (architect, independent-thinker, analyst, high-level-advisor)
7. An alternative is missing: stronger deterministic checks for each fixture. (architect, critic, independent-thinker, analyst)
8. The record does not answer the reason that ADR-058 line 156 gives against a judge. (architect, independent-thinker)

### Conflicts

| # | Conflict | Side A | Side B |
|---|----------|--------|--------|
| C1 | Role of the judge in the accepted outcome | AND term (security; high-level-advisor with conditions) | Advisory or guardrail until new conditions hold (architect, critic, independent-thinker, analyst) |
| C2 | Split of the record | Split method rules (1, 2, 3, 7) from isolation rules (4, 5): architect (P2), critic (P1), high-level-advisor (P1), analyst (scope concern) | Keep one record with testable isolation properties: security |
| C3 | Rule 4 wording | Weaken rule 4 to what the code does and move prevention to a later record: critic | Strengthen rule 4 into testable properties: security |

### New evidence that the seats raised, checked by the facilitator on 2026-12-18

| Finding | Source read | Result |
|---------|-------------|--------|
| One rubric item, `plan-feature` `handles_constraint`, causes 114 of 127 rejections in run 1 and 106 of 116 in run 2 | last attempt of each slot in `run-1/runs.jsonl` and `run-2/runs.jsonl` | VERIFIED |
| `plan-feature` on fixture `ratelimit` is 0 of 10 accepted in each of the 7 arm cells, in both runs (70 of 70 rejected per run) | same rows | VERIFIED |
| Rejections per arm are flat, A/A included: run 2 Claude `aa` 11, `base` 15, `lean` 13, `toolkit` 11 of 250; Codex `aa` 23, `base` 23, `toolkit` 20 of 250 | same rows | VERIFIED |
| ADR-087 measured judge movement on identical text: 13 of 24 tasks moved | `ADR-087-held-out-validated-improvement.md` lines 622 to 632 | VERIFIED. That judge used a five-point scale on a rule path. ADR-087 says the numbers are "magnitudes from one paired re-run, not an estimated rate". |
| The band is a registered constant | `protocol.json` band block; `run-1/registration.md` "Band evidence" | VERIFIED. The band was set from resamples of a pilot pool of 10 runs of one fixture. |
| The observer does not read `state/ci` | `wv_observe.py` lines 95 to 113; `wv_pushed.py` recomputes the checks; only the stand-in reads `state/ci` (`forge/gh_stub_store.py` line 219, `forge/gh_stub_checks.py` line 122) | VERIFIED. Rule 4 named a record that is not scored. |
| The run can write the Codex rollout files that hold the token counts | `wv_rollouts.py` lines 19 to 40 | VERIFIED. The docstring says "The run can write `root/codex-home`". |
| `judge.json` holds no config digest, and `run_judge` reuses a stored result with no fault | `wv_pipeline.py` lines 143 to 163 | VERIFIED |
| A fresh `HOME` and `GH_CONFIG_DIR` are a second stop for an authenticated live call | `wv_arms.py` lines 111 to 124 | VERIFIED |
| ADR-087 and ADR-127 also govern evals | frontmatter and titles of both records | VERIFIED |

### Blocking concerns raised (before rulings)

| # | Seat | Priority | Concern |
|---|------|----------|---------|
| B1 | architect | P0 | No condition measures judge repeatability or per-item discrimination. |
| B2 | critic | P0 | No transition rule: rule 3 forbids the code at HEAD. |
| B3 | critic | P0 | Notes rows 3.1 and 3.2 say "Met" and the code does not support that. |
| B4 | security | P0 | The egress rule cannot be tested as written (DNS, loopback, abstract sockets). |
| B5 | security | P0 | The run writes the scored forge records and the Codex token counts. Rule 4 names the wrong records. |
| B6 | analyst | P0 | Rule 3.4 says the band "comes from A/A resamples". The band is a registered constant. |
| B7 | high-level-advisor | P0 | The record does not say that runs 1 and 2 are not release evidence under it. |
| B8 | high-level-advisor | P0 | Rule 7: the gate definition has no stated owner or source. |
| B9 | high-level-advisor | P0 | Acceptance of the record must wait for rule 3.5 in code. |
| B10 | architect, independent-thinker | P1 | The departure from the reasoning of ADR-058 line 156 is not stated. |
| B11 | architect, critic, independent-thinker, analyst | P1 | Missing alternative: stronger deterministic checks. Some rubric items can become checks. |
| B12 | architect | P1 | "Three existing records govern evals" is wrong. |
| B13 | architect | P1 | The release consumer asks for "deterministic acceptance"; the gate line must show the judge-free verdict. |
| B14 | independent-thinker | P1 | The judge and one arm share a model family. |
| B15 | critic, architect, independent-thinker | P1 | Calibration needs a near-miss negative and a repeat measurement. |
| B16 | security | P1 | No rule on host binds, on the run environment, on answer-key secrecy, on trust in observer output, or on an instruction to the judge inside a deliverable. |
| B17 | security, analyst | P1 | Notes row 5 "the missing token is the only stop" is wrong in two directions. |
| B18 | analyst | P1 | Rule 3.4 says the report prints no verdict after a failed control; the Decision must stay a rule and the Notes must state the gap. |
| B19 | analyst, independent-thinker | P1 | The first force over-generalizes: three tracks have outcome checks. |
| B20 | high-level-advisor | P1 | No revisit condition. No buy-against-build row. |
| B21 | critic, high-level-advisor, architect | P1/P2 | Split the record. |
| B22 | critic | P2 | The A/A control holds on "no reading". |
| B23 | security | P2 | No rule on secrets in stored rows. |

### Gate escapes

| Ledger row | Escape |
|------------|--------|
| 9 | "0 of 25 verdict cells" is marked VERIFIED. The count holds, and the label is wrong: 15 are verdict cells and 10 are control cells. |
| 10 | The source is a report whose own source, the provider log, is not in the repository. |
| 11 | The source is a session record outside the repository. No reader can check it. |
| 17 | An absence claim from a search of three phrases. The claim must name the scope of the search. |
| 21, 28 | Checked against README text only. |

Four of 44 ledger rows gave a factual finding in round one (rows 9, 10, 11, 17).

### Review anti-patterns

None flagged. Each seat gave substantive findings with file and line evidence. No seat pushed a preferred technology.

### Facilitator check of the dominant rubric item (2026-12-18)

The facilitator read five stored plan deliverables of fixture `ratelimit` and their judge notes from the run folder of run 2 (two Claude arms, two Codex arms, one A/A run). The judge gave one reason in all five: the plan drops a key on idle time alone and does not need a bucket to be full after refill through `TokenBucket.available`. Each of the five plans names that risk in its own text and does not prevent it. The task request asks to drop keys "that have been idle for at least idle_ttl seconds". The ground truth of the rubric says "Idle time alone is not enough". The reference deliverable of the same fixture passes the item in calibration. On this sample the judge reads the item the same way each time and as the rubric states it. The item asks for more than the words of the request, and no arm meets it.

### Phase 2 rulings of the tie-break seat (`high-level-advisor`, model opus, second call)

The seat changed its round-1 position on conflict C1.

| Conflict | Ruling | Reason |
|----------|--------|--------|
| C1 | The advisory position prevails, with promotion of each rubric item and a statement when acceptance is 100 percent in every arm. Gated acceptance is deterministic. The gate line reads the verdict without the judge term. | Removal of the judge changes no cell. About 90 percent of the rejections come from one item that every arm fails. Stronger checks are the fix for the ceiling. |
| C2 | Keep one record. Name rules 1, 2, 3, 6, and 7 as the method and rules 4 and 5 as the runtime contract. | The request asks for one record of all five choices. Rule 4 protects records that are scored. |
| C3 | The strengthen position prevails. The Decision states the target, and the Implementation Notes state the gap. | A rule that only describes the code hides two known security findings. |

Classes after the rulings: P0 for B2, B3, B4, B5, B6, B7, B8. P1 for B1, B9 to B20, and B22 (raised from P2). P2 for B21 and B23. The seat deferred no P1.

### Phase 3: Resolution

Changes made to the record in round 1, each for a checked finding:

- Context was that five records touch evals, with ADR-087 and ADR-127 added. The first force names the three tracks with outcome checks and the two with shape checks. A new force gives the share of `handles_constraint`, the 70 of 70 result on `ratelimit`, the flat rejections per arm, and "0 of 15 verdict cells and 0 of 10 control cells". (B12, B19, consensus 6)
- Rule 1: states the reason of ADR-058 "Scoring Discipline", the departure from it, and "A rubric item that a deterministic check can test is a check". (B10, B11)
- Rule 3: a run under a freeze that lacks a condition is not evidence under the record. Rule 3.1 names the deliverable as the only input that the run controls. Rule 3.2 needs a digest in each judge record. Rule 3.3 needs a freeze that refuses a protocol with no calibration record. Rule 3.4 says the band is a registered constant from a pilot pool, a track with no A/A reading gets no verdict, and the A/A arm does not bound judge bias. Rule 3.5 needs a statement when the second verdict compares cost only. (B2, B3, B6, B18, B22)
- Rule 4: four properties (egress, scored records, answer key, observer) and a probe before the first scored run of each freeze. The rule no longer names the stored check results, which the observer does not read. It names the files that hold the token counts. (B4, B5, B16, C3)
- Rule 7: the report names the source of the gate and its owner. (B8)
- Alternatives: rows for stronger deterministic checks and for an existing framework. The advisory row states the round-1 result of the panel. (B11, B20)
- Negative consequences: shared vendor of the judge and the Claude arms, no repeat measurement, weak calibration negative, the ground truth of `handles_constraint`. (B1, B14, B15)
- Implementation Notes: rows 3.1, 3.2, 3.4, and 5 corrected; rows 4.1 to 4.4 added; "They are not evidence under this record" for runs 1 and 2; revisit events. (B3, B7, B17, B20)
- Related Decisions: ADR-087 and ADR-127.

Not applied:

- B21 (split): ruled no split under C2. The recommendation of three seats stays on record.
- B14 as a rule (a judge of another vendor): the registered judge model is an owner decision. The fact is a Negative consequence.
- B23 (secrets in stored rows): P2, residual.
- C1: see the three texts below. The facilitator did not choose between them.

#### The three texts for rules 2 and 3 (conflict C1)

**Text A (in the record now).** The judge is one AND term. Rule 3 has the five drafted conditions as corrected above. The findings on repeatability, a near-miss case, an injection case, an arm-guess test, and the grounding of an item are Negative consequences and revisit events. They are not conditions.

**Text B (ruling of the tie-break seat).**

> 2. **Gated acceptance is deterministic.** A run is accepted in the gated verdict only when every deterministic check of its track passes, every promoted rubric item (rule 3) passes, and the run is not void, did not time out, and has no isolation hit. The gate line reads the gated verdict. The report prints a judged verdict beside each gated verdict, labeled "Advisory: not part of the gated signal". The judged verdict also needs every rubric item to pass. When gated acceptance is 100 percent in every arm of a track, the report states that the track verdict compares cost only.
> 3. **A rubric item enters gated acceptance only by promotion.** Promotion is per item and needs a new freeze. The freeze commit records each condition for the item: (1) Blind. (2) Frozen, with a digest of the judge configuration in each judge record. (3) Grounded: the ground truth of the item follows from the task request text, an item that a check can test becomes a check, and the owner reads a registered sample of the rejections of the item. (4) Calibrated: the judge passes each reference deliverable, fails a near miss of the same fixture that differs only on the item, and fails a deliverable that instructs the judge. (5) Repeatable: a second read of identical deliverables agrees at or above a registered rate. (6) Arm-blind: a registered test shows that the judge cannot name the arm above chance. No item is promoted at `909ba15c44`.

**Text C (text A with the new conditions).** The judge is one AND term, as in text A. Rule 3 also holds conditions (3) Grounded, (4) Calibrated with a near miss and an injection case, (5) Repeatable, and (6) Arm-blind from text B, for the judge as a whole. A freeze that lacks one of them does not put the judge inside acceptance, and the report then gives the verdict without the judge term as the registered verdict.

### Phase 4: Convergence check (2026-12-18)

Each seat read the updated record and this log, checked the changed text against its sources, and voted four times.

| Seat | Record apart from C1 | Text A (AND term, five conditions) | Text B (advisory, promotion of an item) | Text C (AND term with the new conditions, else the verdict without the judge) |
|------|----------------------|------------------------------------|------------------------------------------|-------------------------------------------------------------------------------|
| architect | Disagree-and-Commit | **Block** | Accept | Disagree-and-Commit |
| critic | Disagree-and-Commit | Disagree-and-Commit | Accept | Accept |
| independent-thinker | Disagree-and-Commit | Disagree-and-Commit | Accept | Disagree-and-Commit |
| security | Disagree-and-Commit | Disagree-and-Commit | Disagree-and-Commit | Accept |
| analyst | Accept | Disagree-and-Commit | Accept | Accept |
| high-level-advisor | Disagree-and-Commit | Disagree-and-Commit | Accept | Accept |
| **Result** | Consensus | No consensus (1 Block) | Consensus (5 Accept, 1 Disagree-and-Commit) | Consensus (4 Accept, 2 Disagree-and-Commit) |

Strategic review of the tie-break seat on the updated record: Chesterton's Fence PASS, Path Dependence CONCERN, Core vs Context PASS, Second-System Effect PASS. Overall: CONCERNS.

#### The Block on text A

architect: text A puts a judge with no measured repeatability into the gated number that informs a release. The seat moves to Disagree-and-Commit when rule 3 gains this condition: "Repeatable: before the freeze, the judge reads a registered sample of identical deliverables twice, and agreement per rubric item meets a registered rate. A rubric item below that rate stays out of acceptance."

#### Dissent on record

- security on text B: the gated number accepts every run, so a wrong review passes.
- security on text A: the injection case for calibration is only a Negative consequence.
- architect and independent-thinker on text C: the conditions apply to the judge as a whole, so one item with a ground truth beyond the request (`handles_constraint`) keeps each other item out of the gate.
- critic, independent-thinker, analyst, high-level-advisor on text A: the gate rests on a judge whose measured effect is no changed cell and whose rejections come mostly from one item that every arm fails.
- independent-thinker on the record: rule 1 states the departure from the reason of ADR-058 and does not answer it. The judge records hold no served model, so judge drift inside a freeze goes unseen.
- security on the record: property 4.4 and the observer path had no test in the text of the vote.
- critic: when the owner picks text B or text C, these places need matching text: the Positive consequence on rule 3.5, the Trade-offs paragraph on the five conditions, the Notes rows for rule 3, the revisit events, and the reason in the checks-only alternative row.

#### Wrong claims that the seats found in the changed text, and the corrections

| Claim in the text of the vote | Finding | Correction |
|-------------------------------|---------|------------|
| "Five of six review seats chose this row in round 1" | Four of six chose it in round 1. The tie-break seat moved in Phase 2. (5 seats) | The row now says four of six, and names the tie-break ruling. |
| "Five existing records touch evals" | ADR-080 and ADR-129 also touch evals. (architect) | The Context now says "Other records touch evals" and lists the closest five. |
| Notes 3.4 "a pilot pool of 10 runs of one fixture" | Pilot F holds 245 scored rows (`run-1/registration.md` line 80, `a307f4188c`, 2026-12-15); the pool for a cell is 10 runs. (architect, independent-thinker, high-level-advisor) | The row now cites pilot F and quotes the limit of the registration. |
| Notes 3.4 "The control holds when a track has no reading" | Ambiguous. A reading of `no reading` holds; a track with no A/A runs fails. (critic, security) | The row now states the first case only. |
| Notes 3.3 "Met by procedure" | Rule 3.3 needs a freeze that refuses, and the row says the freeze reads no record. (critic) | The row now says "Partly met". |
| Notes 3.1 | The row left out what the sanitizer removes. (critic) | The row now lists it. |
| "1750 slots and 1750 judge calls (freeze commit ...)" | The commit sources the slot count only. (independent-thinker) | The force now gives the slot count with the commit, and one judge call for each scored slot. |
| No Notes row for the probe | No probe exists. (security) | New row "4, probe: Not met". |
| Ledger had no row for the new counts, and row 9 said "0 of 25" | (high-level-advisor) | Ledger rows 45 to 60 added; rows 9, 10, 11, and 17 corrected. |

New finding of the security seat, applied to rule 4 property 4 and its Notes row: the observer reads the deliverable through a link that the run can plant, inside a jail that binds the fixture folder (`wv_observe.py` lines 88 to 90 and 136 to 141).

Also applied from the vote: property 4.1 names the resolver and datagrams; a test covers property 4; the Trade-offs section states that the choice in rule 2 is reversible at a freeze.

These corrections came after the vote. A second round checks them.

### Agent Positions

| Agent | Position | Notes |
|-------|----------|-------|
| architect | Block on text A; Accept on text B | Unblock condition for text A: per-item repeatability. |
| critic | Disagree-and-Commit | Accepts texts B and C. |
| independent-thinker | Disagree-and-Commit | Accepts text B. |
| security | Disagree-and-Commit | Accepts text C. |
| analyst | Accept | Accepts texts B and C. |
| high-level-advisor | Disagree-and-Commit | Accepts texts B and C. |

### Unresolved Issues

1. **C1, the role of the judge (P0 for one seat under text A).** The request for this record names the judge as one AND term. The panel does not commit to that text as written. The owner decides between text A with a repeatability condition, text B, and text C.
2. **The ground truth of `handles_constraint`** asks for more than the words of the task request, and no arm passes it on `ratelimit`. A change to the item is a change to the frozen task set, so the owner decides it.
3. **Deferred to the owner, P1:** a judge from another vendor than each arm (B14). Reason: the registered judge model is an owner decision.
4. **Residual, P2:** a split of the record (B21), a rule on secrets in stored rows (B23), a rule on the host binds and on the pass-through names of the run environment (part of B16).

### Next Steps

1. The owner rules on C1 and on `handles_constraint`.
2. Round 2 applies the ruling to rules 2 and 3 and to the matching places, and each seat votes on the result and on the corrections above.
3. The status stays `proposed`. A move to `accepted` needs the consensus of round 2 or a later round.

## Round 2 Summary

### Ruling of the plan orchestrator (2026-12-18)

The orchestrator of the v0.7.0 gap closure plan read the report of round 1 and the three texts, and ruled. The facilitator quotes the parts that bind the record:

- On rules 2 and 3: "text B. Gated acceptance is deterministic. The judge is advisory, labeled \"Advisory: not part of the gated signal\", and a rubric item enters the gate only by promotion at a new freeze." Basis: "text B is the text that agrees with accepted ADR-058 lines 156 to 158; the panel gave it 5 Accept and 1 Disagree-and-Commit; text A has a Block". Also: "Text A needs an exception to an accepted ADR, and that is not mine to grant."
- "ADR-132 then sits beside ADR-058 and applies its scoring rule. State that in the record. Retitle the record if the title still says the judge gates."
- "Promote no rubric item at this freeze. The judge still runs on every slot, and each row keeps `checks` and `judge` apart."
- "The judge model stays as registered. A judge from another vendor is a stated limit and a revisit event".
- On `handles_constraint`: "keep it unchanged at the new freeze", and "Record in ADR-132 that this item is not eligible for promotion until the request text and the ground truth agree."
- On the gaps: "a gap that can make the gated verdict or its cost figure wrong gets a fix before the freeze. A gap that touches only the advisory judge, or that has no design, is a stated limit."
  - Fix before the freeze: no track verdict after a failed A/A control or a `no reading` A/A cell; the gate line reads the gated verdict and the report prints the judged verdict beside it with the advisory label; the Codex token-count files out of the reach of the run; the answer key unreadable from the run jail; no planted link followed at the deliverable path; an isolation probe before the first scored run of each freeze.
  - Stated limits with a revisit event: a config digest in each judge record and a scorer that refuses another digest; a freeze that refuses a protocol with no calibration record; judge repeatability not measured; the observer takes the test result from a source that pushed code can write.
- "Ledger row 11: cite a source inside the repository or remove the claim."

### Earlier ruling of the same day

The plan orchestrator gave a first set of rulings on 2026-12-18, before the debate, for the fix batch of pull request #8146. The parts that the record cites:

- On the jail: "fix both findings in the same batch. No risk acceptance. `wv_jail.py:155`: the model under test must not be able to write the forge state that the observer scores. `wv_jail.py:140`: the run jail must not keep the whole host network; forward the provider endpoint only. Add a test for each that fails before the fix."
- On the freeze: "every finding in a manifest file gets its fix, then one new freeze, then run 3. Remove the sha256 pin exception for `wv_run_start.py` in `tests/evals/workflow_value_freeze_support.py`; the new freeze makes it needless. No owner acknowledgment route, no hash-pin route."
- On the runner: "move the roughly 40-line runner into `evals/workflow_value/forge/` so the harness does not import `tests`".
- On the release gate: "Name that as the source in the README and the report. The report states its registered verdict per track and the gate line. It does not announce a release decision; that decision is the owner's."

The later ruling joins its six fixes to this batch: "These six fixes join the batch I ruled before (round 1 findings, the two `wv_jail.py` security fixes, the 5 CodeRabbit findings, the probe timeout gap, the `--harness bogus` error, the runner move out of `tests`)."

### Changes made for round 2

- Title: "Workflow-Value Paired Eval With a Deterministic Gate, an Advisory Judge, and a Frozen Protocol". The earlier title named a blind judge with no role.
- Status paragraph: states the round-1 result and the ruling.
- Rule 1: the record applies the scoring rule of ADR-058 "Scoring Discipline". Promotion is the one path for a judge item into the gate, and the record promotes no item.
- Rule 2: text B, in five parts. Part 5 holds the A/A control, which was condition 3.4 of the earlier text.
- Rule 3: the advisory judge (part 1), the five promotion conditions (part 2), and no promotion at this freeze with the rule for `handles_constraint` (part 3). The digest and the refusing freeze of the earlier conditions 3.2 and 3.3 are now promotion condition 1.
- Rule 4, property 4: the sentence on the source of the test result left the rule. It is a stated limit with a revisit event.
- Alternatives: the first row is now the AND term, with the reason against it. A row for checks with no judge at all is new.
- Trade-offs, Consequences: rewritten for the deterministic gate. The main Negative is the ceiling: the gated verdict of a track compares cost only while each arm passes every check.
- Implementation Notes: rows renumbered for the new rules; the ruled list of fixes before the next freeze; a table of stated limits with revisit events.
- Context: the sentence "A review of pull request #8146 on 2026-12-18 found that gap" is removed (ledger row 11).
- The nine corrections that followed the vote of round 1 stay in the text (table "Wrong claims that the seats found", above).
- Ledger: row 11 removed, row 12 reworded, rows 61 to 66 added.

### Refuting seat, ledger rows 34 to 66

One `analyst` seat (model `haiku`) read rows 34 to 66 against the working tree on 2026-12-18, with the prompt of the `adr-generator` exit gate.

| Result | Rows |
|---|---|
| Holds | 24 rows: 34 to 42, 44, 48 to 50, 52 to 57, 61, 62, 64 to 66 |
| Not read by the seat | 6 rows: 43 and 45 to 47 need a shell that the seat does not have (the facilitator ran those commands and recounted the stored rows on 2026-12-18); 60 and 63 cite a source outside the repository |
| Corrected | 3 rows: 51, 58, 59 |

Corrections:

- Row 51: the seat read the row as a claim on the scored cell (50 runs). The row quotes the registration, whose limit at line 102 reads "The pool for a cell is 10 runs of one fixture." The row now quotes the line and names both sizes. The claim stands.
- Row 58: the observer jail binds the harness folder (`HERE`), which holds the fixture folders. The row and Implementation Notes row 4.4 said "the fixture folder". Both now name the harness folder.
- Row 59: the search gives 3 lines, not 1. Two are comments and one is the `--unshare-net` flag. The absence of a probe stands. The row now gives the count.

Claims with no row that the seat named, and the answer:

- Rule 7 said "The eval runs offline." The run jail keeps the network, so the word was wrong. The rule now says "An operator starts the eval. It is not a CI gate."
- The run jail binds the resolver folder of the host (`wv_jail.py` lines 95 to 96 and 129 to 131). Implementation Notes row 4.1 now states it. Ledger row 67.
- "The repository must sit under the home folder": `README.md` line 202. Ledger row 68.
- Implementation Notes said that the paired report names each rule that runs 1 and 2 did not meet. No report does that at `2ef5a8841e` (2026-12-18). The sentence is now a duty in rule 7.
- Rule 6 "Harness code imports no module of the `tests` package" and rule 4.1 "The jail holds no resolver" are rules, not claims on the code. Implementation Notes rows 6 and 4.1 state that the code does not meet them.

### Phase 4: Convergence check of round 2 (2026-12-18)

Each seat read the record, the ledger, and this log in the working tree, and gave one position. Models: architect, independent-thinker, and security on opus; critic, analyst, and high-level-advisor on sonnet.

| Seat | Position | Main reason |
|---|---|---|
| architect | Disagree-and-Commit | The record states text B correctly. Promotion is a scoped departure from ADR-058 line 158, and the record must name it. |
| critic | Disagree-and-Commit | No rule is wrong. Rule 7 does not make the gate line carry the cost-only statement of rule 2.4. |
| independent-thinker | Disagree-and-Commit | The record says plainly that the gated verdict compares cost only. The promotion conditions of rule 3.2 are weak. |
| security | Disagree-and-Commit | Rule 4 can be probed as written. One path to a wrong cost figure had no name in the record. |
| analyst | Disagree-and-Commit | The cited code supports each Implementation Notes row that the seat opened. The fix list did not match the ruling as the log quoted it. |
| high-level-advisor | Disagree-and-Commit | Text B is stated correctly. Rule 7 used a verdict term that rules 2 and 3 do not define. |

Result: 6 of 6 seats give Disagree-and-Commit. No seat blocks. Each seat stated that its vote holds if its corrections are applied.

Strategic checks of the high-level-advisor seat: Chesterton's Fence PASS (the record gives why the AND term existed and why it leaves the gate), Path Dependence PASS (rows keep `checks` and `judge` apart, and promotion is per item at a freeze), Second-System Effect PASS with a note (the five promotion conditions have no item to apply to yet).

#### Dissent on record, round 2

- architect: rule 1 says the record applies the scoring rule of ADR-058, and rule 3 gives a judge item a path into the gate. ADR-058 line 158 bars the sidecar from the verdict. The record now names that departure in rule 1.
- critic: rule 2.4 requires the cost-only statement for each track. Rule 7 does not require the gate line to carry it, so a reader of the gate line alone can miss it.
- independent-thinker: promotion condition 4 accepts any registered rate, with no floor. Condition 5 says "above chance" and sets no sample size. An arm-blind test cannot tell a real quality gap from a style leak. The judged verdict is called the warning for the ceiling, and on the stored rows it changed 0 of 15 cells (2026-12-18).
- security: a run holds the provider key and keeps a route to the provider, so it can make provider calls outside the CLI that no token count records. The record now states this as a limit with a revisit event.
- analyst: property 4.1 has no code and no design at `909ba15c44` (2026-12-18). The seat read only the later ruling in the log. The earlier ruling, now quoted above, names that fix.
- high-level-advisor: the record should say which fixes come from the list of the ruling and which from its test, so that the owner can move one to the stated limits.

#### Corrections from the vote, and the merged text

Several seats gave different words for the same lines, so the facilitator merged them. The table gives each change. Each seat then read the merged text (next section).

| Place | Seats | Change |
|---|---|---|
| Context, judge call | analyst | "one judge call" is now "one judge pass of up to 3 calls (1750 judge requests in each run, 2026-12-15)". Ledger row 70. |
| Rule 1 | architect | Added: a promotion would depart from ADR-058 line 158, so a promotion changes rule 3.3 and needs its own review. The seat's words named the departure only. The facilitator added the consequence. Ledger row 74. |
| Rule 2.5 and Notes 2.5 | independent-thinker | The control reads "in the gated verdict". Notes 2.5 states that the band evidence was scored with the judge inside acceptance, and that the next freeze registers band evidence for the gated verdict. The seat marked the first fact as its inference. The facilitator checked it: `wv_resample.py` line 68 reads `accepted`, which `wv_pipeline_rows.py` line 88 sets with the judge term. Ledger row 73. |
| Rule 4.2 | architect | Added: the test result that the observer reads from the process that runs pushed code is a stated limit. |
| Rule 4.4 | security, independent-thinker | "no link, and no file outside the sandbox" could not be built, because the observer must read the task set and the hidden tests of the harness folder. Now: "no link under the sandbox, and no path under the sandbox that resolves outside it" (the words of the security seat). |
| Rule 7 | high-level-advisor, independent-thinker, analyst | "registered verdict" named neither verdict. Now: the gated verdict for each track that has an A/A reading, the judged verdict beside it with the label of rule 2.3, and the gate line. |
| Alternatives, row 3 | critic, independent-thinker, high-level-advisor | The clause "17 of 70" is removed. Its source is a seat report on folders outside the repository. Two seats asked for a caveat. The facilitator took the stricter change of the critic seat, by the rule that the ruling gave for row 11. Ledger row 63 is marked REMOVED. |
| Alternatives, row 5 | analyst | "out of scope on purpose" is now "outside its methodology". ADR-058 line 106 gives no reason. |
| Consequences, Neutral | architect, critic, independent-thinker, analyst | "the paired report gives the gated verdict and the judged verdict" was false at `909ba15c44`. Now: a report can give both from the stored rows, and the paired report prints the judged verdict only at that commit. |
| Notes 3.1 | independent-thinker | "Met by construction" is now "Partly met by construction". The row itself says that bare skill names stay. |
| Notes, fix list | all six seats | The list was wider than the ruling that the log quoted. The log now quotes the earlier ruling of the same day, and the record gives three groups: named by the ruling after round 1, named by the earlier ruling, and added by the record (rule 2.4 only). |
| Limits, row 1 | critic | Added "and no served model". |
| Limits, observer row | security | "The isolation scan stays as the detection" was wrong. Now: no scan detects it, because the isolation pattern matches the commands and paths of the run. Ledger row 72. |
| Limits, new row | security (dissent) | A provider call that the run makes outside the CLI is in no token count. Revisit event: a design in which the forwarder counts the requests of each run, or holds the key in place of the run. Ledger row 71. |
| Notes, runs 1 and 2 | architect | Restored: "They are not evidence under this record for a release." Round 2 removed the sentence of round 1 and the change list did not name it. |
| This log, title and line on pilot F | architect, analyst | The title of the log names the new title. The pilot F line cites its source. Ledger rows 19 and 69. |

#### Confirmation of the vote on the merged text (2026-12-18)

The merged text differs from the words of some seats, so the facilitator sent each seat the merged record and asked for its vote on it. This step is part of Phase 4 of round 2. It is not a new round. After it the record changed in two citations only: `forge/proc.py` and `run-1/registration.md` now carry their full paths, which the lifecycle gate (`cited-paths-exist`) needs for an accepted record.

| Seat | Vote on the merged text | Note |
|---|---|---|
| architect | Accept | All six corrections are in the text. The three fix groups match both rulings. No factual error found. |
| critic | Disagree-and-Commit | Reservation unchanged: rule 7 does not make the gate line carry the cost-only statement of rule 2.4. No factual error found in the places it checked. It did not open `protocol.json` for the value 3 (ledger row 70 holds that check). |
| independent-thinker | Disagree-and-Commit | Dissent on rule 3.2 stands: condition 4 has no floor on the rate, and condition 5 sets no sample size. No factual error found. |
| security | Disagree-and-Commit | The provider-call gap of the cost figure is a stated limit with no fix before the next freeze. No factual error found. |
| analyst | Accept | The earlier ruling names property 4.1, so the dissent on 4.1 is answered. It did not read Alternatives rows 3 and 5, Notes rows 2.5 and 3.1, or ledger rows 69 and 70 again. |
| high-level-advisor | Accept | Rule 7 names both verdicts and the gate line, and the fix list has three groups. It did not read the rest of the merged text again. |

### Debate State

**Round**: 2 of 10 (counted within this debate log)
**Status**: Consensus

| Agent | Position | Notes |
|-------|----------|-------|
| architect | Accept | Disagree-and-Commit before the corrections. |
| critic | Disagree-and-Commit | Gate line and rule 2.4. |
| independent-thinker | Disagree-and-Commit | Strength of promotion conditions 4 and 5. |
| security | Disagree-and-Commit | Provider calls outside the CLI are in no token count. |
| analyst | Accept | Disagree-and-Commit before the corrections. |
| high-level-advisor | Accept | Disagree-and-Commit before the corrections. |

### Unresolved Issues after round 2

No P0 is open. Open items, each with its place in the record:

1. The gate line does not have to carry the cost-only statement (critic, P2). Rule 2.4 requires the statement for each track.
2. Promotion conditions 4 and 5 give no floor and no sample size (independent-thinker, P1 deferred). Reason for the deferral: no item is promoted, and a promotion changes rule 3.3 and needs its own review, where the values are set.
3. A provider call outside the CLI is in no token count (security, P1 deferred). Reason: no design at `909ba15c44` (2026-12-18). It is a row of the stated limits table with a revisit event.
4. From round 1, unchanged: a judge from another vendor (stated limit by the ruling), a split of the record, a rule on secrets in stored rows, and a rule on the host binds and the pass-through names of the run environment (P2).

### Status set by this review

- Frontmatter `status`: `proposed` to `accepted`, on the consensus of round 2.
- Frontmatter `review-by`: `2027-03-18` to `null`. The decision date is spent. The record names revisit events in place of a date.
- The `## Status` paragraph states who acted: the review set the status, and the plan orchestrator ruled between the texts. No sentence says that the owner accepted the record.

### Recommendations to the orchestrator

1. The fix batch for the next freeze follows the three groups of Implementation Notes. Each fix needs a test that fails first.
2. The next freeze registers band evidence for the gated verdict (Notes row 2.5).
3. A later edit of the record text opens `ADR-132-debate-log-2.md`. The Implementation Notes table is tied to `909ba15c44`, so the fix batch does not need to edit it.
