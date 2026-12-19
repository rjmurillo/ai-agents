# ADR Debate Log: ADR-064 amendment 2026-12-15, the full plugin stays the default install

## Summary

- **Rounds**: 7 of 10 (round 2 reached consensus; the note under "Round 3 Summary" says how rounds 3 to 7 stand to the debate protocol)
- **Prior debate log**: `.project-toolkit/critique/ADR-064-implementation-close-debate-log.md`
- **Outcome**: Consensus
- **Final Status**: accepted (unchanged; this debate reviewed an amendment to an accepted record)

Subject: the section `## Amendment 2026-12-15: the full plugin stays the default install` in
`.project-toolkit/architecture/ADR-064-commands-to-skills-migration.md`, plus the frontmatter `date`,
one line in `## Date`, and three lines in `## Related Decisions`.

Claims ledger: `.project-toolkit/critique/ADR-064-amendment-2026-12-15-claims-ledger.md`. It was
written before Phase 1 and each seat received its path with the ADR.

Panel: the full six seats ran each of the 7 rounds on 2026-12-15. Decision 2 of the amendment binds a test
(`tests/test_default_install_packaging.py`), so the change touches executable enforcement and the
reduced panel of architect and critic does not apply. Each seat ran as a subagent, read the tree,
and edited nothing.

Decision source of the amendment: the owner's answer to decision D5 on 2026-12-15, relayed by the
orchestrator and recorded by an agent. The panel reviewed the record of that decision. It did not
review the choice of option, and no seat was asked to change it.

## Phase 0: related work

- ADR-064 Implementation Outcome item 5 allowed a later revisit of model invocation for each skill.
- ADR-109 decision 4 keeps one Claude plugin. ADR-072 Decision 1 names a split by job as a target state. ADR-115 Decision 6 owns the Hermes packs.
- PR 8146 (W2, run 1 at `ab3489087f`, 2026-12-15) holds the workflow value report. It is not on `main`.
- Evidence of this change: `evals/reports/packaging-options-2026-12-15/report.md` and `rows.jsonl`.

## Round 1 Summary

### Key Issues Addressed

Every finding concerned the scope or the wording of a claim. No seat found a false number.

- architect, P1: decision 1 said item 5 "stands" while decision 2 and Reversibility ended the per-skill revisit that item 5 allows.
- architect, P1: the amendment did not say how it sits beside ADR-109 decision 4, ADR-072 Decision 1, and ADR-115 Decision 6.
- critic, P1: the lean row said every chained gate stops, on the evidence of one `test` run. The Copilot CLI tree had no measure and the text did not say so.
- independent-thinker, P1: the record did not give the case for the hybrid that the sub-agent recommended, did not give the owner's reason, and used "retired" for a key that no shipped skill carried.
- security, P1: the record did not state the security cost of keeping `ship`, `push-pr`, and `pr` model-invocable, and it read as if it closed a later change that hides one of them.
- analyst, P1: "each chained gate stops" went beyond the rows, and one Positive bullet stated a general fact from 1 run for each skill.
- high-level-advisor, P1: decision 4 had no threshold, no date, and no owner, and the record did not price the decision against the hybrid.

### Major Changes Made

- Decision 1 now says item 5 stands for the model-invocable default and that its permission to revisit per skill without a change to this ADR ends.
- Context gained an "Other records" bullet. `## Related Decisions` gained ADR-072, ADR-109, and ADR-115.
- The refusal claim is scoped to Claude Code 2.1.346 with its counts. The lean row gives the `test` count and says what was not measured.
- Context gained a "Scope of the measures" bullet: each number comes from Claude Code, and the Copilot CLI tree is not measured.
- A paragraph after the Options table gives the case for the hybrid with 26 listed skills. A Negative bullet states the forgone saving.
- "Decision source" now holds the text of option A as relayed and says the relayed answer holds no other reason.
- Decision 2 keeps the owner's wording "retired as a default path" and states its exact meaning.
- The Positive bullet now states the counts of 1 run for each skill and says that the follow rate is not measured.
- Consequences gained a Security bullet. A paragraph under the Decision list says a security finding is a separate reason for a new amendment.
- Decision 4 names PR 8146, defines "reopened", and says the owner set no threshold and no date.

### Findings not applied

Each of these would add a term to the owner's ruling or act against an instruction of the brief. An agent records the owner's decision; it does not extend it.

| Finding | Seat | Why not applied |
|---|---|---|
| Add a probe threshold, a date, and an owner to decision 4 | high-level-advisor, critic, architect | The relayed ruling sets two conditions and no outcome rule. The record now says so in plain words |
| Commit the hybrid to the next release if run 2 reads a tie | high-level-advisor | That is a new decision for the owner |
| Add a security trigger to decision 4 | security | Decision 4 holds the owner's conditions. The record states the security route as a separate reason for a new amendment |
| Add an allowlist constant and key-case handling to the test | security | No skill is on such a list at `9855c58d7d` (2026-12-15), so the constant has no present use |
| Write "the owner chose the monolith to avoid that risk" | independent-thinker | The relayed answer does not say it |
| Remove "(to be replicated)" and the Cursor note | high-level-advisor | The orchestrator brief requires both |

### Next Steps

Revise the text and take a second vote.

## Round 2 Summary

### Key Issues Addressed

Each seat read the revised section again and checked the new claims it relied on against the tree or `rows.jsonl`. No P0 and no P1 remained. The P2 items:

- architect, critic: the sentence on the 26 listed skills did not say how 26 comes from 25 named skills.
- architect: the lean row said `ship` was not measured while a bullet said a `ship` run made no call.
- analyst: the cause of the two `ship` runs with no call was not in the report.
- security: the Security bullet dropped "can enable auto-merge" from item 5's wording.
- independent-thinker: the hybrid row did not carry the one direct probe that the paragraph cites.

### Major Changes Made

- The paragraph now says the 26 listed skills are the chain closure: each skill that holds a call step and each shipped skill that such a step names. The report says the same.
- The lean row and the hybrid row now say `ship` made no call and stopped at its detect step.
- The evidence bullet and the report now quote the cause from the final text of each run: `STOP: no-origin origin remote is not configured`. The report gained the two `ship` rows.
- The Security bullet now reads "mutates open pull requests and can enable auto-merge".
- The hybrid row now carries the direct probe of a hidden skill and names the tree it ran on.

The writer made these five wording edits after the round 2 votes. No seat read the edited text. Each edit applies a P2 item that a seat asked for in round 2, and no edit changes a decision item.

P2 items left as they are: the W2 run 1 figures cannot be checked from this checkout (the text says so and marks each one "to be replicated"); the share of the overhead in a long working request is not measured, so the record adds no sentence on it.

### Dissent and recommendations on record

- high-level-advisor voted ACCEPT and recorded one recommendation to the owner, not to the record: name an owner for the look-again of decision 4, set a date or a release target, and set a rule for the case where run 2 also reads a tie. Without those, the question reopens after run 2 and nothing forces an answer.
- security voted ACCEPT and left one residual risk on record, rated Low: the test matches the key by exact spelling, so a skill that spelled the key with other casing would pass.

### Next Steps

The ADR index is refreshed. The text changed after these votes, so round 3 follows.

## Round 3 Summary

Note added on 2026-12-15, after the last round of this log. Rounds 3 to 7 of this log do not follow the form of the debate protocol. `src/claude/skills/adr-review/references/debate-protocol.md`, lines 259 to 262, says: "A debate is closed when it reaches consensus or ends at Round 10 with no consensus. A closed log accepts no round 11. Any later edit to the ADR, whether the debate closed by consensus or without it, starts a new debate in a new log. Rounds in the new log restart at round 1." Round 2 reached consensus, so this debate closed there, and each later edit to the ADR needed a new log. The writer added rounds 3 to 7 to this log. The rounds stay here as the record of what happened; no round is moved or rewritten. The next edit to the ADR has its own log, `.project-toolkit/critique/ADR-064-debate-log-3.md`.

Position table. Commit `4e21e8ba80` (2026-12-15) moved the seat positions of the 7 rounds from one table in each round into the one table under "Agent Positions". A script compared the 42 positions (6 seats, 7 rounds) at `4e21e8ba80` (2026-12-15) with the 42 positions at its parent `7d1250efe8` (2026-12-15): 42 of 42 are equal. The edit also changed the headings and blank lines and added a sentence that explains the columns.

Why a third round: the writer made five wording edits after the round 2 votes, and round 1 of the `/review` skill on the branch then returned findings on the amendment text. No seat had read the changed text. Round 3 gave each of the six seats the changed text and a list of the edits.

### Key Issues Addressed

- analyst, P1: decision 3 said the host refuses a call "for a skill that the user did not name". Row `p1-lean-direct` of `rows.jsonl` named the skill in plain words and was refused. Only row `p3-lean-named`, whose message held the slash name, was accepted. The critic and the independent-thinker raised the same point as P2.
- security, P2: the Security bullet said the lean profile "stops the model from starting them". The rows show an accepted call when the user's message held the slash name, and W2 run 1 reports 1 accepted call of 15.
- architect, critic, independent-thinker, analyst, P2: the `ship` bullet quoted one stop reason for runs that had two (`STOP: no-origin` and `STOP: unsupported-remote`).
- architect, P2: the hybrid row said the model cannot start 39 skills, without the slash name exception.
- high-level-advisor, P2: decision 3 did not say that the accepted call was 1 run.

### Major Changes Made

- Decision 3 now states the limit as measured: 7 of 7 calls refused in 2 runs where the user's message did not start the skill by its slash name, and 1 call accepted in 1 run where it did. It keeps the sentence that no run measured what the model does after a refusal.
- The Security bullet now gives the measured counts, says the lean profile does not stop a call for a skill whose slash name the user's message holds, says the record does not know why the host accepted the 15th call of W2 run 1, and says no run measured a call for `ship`, `push-pr`, or `pr` on the lean profile.
- The `ship` bullet names both groups of rows and says no `ship` run on the hybrid or on the lean profile reached a call step.
- The hybrid row carries the slash name exception.
- The same wording change went into `scripts/build_lean_plugin.py`, `docs/installation.md`, and `evals/reports/packaging-options-2026-12-15/report.md`, so no shipped text says "did not name".

Edits that entered before round 3 and that the seats read in it: the decision source names the pull request description as the place a reader can open the relayed text; decision 2 says the test matches any value and any letter case of the key; the Options table caption says scratch scripts built the trees and are not in the repository, and each row carries its commit and date; one sentence says 6,388 and 6,389 are the same measure on two trees; the evidence bullets point to the `final_text` and `gate_scripts_run_by_bash` fields of `rows.jsonl`, which now holds 56 rows (runs of 2026-12-15).

### Next Steps

Apply the P1 and the P2 items above, then take a vote on the final text.

## Round 4 Summary

### Key Issues Addressed

Each seat read the final text and checked the changed statements against `rows.jsonl`. The writer told each seat that a P2 item of this round goes in this log and is not applied, so the text of the vote is the text that ships. No seat found a P0 or a P1.

P2 items on record, not applied:

- analyst: the hybrid row rests on 1 refused run, and that run was on the tree with 16 hidden skills; the tree with 26 listed skills has no direct probe of a hidden skill. The paragraph after the table says so.
- independent-thinker: three places word the same exception in three ways ("named by its slash name", "held the slash name", "started by its slash name").
- independent-thinker: the count "7 of 7 calls in 2 runs" joins 1 direct call with 6 calls inside a `test` run that the user started by its slash name. The sentence is accurate for the 6 calls, which went to other skills.
- security: the first Context bullet opens with "refuses a `Skill` tool call for the skill" as a general statement. The next line qualifies it, so no statement contradicts another.
- high-level-advisor: decision 3 says "A step of one skill that starts another skill gets that refusal", and W2 run 1 reports 1 accepted call of 15 on its lean arm. The Context and the Security bullet give that count and say that the cause is not known.

### Major Changes Made

None. The text did not change after the round 4 votes.

### Dissent and recommendations on record

- high-level-advisor, rounds 2 to 4: a recommendation to the owner, not to the record. Name an owner for the look-again of decision 4, set a date or a release target, and set a rule for the case where run 2 also reads a tie. Without those, the question reopens after run 2 and nothing forces an answer. The pull request description carries this recommendation.
- security, round 3: the casing risk of round 2 is closed, because the test now compares key names in lower case. An alias spelling of the key, such as one with underscores, is not covered; rated Low.
- independent-thinker and security, round 3: neither seat could read the pull request description, because it did not exist at the time of the vote. The description must carry the relayed text of option A.

### Next Steps

None for the record in rounds 3 and 4. Status stays `accepted`. The ADR index does not change in rounds 3 and 4: the title, the status, the date, and the decision summary of the record are the same. Round 5 follows: the pre-PR gates found that the record was too long.

## Round 5 Summary

Trigger: `scripts/validation/pre_pr.py` ran on the branch for the first time on 2026-12-15, after round 4. Three gates failed on the record. The ADR lifecycle gate reported `size-cap: 70 -> 72`: the file had 553 lines against a cap of 500 lines, and the gate text says to move detail to an analysis or critique file and not to raise the baseline. The taste count ratchet reported the same file over 500 lines. The reverse pass of the citation gate reported 5 citations in 3 spec files that point to lines 309 to 320 of the record; the 2 lines that the amendment added under `## Date` had moved those lines. `/review` round 2 (decision-rigor axis) also raised the round 4 P2 of the high-level-advisor on decision 3 again.

### Major Changes Made

- The record has 499 lines on 2026-12-15 (it had 553). The amendment section went from 188 lines to 136 lines, and from 2,304 words to 1,747 words (counted on 2026-12-15).
- `## Date` holds the "Amended 2026-12-15" note on the line of the date, so each line above the amendment has the number it has on `main`.
- The section "Evidence for the default" left the record. Its table and bullets are in `evals/reports/packaging-options-2026-12-15/report.md`, sections "Chain probes", "`review` is not exercised", and "Direct probes". The report gained one sentence: the `build` run did not reach its `review` call step. Two Positive bullets of Consequences keep a summary.
- Decision 3 lost the sentence "A step of one skill that starts another skill gets that refusal". It gained the W2 run 1 count from Context (14 of 15 refused; the accepted call was `review`, started from `build`). It now says "whose slash name the user's message did not hold" and "held", which is one wording for the exception.
- Context: the refusal bullet points to decision 3 for the counts. The line on the 2 named skills that do not ship left the record; the report, section "Call sites", holds it. The "Other records" bullet points to `## Related Decisions`.
- Options not chosen: the table did not change in this round. The paragraph on the case for the hybrid is shorter, and the second Negative bullet holds the saving (2,403 of 6,388 tokens, about 38 percent, on trees built from `e5aa2497f9`, 2026-12-14).
- The Security bullet is shorter. It keeps each statement on `ship`, `push-pr`, and `pr`, and it says "The lean profile is not a guard for them."
- "Reversibility" is a paragraph at the end of Consequences.
- No decision changed and no number changed.

### Key Issues Addressed

Each seat checked that each statement that left the record is in the report, and checked the counts of the new text against `rows.jsonl`. No seat found a gap.

- critic, P1: the "Why not chosen" cell of the hybrid row with 39 hidden skills said "The model cannot start 39 skills by a `Skill` call unless the user's message holds the slash name of the skill." No probe ran on that tree, and W2 run 1 reports 1 accepted call of 15 on its lean arm with no slash name. The architect, the independent-thinker, and the high-level-advisor raised the same point as P2. Applied in round 6.

P2 items on record, not applied:

- architect: Context gives 2,437 tokens for the lean profile at `9855c58d7d` (2026-12-15) and the table gives 2,436 at `e5aa2497f9` (2026-12-14). The text explains the pair 6,389 and 6,388 and not this pair.
- critic, independent-thinker, analyst, high-level-advisor: the W2 run 1 figures (14 of 15, 19 of 19, the ratios) rest on a report that is on the PR 8146 branch. Each carries "to be replicated", and Context names the branch.
- critic: the lean row says `build` was "not measured", and decision 3 cites a W2 lean run in which `build` started `review`. The two statements agree; the row means the runs of this report.
- independent-thinker: the Security bullet statement that the lean profile does not stop a call for a skill whose slash name the user's message holds rests on 1 run (row `p3-lean-named`).
- security: the count "7 of 7" of decision 3 is for the lean profile. Row `p4-hybrid-leaf` holds one more refused call, on a hybrid tree.
- security: one sentence of the Security bullet joins three statements with commas.

### Next Steps

Apply the P1 of the critic, then a vote on that one cell.

## Round 6 Summary

### Major Changes Made

One cell changed: "Why not chosen" of the row "Hybrid: 26 skills listed, 39 hidden". It now says: "39 skills are hidden from the model. The host refused the 1 direct probe of a hidden skill (`research`, on the tree with 16 hidden skills). No probe ran on the tree with 39 hidden skills, and no probe measured how often a prose route reaches a hidden skill".

### Key Issues Addressed

Each seat read the cell against row `p4-hybrid-leaf` of the report, section "Direct probes". Each seat found the cell supported and found no statement of the amendment that it contradicts. No seat found a P0 or a P1.

P2 items on record, not applied:

- architect, critic, security: "the 1 direct probe of a hidden skill" is the one probe on a hybrid tree. Row `p1-lean-direct` is a second refused direct probe of a hidden skill, on the lean tree.
- critic, security: the cell does not say that row `p3-lean-named` shows an accepted call for a hidden skill whose slash name the user's message held. Decision 3 says it.
- architect, independent-thinker: the cell gives a measure that is missing, not a measured reason against the option. The reason of the owner is in "Decision source".
- analyst, high-level-advisor: "hidden from the model" is a fact of how the tree was built; the refusal on the tree with 16 hidden skills carries to the tree with 39 by likeness, not by a run.

### Dissent and recommendations on record

The dissent and the recommendations of rounds 2 to 4 stand. The critic's DISAGREE-AND-COMMIT of round 5 rested on the P1 that round 6 applied; the critic voted ACCEPT on the new cell.

### Next Steps

None for the record in round 6. The ADR index does not change in rounds 5 and 6: `build/scripts/generate_adr_index.py` ran on 2026-12-15 and wrote the same file. Round 7 follows: a review of the branch found one more cell that the rows contradict.

## Round 7 Summary

Trigger: `/review` round 3 of the branch (decision-rigor axis) on 2026-12-15. The "Why not chosen" cell of the row "Lean default: all 65 skills hidden" said "The rows do not show what the model did next". Row `chain-test-lean` of `rows.jsonl` holds a `final_text` that reports the verdict ERROR and says that gate 5 could not complete.

### Major Changes Made

One cell changed. It now says: "Each `Skill` call of the `test` run was refused, and the final text of that run reports the verdict ERROR: gate 5 could not complete. The rows do not show the cause". The report, section "Chain probes", gained a sentence with the same statement.

### Key Issues Addressed

Each seat read the cell against row `chain-test-lean`: 6 calls, none accepted, and a `final_text` that starts with the verdict ERROR. Each seat found the cell supported. No seat found a P0 or a P1.

P2 items on record, not applied:

- architect, independent-thinker, security: decision 3 says "No run measured what the model does after a refusal", and the report says "no run isolated". The cell now records the final verdict of one run after 6 refusals, so "isolated" is the more exact word. The seats rate it a difference of wording, not a contradiction: the cell says the rows do not show the cause.
- critic: the same `final_text` says "I ran all 6 gates" and "Gate 5 could not complete". The cell quotes the verdict and makes no statement on the gates.
- analyst: `final_text` holds the first 400 characters, so the cause stays not known. The cell says so.

### Next Steps

None for the record. Status stays `accepted`. The text did not change after the round 7 votes. The ADR index does not change in round 7.

## Agent Positions

One column for each round. Each cell is the position of the seat at the vote of that round.

| Agent | Round 1 | Round 2 | Round 3 | Round 4 | Round 5 | Round 6 | Round 7 |
|-------|---------|---------|---------|---------|---------|---------|---------|
| architect | BLOCK | ACCEPT | ACCEPT | ACCEPT | ACCEPT | ACCEPT | ACCEPT |
| critic | BLOCK | ACCEPT | ACCEPT | ACCEPT | DISAGREE-AND-COMMIT | ACCEPT | ACCEPT |
| independent-thinker | BLOCK | ACCEPT | ACCEPT | ACCEPT | ACCEPT | ACCEPT | ACCEPT |
| security | BLOCK | ACCEPT | ACCEPT | ACCEPT | ACCEPT | ACCEPT | ACCEPT |
| analyst | BLOCK | ACCEPT | BLOCK | ACCEPT | ACCEPT | ACCEPT | ACCEPT |
| high-level-advisor | BLOCK | ACCEPT | ACCEPT | ACCEPT | ACCEPT | ACCEPT | ACCEPT |

## Strategic review

| Lens | Assessment | Note |
|---|---|---|
| Chesterton's Fence | PASS | Item 5 and its reason are quoted; the amendment says which part stands and which part ends |
| Path dependence | PASS | No shipped skill and no manifest changes; a later change needs a new amendment and edits one test |
| Core against context | N/A | The amendment builds nothing |
| Second-system effect | PASS | The decision adds no packaging path |

**Overall Strategic Assessment**: APPROVED
