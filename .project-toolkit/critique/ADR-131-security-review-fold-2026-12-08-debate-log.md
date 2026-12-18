# ADR Debate Log: security-review fold, ADR-131 row with ADR-041 repoints

## Summary

- **Rounds**: 2 of 10
- **Outcome**: Accept with fixes at round 2 (6 of 6, no P0). Later edits were reviewed by the architect and critic seats (round 3) and by the `/review` axes (final tip), not by the full panel
- **Final Status**: unchanged (ADR-131 accepted, ADR-041 accepted)
- **Scope**:
  - `.project-toolkit/architecture/ADR-131-skill-catalog-listing-budgets-and-dispositions.md`: the `security-review` fold row of the Amendment 2026-12-08 table. Round 1 reviewed a three-skill row; round 2 reviews the two-skill row (`threat-modeling`, `codeql-scan`).
  - `.project-toolkit/architecture/ADR-115-native-plugin-support-per-host.md`: round 1 only. Round 2 reverts it to main, because `security-scan` keeps its paths.
  - `.project-toolkit/architecture/ADR-041-codeql-integration.md`: Amendment 2026-12-08 and item 1 of the 2026-11-09 amendment (guarded path), with `.project-toolkit/analysis/adr-041-review-caller-rules.md`.
  - `.project-toolkit/architecture/reviews/ADR-041-codeql-integration-REVIEW.md`: two line citations (round 2).
  - The generated index `.project-toolkit/architecture/README.md`.
- **Panel**: full, six seats (architect, critic, security, analyst, independent-thinker, high-level-advisor). The ADR-041 edit documents the path of an executable guard (`codeql_scanner_guard.py`), so the reduced panel did not apply.
- **Prior debate logs**: `ADR-131-reflect-checkpoint-fold-2026-12-08-debate-log.md`, `ADR-041-debate-log-4.md`, all closed.

## Evidence

- `evals/reports/security-review-fold-routing-2026-12-08.md` and its folder; the critic re-ran `score_fold.py` and matched every number.
- `.project-toolkit/security/SR-security-review-fold-2026-12-08.md`, the security agent review (Decision 2 item 5).
- `scripts/skill_description_budget.py`: `src/copilot-cli/skills` 23,133 ListingChars at `efdcb043f` to 22,308 at `b9cf4b008`, a saving of 825.
- `src/claude/skills/review/scripts/codeql_scanner_guard.py`: `GUARDED_SCRIPT_DIR = "skills/security-review/scripts/codeql"`; `git ls-files` lists one tracked file there.

## Round 1 Summary

### Key Issues Addressed

- P0 (high-level-advisor, critic): the row said "Admitted ... on merge" while the ADR-127 agent rewrite evidence gate is red. The fold changes the rendered `security` agent, and the gate needs receipts under `evals/agent-rewrites/security/`, which no PR has landed. The row now says "Approved in direction 2026-12-08, not admitted" and names the gate, the receipt path, and draft PR #8009.
- P1 (architect, critic): the security verdict had no committed source. The review is now `.project-toolkit/security/SR-security-review-fold-2026-12-08.md`, and the row cites it.
- P1 (critic, independent-thinker): the held-out pool sits 1 run below baseline, on the D3 limit; the row now says so and names the miss. The `security-review:paraphrase` drop (2 of 4 to 0 of 4) is a threat-model query that the pre-registered rule scored as a non-gating own query. The row names it as debt with a trigger.
- P1 (independent-thinker): "the guarded set is unchanged" needed its basis. The ADR-041 amendment now says tracked files, states the directory-prefix match, and says the guard no longer matches the old path.
- P2 (architect): the 825 saving had no measurement source; the row now cites the command and both commits.
- P2 (independent-thinker, security): the old-path parenthetical in ADR-041 item 1 read as still guarded; it is removed there, and the rules file names the amendment instead.
- P2 (security, critic): ADR-115 line 135 described the pre-fold reword plan; it now says the measurement predates the fold and that `excludedFiles` replaces the reword plan.

### Agent Positions

- **Architect**: Accept with fixes (1 P1, 2 P2). ADR-041 text matches the code; ADR-115 line 63 matches `hermes.yaml`.
- **Critic**: Accept with fixes (1 P0, 2 P1, 2 P2). Numbers match the raw rows.
- **Security**: Accept with fixes (2 P2). No guarded input dropped; `GUARDED_DIRS` unchanged.
- **Analyst**: Accept with fixes. All six citations VERIFIED; `vulnerability-patterns.md:23` and `security-scan.md:169` hold.
- **Independent-thinker**: Accept with fixes (2 P1, 2 P2).
- **High-level-advisor**: Accept with fixes (P0 on "Admitted"). Its preferred route, a stub at the old reference path to keep the agent file byte-identical, is not taken here: it would leave a non-skill `security-scan` directory in the plugin roots. The choice goes to the fold's owner with the PR.

### adr-generator exit gates

- Claims ledger: NOT RUN as a separate file; the analyst seat checked each cited path and line.
- Documentation accuracy (`doc-accuracy`): NOT RUN.
- Self-consistency: the architect and critic seats found no contradiction after the fixes above.
- Refuting seat: the analyst seat ran (haiku) and returned no factual finding left unfixed.

### Open items, not changed

- `docs/training/install-on-every-host.md:347` and `:353` name the old skills in the Hermes migration history; they stay as history.
- No seat re-reviewed the text after the fixes.

## Round 2 Summary

Trigger: the fold changed after round 1. The eval-gated `security` agent reads `skills/security-scan/references/`, and the ADR-127 agent evidence gate refuses an agent edit without run receipts, so the parent direction of 2026-12-08 chose option (a): `security-scan` stays its own skill, and only `threat-modeling` and `codeql-scan` fold. The round 1 P0 ("Admitted" while the agent gate was red) no longer applies, because every agent file is byte-identical to main. The RoutingEval re-ran on the two-skill fold and passed at round 2 of its tuning.

Panel: full, six seats again (architect, critic, security, independent-thinker, high-level-advisor on `sonnet`; analyst on `haiku`), each given `.project-toolkit/scratch/adr-round2.diff` (ADR text against `d562b4799`) and the evidence paths. All six: Accept with fixes, no P0.

### Key Issues Addressed

- P1 (architect, critic, analyst): the ADR-041 REVIEW citations were wrong on main and the round 1 shift kept them wrong. They now cite the Validation section (ADR-041 lines 471-486) and Security Considerations (lines 385-391), read from the edited file.
- P1 (architect): ADR-041 References still listed `.claude/skills/codeql-scan/` as live. It now names `.claude/skills/security-review/scripts/codeql/` and the former skill.
- P1 (security): "the guard matches a directory prefix" misread the code. The amendment now says the guard matches the path segments under any parent directory, case-insensitively, including the directory entry; item 1 and the rules file say "in any tree that carries the skill". It also says a recreated `skills/codeql-scan/scripts/` is unguarded. A negative case for that path is added to `test_does_not_guard_look_alikes`.
- P1 (independent-thinker, critic): the row now says the first set is reused across rounds, the pass is by the D3 rule only and does not show non-inferiority at 4 queries per set, both gating misses are `threat-modeling` on sonnet at 80000 (pooled 14 of 16), there were three attempts, and the held-out writer also tuned the description. Debt names `threat-modeling` routing.
- P1 (high-level-advisor, architect): the row now states the gap: `src/copilot-cli/skills` 22,589, 7,589 over 15,000; 298 of the 842 estimate unrealized with no owner or trigger; the 22 amendment entries become 21.
- P1 (high-level-advisor, security, analyst): the round 2 SHA was ambiguous. The row cites the after arm (`bd434b8ce`) and the rows (`02d3b7560`); the report column is "After-arm commit". The `d562b4799` date is marked UTC.
- P2 (architect, high-level-advisor): LOW-003 is stated as accepted, with issue #7885 as its trigger.
- P2 (security): the security record scope names the later commits.
- P2 (high-level-advisor): the ADR-041 amendment is split into four paragraphs.

### Agent Positions

- **Architect**: Accept with fixes (2 P1, 3 P2). Guard text, option (a) reason, and eval numbers match.
- **Critic**: Accept with fixes (1 P1, 4 P2). Recounted the JSONL rows and the 563, 19, and 544 arithmetic; every row number matches.
- **Security**: Accept with fixes (2 P1, 4 P2). Directory, single tracked file, and SR claims verified.
- **Analyst**: 2 FALSE (the REVIEW citations), 1 SHA conflict and 1 date UNAVAILABLE; all fixed above.
- **Independent-thinker**: Accept with fixes (3 P1, 1 P2). Strongest counter-argument: the evidence does not show the fold is safe for `threat-modeling` routing. It does not change the verdict: rollback is a revert, D3 admitted other folds the same way, and the debt has an owner and trigger.
- **High-level-advisor**: Accept with fixes (3 P1, 2 P2). Option (a) is right; the saving is recorded honestly once the gap is stated.

### Not changed

- ADR-131 line 260 and the Decision text keep the 22-entry and 6,205-char estimates; this round edits only the row, which states the 21-entry count.
- The REVIEW item count ("All 14 items"; the Validation section holds 13 checked items) is review history and stays.

### adr-generator exit gates

- Claims ledger: NOT RUN as a separate file; the analyst seat checked each added path, line, and quote.
- Documentation accuracy (`doc-accuracy`): NOT RUN.
- Self-consistency: the architect and critic seats found no contradiction left after the fixes.
- Refuting seat: the analyst seat ran (haiku); its two FALSE results are fixed.
- No seat re-reviewed the text after the round 2 fixes.

### Follow-up after the round 2 fixes

- The branch merged origin/main `e38367164` (the `plan` fold). The row keeps the `d562b4799` measurement and adds the post-merge state: `src/copilot-cli/skills` 21,778 ListingChars, 6,778 over 15,000, read from `scripts/skill_description_budget.py` at the merge. The ceilings in `scripts/skill_description_budget.json` are main's values at `e38367164` minus 544 listing and 332 description chars; the gate passed at exactly those values. The SKIP-route description at `7c3ccdcf1` is 190 chars (+18, not +19), so the shipped ceilings are main minus 545 listing and 333 description chars, the values the ADR-131 row states. No seat reviewed this factual update.
- Round 3 of the RoutingEval (a gate-compliance rerun after `Skill SKIP Clause Routing` refused the round 2 wording) failed the first set, 14 of 16 against 16 of 16. The row now reads "not admitted", reports rounds 2 and 3, and moves the saving to the shipped 190-char description: 545 net, 297 unrealized, 21,777 at the head. The fold PR opens as draft, per the brief. Architect and critic seats re-reviewed this change; see below.
  - Architect (Accept with fixes, 2 P1, 3 P2): the row now names the per-set rule and the pooled 46 of 48 reading, says the removal checklist ran on the fold branch, says 0 of the 842 is realized until admission, and cites the brief through `prereg.md`. Not changed: the row names "this fold PR" without a number, because the number exists only after the PR opens; the PR links the row.
  - Critic (Accept with fixes, 1 P1, 1 P2): every number recomputed and matched, including 848 rows, 563, 545, 297, and 21,777. The round 3 rows are committed with this change; the `codeql-scan` clause is scoped to rounds 2 and 3.

## Follow-up after the /review axes at `68ed58907`

- Decision-rigor, analyst, architect, and roadmap axes found that the row said "not admitted" while the PR deletes both skills and lowers the ceilings, so a merge is the admission. The row now says so and names the edit the owner makes before merge.
- Decision-rigor found that "nobody may buy yet" cited ADR-057 amendment item 6, which defines the receipt; item 7 defines the spend. The row now cites both and attributes the claim to the parent direction. It also names the rejected options: option (b), folding `security-scan` too, and the round 1 stub.
- Decision-rigor found that the pass rule has no gate on the surviving skill's own queries. The row now states that gap next to the `security-review:paraphrase` drop.
- No seat re-reviewed these edits; the `/review` round that covers the next tip reads them.

## Follow-up after the merge of `0f422dfe0`

- The branch merged origin/main `0f422dfe0` (the `technical-writing` fold, #8082). The row's post-merge state now reads `src/copilot-cli/skills` 20,403 ListingChars, 5,403 over 15,000, from `scripts/skill_description_budget.py` at the merge (2026-12-09). The ceilings in `scripts/skill_description_budget.json` take main's values minus this fold's saving: listing 25,899, 20,703, and 20,403 (each 545 under main); total 17,367, 14,217, and 14,024 (each 333 under main). Each listing ceiling equals the measured value.
- No seat re-reviewed this edit; the `/review` round on the post-merge tip reads it.

## Follow-up after the merge of `824ea71ee`

- The branch merged origin/main `824ea71ee` (the `memory` fold, #8084). The row's post-merge state now reads `src/copilot-cli/skills` 19,420 ListingChars, 4,420 over 15,000, from `scripts/skill_description_budget.py` at the merge (2026-12-09). The ceilings take main's values minus this fold's saving: listing 24,916, 19,720, and 19,420 (each 545 under main), and total 15,379, 12,229, and 12,036 (each 333 under main). The script measures each root at exactly its new ceiling.
- No seat re-reviewed this edit; the `/review` round on the post-merge tip reads it.
