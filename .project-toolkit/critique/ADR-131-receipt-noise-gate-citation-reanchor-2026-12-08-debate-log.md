# ADR Debate Log: re-anchor one ADR-131 citation into the receipt gate

## Summary

- **Rounds**: 1 of 10
- **Outcome**: Consensus (architect Accept, critic D&C with its P1 applied in this change)
- **Final Status**: unchanged (accepted)
- **Scope**: one line-number citation on line 183 of `.project-toolkit/architecture/ADR-131-skill-catalog-listing-budgets-and-dispositions.md`, and one on line 12 of `.project-toolkit/analysis/ADR-057-amendment-2026-12-01-agent-corpus-migration.md`.
- **Panel**: reduced panel, architect and critic. The edit changes no executable enforcement and no rule another gate reads.
- **Prior debate log**: `ADR-131-receipt-gate-citation-reanchor-2026-12-03-debate-log.md`, closed.

The edit changes `skill_rewrite_receipt.py:264-265` to `skill_rewrite_receipt.py:293-294` in ADR-131, and `skill_rewrite_receipt.py:61-62` to `skill_rewrite_receipt.py:62-63` in the 2026-12-01 amendment. It changes no decision.

## Evidence

Branch `feat/receipt-gate-noise-aware-regress` (ADR-057 Amendment 2026-12-08) adds one import line at line 43 of `scripts/validation/skill_rewrite_receipt.py`, the `FLOOR_MAX` constant, and the `_noise_aware` helper above `verify_passes`. The pre-PR citation reverse pass reported the ADR-131 citation as stale.

- `origin/main` lines 264-265 and branch lines 293-294 are byte-identical: `if baseline is None:` and the `no whole-corpus baseline pass holds the merge-base` refusal. The branch diff has no hunk in those lines, so the skill-path behavior the sentence describes is unchanged.
- `origin/main` lines 61-62 hold `MIN_GATED = 8` and `MIN_CARRIED = 6`; on the branch they are at 62-63.

## Round 1 Summary

| Agent | Position |
|-------|----------|
| architect | Accept. Lines 293-294 hold the refusal; `check_skill_rewrite_evidence.py:224` still holds; no other ADR-131 citation points into a changed file. |
| critic | D&C. Accepted the ADR-131 edit. P1: the branch's own amendment and claims ledger cited lines that the same edits moved (`skill_rewrite_case_stats.py` 226, 242, 243, 248; `skill_rewrite_receipt.py` 190, 319, 320), and the 2026-12-01 amendment cited 61-62. Resolved in this change: all re-anchored against the working tree. Ledger row 8 of the 2026-12-01 section stays as dated evidence of 2026-12-03. |

## Decision

Apply the citation re-anchors. No ADR requirement, status, or enforcement behavior changes.
