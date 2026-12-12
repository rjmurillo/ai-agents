# ADR Debate Log: ADR-131 technical-writing fold row, 2026-12-08

## Summary

- **Rounds**: 2 of 10
- **Outcome**: Consensus after fixes
- **Final Status**: unchanged (accepted)
- **Scope**: `.project-toolkit/architecture/ADR-131-skill-catalog-listing-budgets-and-dispositions.md`, the `doc-accuracy`, `codebase-documenter`, `api-doc-authoring`, `prose-self-check`, `fix-markdown-fences` row of the Amendment 2026-12-08 table only: Admitting RoutingEval, Estimated listing saving, and Status cells.
- **Panel**: reduced, architect and critic. The edit changes one table row. It changes no executable enforcement and no rule another gate reads.
- **Prior debate logs**: `ADR-131-github-url-intercept-fold-2026-12-08-debate-log.md` and the earlier ADR-131 logs, all closed.

## Evidence

- `evals/reports/technical-writing-fold-routing-2026-12-08.md` and its raw rows under `evals/reports/technical-writing-fold-routing-2026-12-08/`: 448 rows, 0 errors (critic recount).
- `scripts/skill_description_budget.py` with `scripts/skill_description_budget.json`: the five removed entries measure 265, 307, 249, 295, and 270 ListingChars at `6f3f0ccd7^` (sum 1,386). The `technical-writing` description grew from 176 to 188 chars, so the net saving is 1,374.
- `templates/platforms/hermes.yaml` in `6f3f0ccd7`, `src/claude/skills/test/references/doc-accuracy-gate.md` lines 47, 66, 70, and `build/scripts/hermes_pack_checks.py` (`check_references`, "keep them in one pack").

## Round 1 Summary

### Agent Positions

| Agent | Position | Rationale |
|---|---|---|
| architect | Accept with fixes (verdict: ACCEPT_WITH_FIXES) | Every number matches the evidence. The per-skill claim is too broad for held-out set 1. Record the removal checklist and notice line as the `metrics` row does. Say that the pack change is not a move-to-pack Disposition. |
| critic | Accept with fixes (verdict: ACCEPT_WITH_FIXES) | Recounted all raw rows; every number matches. The Hermes mechanism was wrong: `doc_accuracy_trigger.py` loads `select_axes.py`, not `doc_accuracy.py`. The by-path call is in `doc-accuracy-gate.md`. The tuning signal was under-reported. A pack move needs an owner decision recorded in ADR-115 Decision 6. |

### Fixes applied

- The per-skill claim is scoped to the first set and held-out set 2. The row states that held-out set 1, the tuning signal, ends 52 of 60 against 54 of 60, with `doc-accuracy` still 10 of 12 against 12 of 12.
- The Status cell records the removal checklist: `build_all.py --check` exit 0 at `4e3b747cc`, an orphan scan with no finding that names a folded skill (12 directive-suppressed lines only), and the notice line in `docs/training/install-on-every-host.md`.
- The Hermes mechanism now cites the Gate 5 by-path call in `test/references/doc-accuracy-gate.md`.
- The row states that the pack change is not a move-to-pack Disposition and does not change ListingChars.

## Round 2 Summary

### Agent Positions

| Agent | Position | Rationale |
|---|---|---|
| architect | Accept with fixes (verdict: ACCEPT_WITH_FIXES) | Recording "derived, no separate owner ruling" in ADR-115 is the accurate and reversible choice. Leaving ADR-115 untouched breaks its Decision 6 rule. Claiming the fold direction covers the pack invents an owner ruling. Add that the owner may overrule the derivation. |
| critic | Accept with fixes (verdict: ACCEPT_WITH_FIXES) | Pack counts match. The amendment must not read as if it satisfies the Decision 6 owner-decision rule; mark the move provisional. |

### Fixes applied

- The ADR-131 row says ADR-115 Amendment 2026-12-08 records the pack move as provisional, with no owner pack decision on record.
- Round 2 also reviewed an ADR-115 amendment for a Hermes pack move. The parent session later withdrew that amendment; see the second post-consensus edit below.

### Open items, not changed

- Critic F3 (round 1) notes that the row reads the margin as a pooled floor(runs/12), while the amendment text says "the pooled queries aimed at the removed skill". The pass holds under both readings on the two scored sets, so no text changed.
- The Status cell named no PR number at review time. After the PR opened, it names fold PR #8082, as the `github-url-intercept` row does. No other text changed.

## Post-consensus edit, 2026-12-08

- The parent session reported a constraint from a sibling fold: the ADR-127 agent evidence gate refuses any change to an eval-gated agent without live run receipts. `src/claude/agents/analyst.md:45` keeps "apply the `prose-self-check` rules directly". The row's debt clause now says: "analyst names prose-self-check; rename waits for agent evidence". This adds debt and changes no number, so no new round ran.

## Post-consensus edit 2, 2026-12-08

- Parent decision on PR #8082: do not move `technical-writing` between Hermes packs, because ADR-115 Decision 6 reserves every pack move to the owner and a provisional move is still a move. The ADR-115 amendment and its debate log are removed; ADR-115 matches main.
- The fix keeps caller and callee in one pack instead. `doc_accuracy.py`, `same_pr.py`, `pr_snapshot.py`, `csharp_holes.py`, and `csharp_literals.py` move to `src/claude/skills/test/scripts/`, beside the `test` Gate 5 caller and the `review` axis classifier, both in delivery. The doc-accuracy procedure text stays in `technical-writing/references/` and names the scanner as the `test` skill's script, with no cross-pack path.
- The row's Status cell now records unchanged pack membership in place of the pack-move text. The RoutingEval numbers and the saving do not change, so no new round ran.

## Post-consensus edit 3, 2026-12-08

- Merge of origin/main at `e38367164` (plan fold PR #8080) into the fold branch, merge commit `a69213ee9`. The conflict in this table kept main's planner row and this row unchanged.
- The row now anchors the removal checklist to `a69213ee9`, where `build_all.py --check` exits 0, and records the `src/copilot-cli/skills` listing ceiling move from 22,322 at `e38367164` to 20,948 at `a69213ee9`, the measured value. The saving, 1,374, does not change, so no new round ran.
