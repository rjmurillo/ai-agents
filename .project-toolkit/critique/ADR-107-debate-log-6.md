# ADR-107 debate log for the invariant 6 history

## Summary

- Record reviewed on 2026-12-18, [ADR-107](../architecture/ADR-107-canonical-skill-contracts-and-harness-projections.md).
- Prior debate log. [Citation positions](ADR-107-debate-log-5.md).
- Claims ledger. [ADR-131 post-merge ledger](ADR-131-post-merge-2026-12-18-claims-ledger.md), section "ADR-107 invariant 6 history note, 2026-12-18".
- Panel. Architect and critic. The edit adds history and changes no rule, gate, or enforcement.
- Outcome. Consensus, 2 of 2 Accept with changes in one round. All changes applied.
- Final status. Accepted, unchanged.

## Round 1

The fresh `/review` decision-rigor axis on the retirement branch found that the pilot move from
`push-pr` to `ship` (#7587, #7588) rewrote invariant 6 in place. The rewrite removed the original
rationale for C3. The amendment adds a dated section "History of invariant 6, kept on 2026-12-18"
at the end of the record and a pointer in section 5 on the same line. A first draft put the
section before "### 6. Capability profiles". That shifted 12 lines that ADR-108, ADR-109, and a
memory file cite (61 to 63, 712 to 714, 728). Debate log 5 had restored those positions, so the
section moved to the end.

## Reviewer positions

| Reviewer | Vote | Evidence |
|---|---|---|
| architect | Accept with changes | Quote accurate. No decision change. Asked for the original "unverified rather than preserved" conclusion, the ADR-085 Finding 1 basis, a heading name in the pointer, and a non-normative statement. |
| critic | Accept with changes | Every claim checked against the tree. Lines 61 to 63, 191, 589, 663, 712 to 714, and 728 match `origin/main` byte for byte. Asked for "review proof" to match `ship` SKILL.md line 112, a heading name in the pointer, and a full record of the absence search. |

## Changes applied

1. The section quotes the original conclusion and names ADR-085 Finding 1 and the `none` class.
2. The pointer names the heading "History of invariant 6".
3. The section states that it records history and sets no rule.
4. "review-marker" became "review proof", the `ship` SKILL.md wording.
5. The ledger absence row records the pathspec and what the unscoped hits are.
