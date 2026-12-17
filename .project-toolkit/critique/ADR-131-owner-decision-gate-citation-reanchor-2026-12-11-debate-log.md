# ADR Debate Log: re-anchor two ADR-131 citations after the owner decision gate change

## Summary

- **Rounds**: 1 of 10
- **Outcome**: Consensus
- **Final Status**: unchanged (accepted)
- **Scope**: two line-number citations in line 189 of `.project-toolkit/architecture/ADR-131-skill-catalog-listing-budgets-and-dispositions.md`.
- **Panel**: reduced panel, architect and critic. The edit changes no decision and no rule another gate reads.

The edit changes `scripts/validation/check_skill_rewrite_evidence.py:224` to `:266`, and `scripts/validation/skill_rewrite_receipt.py:293-294` to `:303-304`.

## Evidence

The ADR-127 Amendment 2026-12-11 change adds the owner decision reader. It inserts lines above both cited statements. The pre-push citation freshness gate (reverse pass) reported both citations as moved, with the suggested lines above.

- `check_skill_rewrite_evidence.py:266` is `base_skill_tree_sha256=skill_tree_sha256(ctx.git, ctx.merge_base, skill_dir)`.
- `skill_rewrite_receipt.py:303-304` is `if baseline is None:` and the `no whole-corpus baseline pass holds the merge-base` finding.

## Round 1 Summary

### Key Issues Addressed

- Whether the new lines hold the code each sentence describes. Both seats read them: they do.
- Whether the edit changes any decision. It does not: one line differs, the two citations.
- The critic found five more shifted citations in `.project-toolkit/analysis/ADR-057-amendment-2026-12-01-agent-corpus-migration.md` (lines 7 and 12) and `ADR-057-amendment-2026-12-08-noise-aware-agent-regression.md` (lines 25, 29, 39). No citation gate flags them. They sit in another ADR family and are outside this edit. Recorded as debt, not edited.

### Agent Positions

| Agent | Position |
|-------|----------|
| architect | Accepted. No findings. |
| critic | Accepted for the two edits. Five out-of-scope stale citations recorded as debt. |

## Final Disposition

Consensus: accept the re-anchor. ADR status stays accepted.
