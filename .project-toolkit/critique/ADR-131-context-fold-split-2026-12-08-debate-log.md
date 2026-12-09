# ADR Debate Log: ADR-131 Amendment 2026-12-08, context fold split

## Summary

- **Rounds**: 1 of 10
- **Outcome**: Consensus after P0 and P1 fixes
- **Final Status**: unchanged (accepted)
- **Scope**: `.project-toolkit/architecture/ADR-131-skill-catalog-listing-budgets-and-dispositions.md`, Amendment 2026-12-08. The `context-gather`, `context-optimizer`, `context-hub-setup` row becomes two rows: an admitted merge-into of `context-gather` and `context-hub-setup` into `research`, and a keep row for `context-optimizer`. Two aggregate sentences in the same amendment follow the split (entry count, chars, remaining trim, skill names removed).
- **Panel**: reduced, architect and critic, plus the adr-generator refuting seat. The edit records an eval result and an owner split in one row, and changes no rule, no executable enforcement, and no rule another gate reads.
- **Owner direction**: 2026-12-08, relayed by the parent session: do not admit the failed three-skill fold and do not override the 1-in-12 gate; split the row; admit `context-gather` and `context-hub-setup` with the report; keep `context-optimizer` with the failed report path as the reason.
- **Claims ledger**: `.project-toolkit/critique/ADR-131-context-fold-split-2026-12-08-claims-ledger.md`.
- **Prior debate logs**: `.project-toolkit/critique/ADR-131-copilot-listing-folds-2026-12-08-debate-log.md` and earlier ADR-131 logs, all closed.

## Evidence

- `evals/reports/context-fold-routing-2026-12-08.md`: folded first set 24 of 24 after against 24 of 24 before; 10 held-out queries from an independent writer 38 of 40 after against 36 of 40 before; sonnet and opus 5.5, default cap and 80000. Own `research` rows 10 of 12 before, 7 of 12 after (non-gating).
- `evals/reports/context-fold-routing-2026-12-08/first-attempt/report.md`: the three-skill fold failed; held-out 20 of 24 after against 23 of 24 before.
- `scripts/skill_description_budget.py`: `src/copilot-cli/skills` 23,133 at `d562b4799` to 22,585 on the branch, 548 saved.

## Round 1 Summary

All three seats saw the final eval numbers; no eval ran after the seats.

### Key Issues Addressed

- P0 (architect): the Status cell claimed "removal checklist run" while the ledger had it NOT RUN. `build_all.py --check` then ran (exit 0) and the orphan scan ran on the branch and on `origin/main` `57ec46508`: 41 findings each, the same set, none naming either removed skill. The cell now cites both results.
- P1 (critic): `docs/training/install-on-every-host.md` lines 411 and 483, added on this branch, still said `context-optimizer` folded into `research` and named a `references/context-optimizer.md` that does not exist there. Both lines now name the two folded skills only.
- P1 (architect, critic): the amendment's aggregate sentences still counted the three-skill row (22 entries, 6,205 chars, about 1,837 left, 22 skill names). The architect read the owner scope as the row only and asked to flag them; the critic asked to fix them. Fixed: after the split the folds remove 21 entries and 5,896 chars, and about 2,146 chars remain to trim. The edit adds the split sentence and keeps the original figures readable.
- P1 (architect): the own-row regression clause named 3 of 5 misses. It now lists `claude-api` 2, `analyze` 1, no `Skill` call 2, and states that the margin binds queries aimed at removed skills only.
- P2 (critic): the row now states that the first set was exposed to the first attempt's 3 tunes, that the held-out +2 comes from one query, sets an owner and a trigger for the own-row regression, and labels the `d562b4799` date as UTC.
- P2 (critic): the report now states that git cannot show `prereg.md` predates the rows, because both landed in one commit.
- Analyst: ledger row 7 listed per-query counts in an order that did not match its command. Relabelled.

### Agent Positions

- **Architect**: Accept after fixes. The pair fits Decision 2 and the Decision 5 keep-row format (`windows-image-updater`, `pipeline-validator`); no contradiction with Decisions 1 to 4.
- **Critic**: Revise, then the fixes above. Recomputed from 232 raw rows: every count in the row matches; both pools pass under either reading of D3.
- **Refuting seat (analyst, haiku)**: one label finding (row 7). Rows that need git or a shell were marked UNVERIFIED by the seat; the writer checked them with git (ledger rows 6, 8, 9, 10, 13).

### adr-generator exit gates

- Claims ledger: VERIFIED, 14 rows.
- Documentation accuracy (`doc-accuracy`): Phases 1 to 3 and same-PR mode (`doc_accuracy.py --target . --diff-base origin/main --same-pr --format gate`) PASS after two count-wording fixes in the eval reports ("7 controls" named 5 skills; now "7 rows across 5 skills"). Phase 4 (behavioral agents): NOT RUN; the critic seat recomputed every number in the row from the raw rows instead.
- Self-consistency: VERIFIED by the architect seat; the stale aggregates it found are fixed.
- Refuting seat (`analyst`): VERIFIED after the row 7 fix.

### Open items, not changed

- The Status cell says "on merge of the fold PR" with no PR number, because the PR does not exist when this log is written. The PR body names it.
- Debt in the row: no Copilot CLI arm and no shown-versus-name-only split; the rendered orchestrator agent still names `context-gather` (ADR-127 agent gate, outside this fold).

### After the seats ran

The `/review` Stage-1 spec-compliance axis (WARN) found that `origin/main` had moved to `e38367164` (the `plan` fold). The branch merged it; the saving stays 548 per root and the ceilings now match the post-merge measurement (`src/copilot-cli/skills` 22,322 to 21,774). The orphan-scan count in the row now names its command and the current base (63 findings on each side). The same axis asked for the orchestrator `context-gather` line to be fixed or its exception recorded; the Status cell now records it as debt with the gating script, owner, and trigger. No seat re-reviewed these edits; they change citations and counts, not the decision.

### Review round 2 (spec-compliance, WARN)

- The orchestrator debt sentences sat inside the removal-checklist parenthetical, which broke the clause. The cell now closes the clause first.
- The orchestrator `context-gather` line is not accepted on record: no owner text and no brief line covers it, and no merged fold left a retired skill name in agent text (`git grep` of `templates/agents` on `origin/main` for the retired names of #8076, #8077, #8078, #8080: 0 hits). The cell now says the owner has not accepted the debt and decides at merge whether to accept it or fund the orchestrator receipt first.

### Review round 2 (Stage 2)

- Decision-rigor and architect: the Status said "Admitted" while the orchestrator debt is not accepted. The cell now makes admission depend on the owner's acceptance at merge; without it, the fold waits for the orchestrator receipt.
- Roadmap: the own-row regression had a trigger but no revisit criterion. The row now says: if the own rows stay below 10 of 12 at the re-run, retune the `research` description or revert the fold.
- Security, outside the ADR: the `research` grant now names the Context7 and DeepWiki tools instead of server wildcards, and the third-party marketplace note is back in `docs/skills/research.md` and `references/context-hub-setup.md`.
- Correctness, outside the ADR: `docs/training/install-on-every-host.md` again names `distill_artifact.py` in `context-optimizer` (authoring pack).
- The orchestrator line stays open. Every axis names it; the owner decides at merge.
