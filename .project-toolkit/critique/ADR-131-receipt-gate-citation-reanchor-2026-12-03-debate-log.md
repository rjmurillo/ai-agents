# ADR Debate Log: re-anchor two ADR-131 citations into the receipt gate

## Summary

- **Rounds**: 1 of 10
- **Outcome**: Consensus
- **Final Status**: unchanged (proposed)
- **Scope**: two line-number citations in one sentence of `.project-toolkit/architecture/ADR-131-skill-catalog-listing-budgets-and-dispositions.md`.
- **Panel**: reduced panel, architect and critic. The edit changes no executable enforcement and no rule another gate reads.
- **Prior debate log**: `.project-toolkit/critique/ADR-131-debate-log.md`, closed. This log is a new debate for a post-acceptance-review edit.

The edit changes `check_skill_rewrite_evidence.py:237` to `check_skill_rewrite_evidence.py:224`, and `skill_rewrite_receipt.py:444-445` to `skill_rewrite_receipt.py:455-456`. It changes no decision, status, requirement, or enforcement rule.

## Evidence

ADR-131 merged to main at `a7964b6809` (2026-12-03). Branch `t3/agent-corpus-gate-receipts` (ADR-057 Amendment 2026-12-02, PR A2) refactors both cited files, and the merge of `origin/main` into it moved the cited lines.

- `scripts/validation/check_skill_rewrite_evidence.py`: the branch moved the `Expected(...)` construction into the helper `_skill_expected`. The line `base_skill_tree_sha256=skill_tree_sha256(ctx.git, ctx.merge_base, skill_dir),` is at line 237 on `origin/main` and at line 224 on the branch. The call is the same, so only the location changed. `scripts/validation/citation_reverse_pass.py` reported this citation and suggested line 224.
- `scripts/validation/skill_rewrite_receipt.py`: on `origin/main`, lines 444-445 are `if baseline is None:` and the `problems.append(...)` refusal. On the branch, lines 444-445 are `baseline = next(` and `(`, and the refusal is at lines 455-456. The refusal text now names the held tree through a variable: `"skill tree"` for a skill, so the ADR-131 sentence, which describes skills only, still holds. The reverse pass did not report this citation because the sentence names no anchor text for it. Both panel seats found it by reading the cited range.

## Round 1 Summary

### Key Issues Addressed

- Whether a citation-only ADR edit can use the reduced panel. It can: no executable enforcement or gate-read rule changed.
- Whether line 224 supports the sentence. It does: it holds the merge-base tree hash call the sentence cites.
- Whether the second citation in the same sentence is stale. It was. Both seats raised it as P1. The edit now re-anchors it to 455-456, which holds the refusal.
- Whether the refactor hides a behavior change. The architect and critic found the same call and the same refusal condition. The skill-path message text is unchanged: `origin/main` has the literal `"no whole-corpus baseline pass holds the merge-base skill tree"`, and the branch has `f"no whole-corpus baseline pass holds the merge-base {held}"` with `held = "skill tree"` for a skill, which renders the same string. The implementer made this comparison; the critic confirmed only the parameterization.

### Agent Positions

| Agent | Position |
|-------|----------|
| architect | Accepted the 224 re-anchor. Raised P1: `skill_rewrite_receipt.py:444-445` is stale, fix to 455-456. Resolved in this edit. |
| critic | Blocked on the same P1, with the same fix. On re-check of the applied edit: Accepted. Receipt lines 455-456 hold `if baseline is None:` and the refusal. |

## Decision

Both seats accept the edit with the P1 applied. Apply the two citation re-anchors as a one-sentence citation correction. No ADR requirement, status, or enforcement behavior changes.
