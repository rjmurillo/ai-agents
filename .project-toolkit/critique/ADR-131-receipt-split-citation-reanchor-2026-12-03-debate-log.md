# ADR Debate Log: re-anchor one ADR-131 citation after the receipt module split

## Summary

- **Rounds**: 1 of 10
- **Outcome**: Consensus
- **Final Status**: unchanged (proposed)
- **Scope**: one line-number citation in line 183 of `.project-toolkit/architecture/ADR-131-skill-catalog-listing-budgets-and-dispositions.md`.
- **Panel**: reduced panel, architect and critic. The edit changes no executable enforcement and no rule another gate reads.
- **Prior debate log**: `.project-toolkit/critique/ADR-131-receipt-gate-citation-reanchor-2026-12-03-debate-log.md`, closed. That log moved the same citation from 444-445 to 455-456. This log is a new debate for the next move.

The edit changes `skill_rewrite_receipt.py:455-456` to `skill_rewrite_receipt.py:264-265`. It changes no decision, status, requirement, or enforcement rule.

## Evidence

Branch `t3/agent-corpus-gate-receipts` (ADR-057 Amendment 2026-12-02, PR A2) moves the per-case statistics and the baseline-to-candidate comparison out of `scripts/validation/skill_rewrite_receipt.py` into a new module, `scripts/validation/skill_rewrite_case_stats.py`. The split keeps each file under the 300-line taste warning. It moves no logic.

- `scripts/validation/skill_rewrite_receipt.py`: at the parent commit `4660c741b3`, lines 455-456 are `if baseline is None:` and `problems.append(f"no whole-corpus baseline pass holds the merge-base {held}")`. After the split, the same two lines are at 264-265. The `held` assignment above them is unchanged, so a skill still renders `"skill tree"`.
- `scripts/validation/check_skill_rewrite_evidence.py:224`, the other citation in the sentence, still holds `base_skill_tree_sha256=skill_tree_sha256(ctx.git, ctx.merge_base, skill_dir),`. The split does not touch that file.
- `MIN_GATED = 8` and `MIN_CARRIED = 6` stay at `skill_rewrite_receipt.py:61-62`, so the citations in `ADR-057-amendment-2026-12-01-agent-corpus-migration.md` line 12 and `ADR-057-claims-ledger.md` line 126 still hold.

## Round 1 Summary

### Key Issues Addressed

- Whether lines 264-265 hold the refusal the sentence describes. Both seats read them: they do.
- Whether the split changed the refusal condition or message. Both seats compared them with lines 455-456 at the parent commit: unchanged.
- Whether another document cites a line the split moved. The critic searched all Markdown outside the scratch and mirror trees. The only other hits are the `:61-62` citations, which hold, and the prior debate log, which is a historical record.
- Whether a citation-only edit fits the reduced panel. Both seats: yes.

### Agent Positions

| Agent | Position |
|-------|----------|
| architect | Accepted. P2: land the citation with or after the split, so the citation is never wrong at a commit. |
| critic | Accepted. P2: the same commit-order note. P2: a line anchor moved twice in one day; a function plus message anchor would last longer. Optional and outside this edit. |

### P2 Dispositions

- Commit order: the split lands in an earlier commit on the same branch, and this edit lands after it.
- Brittle anchor: recorded, not applied. The ADR rules do not require a symbol anchor, and this edit keeps the scope to the stale citation.

## Decision

Both seats accept the edit. Apply the citation re-anchor as a one-line citation correction. No ADR requirement, status, or enforcement behavior changes.
